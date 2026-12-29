"""Render a 3D ocean-blue calendar from GitHub's public-visible contribution counts.

No third-party dependencies or personal access token; no private repository
metadata is requested. Values and dates come directly from GraphQL calendar.
"""
import datetime as dt
import html
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen

OWNER = "s17765152890-gif"
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount } }
      }
    }
  }
}
"""


def fetch_calendar():
    token = os.environ["GITHUB_TOKEN"]
    body = json.dumps({"query": QUERY, "variables": {"login": OWNER}}).encode()
    req = Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                 "User-Agent": "ocean-profile-calendar"},
        method="POST",
    )
    with urlopen(req, timeout=45) as response:
        data = json.load(response)
    if data.get("errors"):
        raise RuntimeError("GitHub calendar query failed; retaining last good chart")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def normalize(calendar):
    weeks = calendar["weeks"]
    if not 52 <= len(weeks) <= 54:
        raise ValueError("Unexpected calendar week count")
    cells = []
    seen = set()
    for w, week in enumerate(weeks):
        for day in week["contributionDays"]:
            date = dt.date.fromisoformat(day["date"])
            weekday, count = day["weekday"], day["contributionCount"]
            if date in seen or not isinstance(count, int) or count < 0:
                raise ValueError("Invalid contribution entry")
            if weekday != (date.weekday() + 1) % 7:
                raise ValueError("Inconsistent weekday")
            seen.add(date)
            cells.append((w, weekday, date, count))
    chronological = sorted(seen)
    if not 364 <= len(chronological) <= 367 or any(
        (b - a).days != 1 for a, b in zip(chronological, chronological[1:])
    ):
        raise ValueError("Incomplete contribution calendar")
    if sum(c[3] for c in cells) != calendar["totalContributions"]:
        raise ValueError("Contribution total disagrees with daily counts")
    return cells


def render(calendar):
    cells = normalize(calendar)
    peak = max(c[3] for c in cells)
    total = sum(c[3] for c in cells)
    active = sum(c[3] > 0 for c in cells)
    chronological = sorted(cells, key=lambda x: x[2])
    streak = 0
    # Today's incomplete day does not end yesterday's running streak.
    end = len(chronological) - 1
    if chronological[end][3] == 0:
        end -= 1
    for c in reversed(chronological[:end+1]):
        if c[3] == 0: break
        streak += 1
    start_date, end_date = chronological[0][2], chronological[-1][2]
    date_range = f"{start_date:%Y-%m-%d} — {end_date:%Y-%m-%d}"
    max_w = max(c[0] for c in cells)
    dx, dy, ex, ey = 14.1, 3.8, 11.0, -5.8
    origin_x, origin_y = 36, 245
    def proj(w, d, h=0):
        return (origin_x+w*dx+d*ex, origin_y+w*dy+d*ey-h)
    def poly(points, fill, stroke="#0a2339", width=.6):
        xy = " ".join(f"{x:.2f},{y:.2f}" for x,y in points)
        return f'<polygon points="{xy}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round"/>'
    def txt(x,y,label,size=12,fill="#9bc6d2",extra=""):
        return f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{fill}" {extra}>{html.escape(str(label))}</text>'
    # Four ocean bins plus an empty-cell colour: deep navy -> bright turquoise.
    palette = [
        ("#16364d","#0c2539","#102d43"),
        ("#154e77","#123b60","#0d304e"),
        ("#1e80b8","#165e91","#134b77"),
        ("#25b4cb","#1789a4","#126a87"),
        ("#73e6d9","#30b9b7","#1e8e9a"),
    ]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="510" viewBox="0 0 900 510" role="img" aria-labelledby="title desc">',
             '<title id="title">Ocean contribution landscape</title>',
             f'<desc id="desc">{total} GitHub-visible contributions; {active} active days; peak {peak}. Last twelve months. Heights scale with daily contributions.</desc>',
             '<defs><linearGradient id="ocean" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#071c30"/><stop offset="1" stop-color="#0e3a4f"/></linearGradient></defs>',
             '<rect width="900" height="510" rx="15" fill="url(#ocean)"/>',
             '<g font-family="system-ui,Segoe UI,Arial,sans-serif">',
             txt(30,32,"CONTRIBUTION BATHYMETRY",11,"#71dcd2",'letter-spacing="2.2" font-weight="700"'),
             txt(29,80,f"{total:,}",43,"#e9fcff",'font-weight="700"'),
             txt(31,101,date_range,12),
             txt(290,53,"ACTIVE DAYS",10,"#7fd9d1",'letter-spacing="1.25"'),
             txt(290,82,active,24,"#e9fcff",'font-weight="700"'),
             txt(435,53,"CURRENT STREAK",10,"#7fd9d1",'letter-spacing="1.25"'),
             txt(435,82,f"{streak} days",24,"#e9fcff",'font-weight="700"'),
             txt(615,53,"PEAK DAY",10,"#7fd9d1",'letter-spacing="1.25"'),
             txt(615,82,peak,24,"#e9fcff",'font-weight="700"')]
    # Isometric seabed slab. Render back-to-front, sorted by base-screen y.
    slab = [proj(0,0),proj(max_w+1,0),proj(max_w+1,7),proj(0,7)]
    parts += [poly([slab[0],slab[1],(slab[1][0],slab[1][1]+8),(slab[0][0],slab[0][1]+8)],"#0a283c"),
              poly([slab[1],slab[2],(slab[2][0],slab[2][1]+8),(slab[1][0],slab[1][1]+8)],"#0b3044"),
              poly(slab,"#0c263a")]
    for w,d,date,count in sorted(cells,key=lambda c: (proj(c[0],c[1])[1],c[0])):
        # Nonzero column height linearly proportional to daily count.
        h = 95 * count / max(peak,1)
        level = 0 if count==0 else min(4,1+int(4*(count-1)/max(peak,1)))
        top, front, side = palette[level]
        z = .94
        base = [proj(w,d),proj(w+z,d),proj(w+z,d+z),proj(w,d+z)]
        high = [proj(w,d,h),proj(w+z,d,h),proj(w+z,d+z,h),proj(w,d+z,h)]
        parts.append(f'<g><title>{date.isoformat()}: {count} contribution{"s" if count!=1 else ""}</title>')
        if h:
            parts += [poly([base[0],base[1],high[1],high[0]],front),
                      poly([base[1],base[2],high[2],high[1]],side)]
        parts += [poly(high,top),'</g>']
    # Month labels along the front edge, spaced but not artificially added.
    month_seen=set()
    last_month_w=-10
    for w,d,date,count in chronological:
        key=(date.year,date.month)
        if key not in month_seen:
            month_seen.add(key)
            if (w == 0 and date.day > 20) or w-last_month_w < 3:
                continue
            last_month_w=w
            x,y=proj(w,0)
            parts.append(txt(x+1,y+22,date.strftime("%b"),10))
    parts.append(txt(31,490,"Less",11))
    for i,p in enumerate(palette):
        parts.append(f'<rect x="{70+i*21}" y="478" width="16" height="12" rx="2" fill="{p[0]}"/>')
    parts += [txt(178,490,"More",11),txt(247,490,"Height = contributions per day · Source: GitHub-visible calendar",11),"</g></svg>"]
    svg="\n".join(parts)+"\n"
    if len(svg.encode()) > 250_000:
        raise ValueError("Calendar exceeds profile asset size limit")
    return svg


if __name__ == "__main__":
    target=Path(sys.argv[1] if len(sys.argv)>1 else "generated/ocean-contributions.svg")
    svg=render(fetch_calendar())
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(svg,encoding="utf-8")
