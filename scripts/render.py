#!/usr/bin/env python3
"""Fills the LED screen of the neon city with live profile data.

Reads assets/scene/data-bg.svg (the static part of the scene slice) and writes
dist/data.svg with weekly contributions drawn as a pixel bar chart, plus total,
streaks and top languages. Only public data is read. Needs GITHUB_TOKEN (the
Actions token is enough).

Local preview without network: python scripts/render.py --fixture fixture.json
"""
import argparse, datetime as dt, json, os, urllib.request
from xml.sax.saxutils import escape

LOGIN = os.environ.get("PROFILE_LOGIN", "simon-mzb")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BG = os.path.join(ROOT, "assets", "scene", "data-bg.svg")
# Pixel fonts (Silkscreen, Press Start 2P; SIL Open Font License 1.1) as outlines, in font units.
GLYPHS = json.load(open(os.path.join(ROOT, "assets", "scene", "glyphs.json")))
FPX = 125  # font units per font pixel, for both fonts

PINK, CYAN, YEL, PURP, GREEN = "#ff2a6d", "#05d9e8", "#ffd319", "#b967ff", "#3dffa0"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes { languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
        edges { size node { name color } } } }
    }
  }
}"""


def fetch(token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(f"GraphQL errors: {body['errors']}")
    return body["data"]["user"]


def text(font, s, x, y, px=1, anchor="start", fill="#fff"):
    """Pixel text from the glyph table. y is the baseline, px is logical pixels per font pixel."""
    g = GLYPHS[font]
    s = s.upper()
    sc = px / FPX
    w = sum(g.get(c, g[" "])[0] for c in s) * sc
    if anchor == "middle":
        x -= w / 2
    elif anchor == "end":
        x -= w
    x = round(x / px) * px
    parts = []
    for c in s:
        adv, d = g.get(c, g[" "])
        if d:
            parts.append(f'<path transform="translate({x:g} {y:g}) scale({sc:g} {-sc:g})" d="{d}"/>')
        x += adv * sc
    return f'<g fill="{fill}">{"".join(parts)}</g>', w


def streaks(days):
    today = dt.date.today()
    counts = [(dt.date.fromisoformat(d["date"]), d["contributionCount"]) for d in days]
    counts = [c for c in counts if c[0] <= today]
    longest = run = 0
    for _, n in counts:
        run = run + 1 if n > 0 else 0
        longest = max(longest, run)
    current = 0
    rev = counts[::-1]
    if rev and rev[0][1] == 0:  # no contribution yet today does not break the streak
        rev = rev[1:]
    for _, n in rev:
        if n == 0:
            break
        current += 1
    return current, longest


def languages(repos, top=3):
    total, colors = {}, {}
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            total[n] = total.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"] or CYAN
    s = sum(total.values()) or 1
    ranked = sorted(total.items(), key=lambda kv: -kv[1])
    out = [(n, v / s, colors[n]) for n, v in ranked[:top]]
    rest = sum(v for _, v in ranked[top:]) / s
    if rest > 0.005:
        out.append(("Other", rest, "#5a4a7a"))
    return out


def screen(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"][-53:]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    cur, longest = streaks(days)
    langs = languages(user["repositories"])
    sums = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    peak = max(sums) or 1

    css, out = [], []
    # header
    g, _ = text("silk", "CONTRIBUTIONS", 44, 17, fill=YEL)
    out.append(g)
    g, _ = text("ps2p", f"{cal['totalContributions']:,}", 203, 18, anchor="end", fill=PINK)
    out.append(f'<g filter="url(#glow2)" opacity=".8">{g}</g>{g}')
    # weekly bars, 2 px wide with a 1 px gap
    x0, base, maxh = 44, 66, 38
    T = 14.0
    for i, n in enumerate(sums):
        h = 0 if n == 0 else max(2, round(n / peak * maxh))
        x = x0 + i * 3
        out.append(f'<rect x="{x}" y="{base}" width="2" height="1" fill="#1c1830"/>')
        if not h:
            continue
        col = CYAN if h < maxh * .34 else (PURP if h < maxh * .67 else PINK)
        start = 2 + i * 0.9
        css.append(f".b{i}{{animation:b{i} {T}s steps(6) infinite}}"
                   f"@keyframes b{i}{{0%,{start:.1f}%{{transform:scaleY(0)}}{start + 4:.1f}%,92%{{transform:scaleY(1)}}97%,100%{{transform:scaleY(0)}}}}")
        out.append(f'<g class="b{i}" style="transform-box:fill-box;transform-origin:bottom">'
                   f'<rect x="{x}" y="{base - h}" width="2" height="{h}" fill="{col}" opacity=".85"/>'
                   f'<rect x="{x}" y="{base - h}" width="2" height="1" fill="#fff"/></g>')
    # month ticks
    last = None
    for i, w in enumerate(weeks):
        d = dt.date.fromisoformat(w["contributionDays"][0]["date"])
        if d.month != last and i < len(weeks) - 4:
            last = d.month
            if d.month in (1, 4, 7, 10):
                g, _ = text("silk", d.strftime("%b"), x0 + i * 3, base + 9, fill="#5a4a7a")
                out.append(g)
    # top languages, right panel
    px0 = 214
    out.append(f'<rect x="{px0 - 4}" y="10" width="1" height="58" fill="#1c1830"/>')
    g, _ = text("silk", "TOP LANG", px0, 17, fill=YEL)
    out.append(g)
    for k, (name, share, col) in enumerate(langs[:4]):
        y = 30 + k * 12
        short = {"Jupyter Notebook": "Jupyter"}.get(name, name)[:9]
        g, _ = text("silk", short, px0 + 6, y, fill="#d8cff0")
        out.append(f'<rect x="{px0}" y="{y - 5}" width="4" height="5" fill="{escape(col)}"/>{g}')
        out.append(f'<rect x="{px0}" y="{y + 2}" width="62" height="1" fill="#1c1830"/>'
                   f'<rect x="{px0}" y="{y + 2}" width="{max(share * 62, 1):.1f}" height="1" fill="{escape(col)}"/>')
    # stat chips
    chips = [(f"STREAK {cur}D", CYAN), (f"BEST {longest}D", PURP), (f"PUBLIC REPOS {user['repositories']['totalCount']}", GREEN)]
    x = 44
    for label, col in chips:
        g, w = text("silk", label, x + 4, 88, fill=col)
        out.append(f'<rect x="{x + .5:g}" y="80.5" width="{round(w) + 7}" height="10" fill="none" stroke="{col}" stroke-opacity=".6"/>{g}')
        x += w + 14
    alt = (f"{cal['totalContributions']} contributions in the last 12 months, current streak {cur} days, "
           f"longest streak {longest} days, top languages: " + ", ".join(n for n, _, _ in langs))
    return "".join(out), "".join(css), alt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist")
    ap.add_argument("--fixture", help="read the user data from a JSON file instead of the API")
    args = ap.parse_args()
    if args.fixture:
        with open(args.fixture) as fh:
            user = json.load(fh)
    else:
        user = fetch(os.environ["GITHUB_TOKEN"])
    body, css, alt = screen(user)
    svg = open(BG, encoding="utf-8").read()
    svg = svg.replace("<!--DATA-->", body).replace("/*CSS*/", css).replace("LABEL", escape(alt))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "data.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    print("wrote", os.path.join(args.out, "data.svg"))


if __name__ == "__main__":
    main()
