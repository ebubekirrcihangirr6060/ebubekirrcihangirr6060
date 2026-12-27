"""Draws assets/contributions-3d.svg and assets/snake.svg from public GitHub data.

Usage: GITHUB_TOKEN=... python scripts/build_graphs.py <login>
"""
import json
import math
import os
import pathlib
import sys
import urllib.request

QUERY = """query($l:String!){user(login:$l){
 contributionsCollection{totalCommitContributions totalIssueContributions
  totalPullRequestContributions totalPullRequestReviewContributions totalRepositoryContributions
  contributionCalendar{totalContributions weeks{contributionDays{date contributionCount weekday}}}}
 repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{
  languages(first:20){edges{size node{name color}}}}}}}"""

BG, INK, MUTED, LINE = "#17132e", "#fff7e2", "#a9a4d0", "#40306d"
GREEN, GOLD, EMPTY = "#4fd07f", "#f0b93f", "#251f49"
FONT = "font-family=\"'Segoe UI',Helvetica,Arial,sans-serif\""
OUT = pathlib.Path(__file__).resolve().parent.parent / "assets"


def fetch(login):
    body = json.dumps({"query": QUERY, "variables": {"l": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", body,
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "profile-graphs"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    if data.get("errors"):
        sys.exit(json.dumps(data["errors"]))
    return data["data"]["user"]


def mix(a, b, t):
    pa, pb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def year_colour(t):
    stops = ["#1f6b52", "#26855a", "#2fa065", "#3dba70", "#5be08a"]
    i = min(int(t * 4), 3)
    return mix(stops[i], stops[i + 1], t * 4 - i)


def poly(points, fill):
    return f'<path fill="{fill}" d="M' + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + 'Z"/>'


def skyline(weeks):
    cells = [(w, d["weekday"], d["contributionCount"]) for w, wk in enumerate(weeks) for d in wk["contributionDays"]]
    cells.sort(key=lambda c: (c[0] - c[1], c[0]))
    out = []
    for w, d, n in cells:
        x, y, g = 42 + (w + d) * 15.2, 208 + (w - d) * 7.6, 1.3
        h = 14 + math.log2(1 + n) * 23 if n else 3
        base = year_colour(w / max(len(weeks) - 1, 1))
        c = base if n else "#1d4a43"
        a, b, e, f = (x + g, y), (x + 15.2, y - 7.6 + g / 2), (x + 30.4 - g, y), (x + 15.2, y + 7.6 - g / 2)
        up = lambda p: (p[0], p[1] - h)
        box = (poly([a, f, up(f), up(a)], mix(c, "#000000", .42)) + poly([f, e, up(e), up(f)], mix(c, "#000000", .22))
               + poly([up(a), up(b), up(e), up(f)], mix(c, "#ffffff", .12)))
        out.append(box)
    return "".join(out)


def radar(stats, cx, cy, r):
    top = 1000
    at = lambda i, k: (cx + r * k * math.sin(math.tau * i / 5), cy - r * k * math.cos(math.tau * i / 5))
    pts = lambda ks: " ".join("%.1f,%.1f" % at(i, k) for i, k in enumerate(ks))
    out = [f'<polygon points="{pts([k / 3] * 5)}" fill="none" stroke="{LINE}" stroke-width="1.2"/>' for k in (1, 2, 3)]
    out += ['<path stroke="%s" d="M%s %sL%.1f %.1f"/>' % (LINE, cx, cy, *at(i, 1)) for i in range(5)]
    ks = [min(math.log10(1 + n) / math.log10(1 + top), 1) for _, n in stats]
    out.append(f'<polygon points="{pts(ks)}" fill="{GREEN}" fill-opacity=".38" stroke="{GREEN}" stroke-width="2.5"/>')
    for i, (name, n) in enumerate(stats):
        x, y = at(i, 1.16)
        anchor = "middle" if i == 0 else "start" if i in (1, 2) else "end"
        out.append(f'<text x="{x:.0f}" y="{y + 5:.0f}" text-anchor="{anchor}" fill="{INK}" font-size="16">{name} '
                   f'<tspan fill="{GREEN}" font-weight="700">{n}</tspan></text>')
    return "".join(out)


def donut(repos, cx, cy, r):
    sizes = {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            s = sizes.setdefault(e["node"]["name"], [0, e["node"]["color"] or MUTED])
            s[0] += e["size"]
    total = sum(s for s, _ in sizes.values()) or 1
    rows = sorted(((n, s / total, c) for n, (s, c) in sizes.items()), key=lambda z: -z[1])
    if len(rows) > 5:
        rows = rows[:5] + [("Other", sum(z[1] for z in rows[5:]), "#6f8186")]
    around, start, out = math.tau * r, 0, []
    for i, (name, share, colour) in enumerate(rows):
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{colour}" stroke-width="30" '
                   f'stroke-dasharray="{share * around:.2f} {around:.2f}" stroke-dashoffset="{-start * around:.2f}" '
                   f'transform="rotate(-90 {cx} {cy})"/>')
        y = cy - len(rows) * 12 + i * 24 + 16
        out.append(f'<rect x="{cx + r + 36}" y="{y - 12}" width="13" height="13" rx="2" fill="{colour}"/>'
                   f'<text x="{cx + r + 57}" y="{y}" fill="{INK}" font-size="15">{name} '
                   f'<tspan fill="{MUTED}">{share * 100:.0f}%</tspan></text>')
        start += share
    return "".join(out)


def contributions(user):
    c = user["contributionsCollection"]
    cal = c["contributionCalendar"]
    days = [d["date"] for w in cal["weeks"] for d in w["contributionDays"]]
    stats = [("Commits", c["totalCommitContributions"]), ("Issues", c["totalIssueContributions"]),
             ("Pull requests", c["totalPullRequestContributions"]),
             ("Reviews", c["totalPullRequestReviewContributions"]), ("Repos", c["totalRepositoryContributions"])]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 680" role="img" {FONT} '
            f'aria-label="{cal["totalContributions"]} contributions in the last year">'
            f'<rect width="1000" height="680" rx="12" fill="{BG}"/>{skyline(cal["weeks"])}'
            f'{radar(stats, 720, 175, 108)}{donut(user["repositories"]["nodes"], 125, 535, 62)}'
            f'<text x="40" y="58" fill="{GREEN}" font-size="38" font-weight="700">{cal["totalContributions"]}</text>'
            f'<text x="40" y="84" fill="{INK}" font-size="17">contributions in the last year</text>'
            f'<text x="40" y="107" fill="{MUTED}" font-size="14">{days[0]} to {days[-1]}</text></svg>')


def snake(weeks):
    grid = {(w, d["weekday"]): d["contributionCount"] for w, wk in enumerate(weeks) for d in wk["contributionDays"]}
    food, path = {p for p, n in grid.items() if n}, [(x, -1) for x in range(-4, 1)]
    eaten = {}

    def walk(goal):
        while path[-1] != goal:
            x, y = path[-1]
            if x != goal[0]:
                x += 1 if goal[0] > x else -1
            else:
                y += 1 if goal[1] > y else -1
            path.append((x, y))
            if (x, y) in food:
                food.discard((x, y))
                eaten[(x, y)] = len(path) - 1

    while food:
        hx, hy = path[-1]
        walk(min(food, key=lambda p: (abs(p[0] - hx) + abs(p[1] - hy), p)))
    walk((path[-1][0], 7))
    walk((len(weeks) + 5, 7))
    steps = len(path) + 12
    pct = lambda i: f"{100 * i / steps:.3f}%"
    px = lambda p: (24 + p[0] * 18, 34 + p[1] * 18)
    peak = max(grid.values()) or 1
    css, body = [], []
    for p, n in sorted(grid.items()):
        x, y = px(p)
        if n:
            level = min(1, .3 + .7 * math.log(1 + n) / math.log(1 + peak))
            k = f"c{p[0]}_{p[1]}"
            css.append(f"@keyframes {k}{{0%,{pct(eaten[p])}{{fill:{mix(BG, GREEN, level)}}}"
                       f"{pct(eaten[p] + .2)},99%{{fill:{EMPTY}}}100%{{fill:{mix(BG, GREEN, level)}}}}}")
            style = f' fill="{mix(BG, GREEN, level)}" style="animation:{k} {steps * .11:.1f}s linear infinite"'
        else:
            style = f' fill="{EMPTY}"'
        body.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="3"{style}/>')
    for s in range(5):
        pos = [path[max(i - s, 0)] for i in range(len(path))]
        keep = [i for i in range(len(pos)) if i in (0, len(pos) - 1)
                or (pos[i][0] - pos[i - 1][0], pos[i][1] - pos[i - 1][1]) != (pos[i + 1][0] - pos[i][0], pos[i + 1][1] - pos[i][1])]
        frames = "".join(f"{pct(i)}{{transform:translate({px(pos[i])[0]}px,{px(pos[i])[1]}px)}}" for i in keep)
        css.append(f"@keyframes s{s}{{{frames}100%{{transform:translate({px(pos[-1])[0]}px,{px(pos[-1])[1]}px)}}}}")
        size = 16 - s * 1.6
        o = (14 - size) / 2
        eye = f'<circle cx="7" cy="7" r="2.4" fill="{BG}"/>' if s == 0 else ""
        body.append(f'<g style="animation:s{s} {steps * .11:.1f}s linear infinite;transform:translate(-90px,16px)">'
                    f'<rect x="{o:.1f}" y="{o:.1f}" width="{size:.1f}" height="{size:.1f}" rx="5" '
                    f'fill="{mix(GOLD, BG, s * .08)}"/>{eye}</g>')
    width = 24 * 2 + len(weeks) * 18 - 4
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 190" role="img" '
            f'aria-label="A snake eating the contribution graph"><style>{"".join(css)}</style>'
            f'<rect width="{width}" height="190" rx="12" fill="{BG}"/>{"".join(body)}</svg>')


if __name__ == "__main__":
    user = fetch(sys.argv[1])
    OUT.mkdir(exist_ok=True)
    (OUT / "contributions-3d.svg").write_text(contributions(user), encoding="utf-8")
    (OUT / "snake.svg").write_text(snake(user["contributionsCollection"]["contributionCalendar"]["weeks"]), encoding="utf-8")
