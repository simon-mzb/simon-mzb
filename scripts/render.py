#!/usr/bin/env python3
"""Fills the LED screen of the neon city with live profile data.

Reads assets/scene/city-bg.svg (screen plus street, the bottom slice) and writes
dist/city.svg with weekly contributions drawn as a pixel bar chart, plus total,
streaks and top languages. Only public data is read. Needs GITHUB_TOKEN (the
Actions token is enough).

Local preview without network: python scripts/render.py --fixture fixture.json
"""
import argparse, datetime as dt, json, os, urllib.request
from xml.sax.saxutils import escape

LOGIN = os.environ.get("PROFILE_LOGIN", "simon-mzb")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENE = os.path.join(ROOT, "assets", "scene")
BG = os.path.join(SCENE, "city-bg.svg")
# Pixel fonts (Silkscreen, Press Start 2P; SIL Open Font License 1.1) as outlines, in font units.
GLYPHS = json.load(open(os.path.join(ROOT, "assets", "scene", "glyphs.json")))
FPX = 125  # font units per font pixel, for both fonts
VT = json.load(open(os.path.join(ROOT, "assets", "scene", "glyphs-vt.json")))  # VT323, same licence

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
      nodes {
        name description url stargazerCount forkCount pushedAt isArchived
        repositoryTopics(first: 10) { nodes { topic { name } } }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
      }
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


# ---------------------------------------------------------------- terminal

INTRO = [
    ("> whoami", PINK),
    ("simon  //  NLP, LLMs & human-AI interaction", "#e8f7ff"),
    ("into language models, how people work with them,", "#9fe9f2"),
    ("and all kinds of tinkering on the side.", "#9fe9f2"),
]
TERM_BG, TERM_T = "#0b0a1e", 26.0


def vt_text(s, x, y, px=0.4):
    sc = px / 40
    parts, cx = [], x
    for c in s:
        adv, d = VT.get(c, VT["?"])
        if d:
            parts.append(f'<path transform="translate({cx:g} {y:g}) scale({sc:g} {-sc:g})" d="{d}"/>')
        cx += adv * sc
    return "".join(parts), cx - x


def blurb(repo, limit=50):
    """One line about a repo: its description, or its name in words, cut at a word boundary."""
    s = (repo.get("description") or repo["name"].replace("-", " ").replace("_", " ")).strip()
    s = s.split(". ")[0].rstrip(".")
    if len(s) <= limit:
        return s
    cut = s[:limit - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def recent_repos(user, n=2):
    repos = [r for r in user["repositories"]["nodes"]
             if r.get("name") and r["name"].lower() != LOGIN.lower() and not r.get("isArchived")]
    repos.sort(key=lambda r: r.get("pushedAt", ""), reverse=True)
    return repos[:n]


def terminal(user):
    lines = list(INTRO)
    for label, repo in zip(("> now_playing", "> side_quest"), recent_repos(user)):
        lines += [(label, PINK), (blurb(repo), "#e8f7ff")]
    lx, ly0, lh, width = 47, 22, 10.5, 230
    css, texts, covers = [], [], []
    t = 1.0
    for i, (s, col) in enumerate(lines):
        y = ly0 + i * lh
        d, w = vt_text(s, lx, y)
        texts.append(f'<g fill="{col}">{d}</g>')
        dur = max(len(s) * 0.045, .4)
        a, b = t / TERM_T * 100, (t + dur) / TERM_T * 100
        nxt = t + dur + (0.9 if s.startswith(">") else 0.35)
        c = nxt / TERM_T * 100
        css.append(f".ty{i}{{animation:ty{i} {TERM_T}s linear infinite}}"
                   f"@keyframes ty{i}{{0%,{a:.2f}%{{transform:translateX(0)}}{b:.2f}%,94%{{transform:translateX({w + 6:.1f}px)}}95%,100%{{transform:translateX(0)}}}}"
                   f".cu{i}{{animation:cu{i} {TERM_T}s steps(1) infinite}}"
                   f"@keyframes cu{i}{{0%,{a:.2f}%{{opacity:0}}{a + .05:.2f}%,{c:.2f}%{{opacity:.85}}{c + .05:.2f}%,100%{{opacity:0}}}}")
        covers.append(f'<g class="ty{i}"><rect x="{lx - 1}" y="{y - 8}" width="{width}" height="{lh}" fill="{TERM_BG}"/>'
                      f'<rect class="cu{i}" x="{lx}" y="{y - 7}" width="4" height="8" fill="{CYAN}"/></g>')
        t = nxt
    py = ly0 + len(lines) * lh
    pd, pw = vt_text(">", lx, py)
    a = t / TERM_T * 100
    css.append(f".pr{{animation:pr {TERM_T}s steps(1) infinite}}@keyframes pr{{0%,{a:.2f}%{{opacity:0}}{a + .1:.2f}%,94%{{opacity:1}}95%,100%{{opacity:0}}}}")
    prompt = f'<g class="pr"><g fill="{PINK}">{pd}</g><rect class="cur" x="{lx + pw + 3:.1f}" y="{py - 7}" width="4" height="8" fill="{CYAN}"/></g>'
    alt = "Terminal: " + " / ".join(s for s, _ in lines)
    return "".join(texts) + "".join(covers) + prompt, "".join(css), alt


def write_terminal(user, out):
    body, css, alt = terminal(user)
    svg = open(os.path.join(SCENE, "about-bg.svg"), encoding="utf-8").read()
    svg = svg.replace("<!--TERM-->", body).replace("/*CSS*/", css).replace("LABEL", escape(alt, {'"': "&quot;"}))
    with open(os.path.join(out, "about.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    return alt


# ---------------------------------------------------------------- shops

SLOTS = [(32, 152, PINK, "#ffc2d9", "fk"), (168, 288, GREEN, "#d0ffe9", "fk2")]
THEMES = [("appliances", ("eco", "energy", "household", "appliance", "nudge", "sustain", "climate")),
          ("lab", ("nlp", "llm", "language", "model", "detect", "bert", "transformer", "classif", "machine learning")),
          ("library", ("thesis", "paper", "research", "study", "survey", "literature", "notes", "book"))]
# A repo topic such as neon-lab, neon-appliances, neon-library or neon-monitors picks the interior directly.


def top_repos(user, n=2):
    """Most successful public repos: stars, then forks, then most recent push."""
    repos = [r for r in user["repositories"]["nodes"]
             if r.get("name") and r["name"].lower() != LOGIN.lower() and not r.get("isArchived")]
    repos.sort(key=lambda r: (r.get("stargazerCount", 0), r.get("forkCount", 0), r.get("pushedAt", "")), reverse=True)
    return repos[:n]


def fit(words, maxw, px=1):
    """Longest prefix of words that fits maxw logical pixels."""
    out = []
    for w in words:
        if text("silk", " ".join(out + [w]), 0, 0, px)[1] > maxw:
            break
        out.append(w)
    return " ".join(out)


def sign_text(repo):
    words = [w for w in repo["name"].replace("_", "-").split("-") if w]
    title = fit(words[:1], 112, 2) or words[0][:10]
    sub = fit([w.upper() for w in words[1:]], 104) or fit((repo.get("description") or "").upper().split(), 104)
    return title, sub


def interior(repo, slot):
    topics = [t["topic"]["name"] for t in (repo.get("repositoryTopics") or {}).get("nodes", [])]
    for t in topics:
        if t.startswith("neon-") and t[5:] in ("lab", "appliances", "library", "monitors"):
            return t[5:]
    hay = " ".join([repo["name"], repo.get("description") or ""] + topics).lower()
    for kind, keys in THEMES:
        if any(k in hay for k in keys):
            return kind
    return "monitors"


def neon(markup, color, cls=""):
    """Neon tube look: a blurred copy in the glow colour under the crisp letters."""
    import re
    c = f' class="{cls}"' if cls else ""
    glow = re.sub(r'fill="[^"]*"', f'fill="{color}"', markup, count=1)
    return f'<g{c}><g filter="url(#glow)" opacity=".9" shape-rendering="auto">{glow}</g>{markup}</g>'


def marquee(x, y, w, h, step=4):
    """Chase lights around a sign, like a theatre marquee: alternate bulbs blink in turn."""
    pts = [(x + 2 + i, y + 1) for i in range(0, w - 3, step)]
    pts += [(x + w - 2, y + 2 + i) for i in range(step, h - 4, step)]
    pts += [(x + w - 2 - i, y + h - 2) for i in range(0, w - 3, step)]
    pts += [(x + 1, y + h - 2 - i) for i in range(step, h - 4, step)]
    return "".join(f'<rect class="mq{1 + k % 2}" x="{bx}" y="{by}" width="1" height="1" fill="#ffe9a8"/>' for k, (bx, by) in enumerate(pts))


def shops(user):
    parts = json.load(open(os.path.join(SCENE, "shop-parts.json")))
    repos = top_repos(user)
    body, chosen = [], []
    for (x0, x1, col, core, cls), repo in zip(SLOTS, repos):
        title, sub = sign_text(repo)
        cx = (x0 + x1) / 2
        t, tw = text("silk", title, cx, 18, px=2, anchor="middle", fill=core)
        st, sw = text("silk", sub, cx, 28, px=1, anchor="middle", fill="#e9e2ff")
        pw = max(tw, sw) + 12
        rx = round(cx - pw / 2)
        body.append(f'<rect x="{rx}" y="3" width="{pw:.0f}" height="30" fill="#0d0618" stroke="#2b1a44"/>')
        body.append(marquee(rx, 3, round(pw), 30))
        body.append(neon(t, col, cls) + neon(st, "#c9b6ff"))
        body.append(f'<g transform="translate({x0} 0)">{parts[interior(repo, x0)]}</g>')
        chosen.append((repo, title, sub))
    return "".join(body), chosen


def write_shops(user, out):
    body, chosen = shops(user)
    svg = open(os.path.join(SCENE, "shops-bg.svg"), encoding="utf-8").read().replace("<!--SHOPS-->", body).replace("/*CSS*/", "")
    labels = []
    for i, side in enumerate(("left", "right")):
        if i >= len(chosen):
            break
        repo, title, sub = chosen[i]
        label = f"Shop sign: {title} {sub.lower()}. Opens the {repo['name']} repository."
        part = svg.replace('viewBox="0 0 320 90" width="1280"', f'viewBox="{i * 160} 0 160 90" width="640"').replace("LABEL", escape(label, {'"': "&quot;"}))
        with open(os.path.join(out, f"shop-{side}.svg"), "w", encoding="utf-8") as fh:
            fh.write(part)
        labels.append((side, repo["url"], label))
    return labels


def update_readme(path, labels):
    """Point the shop links in the README at the chosen repos."""
    import re
    md = open(path, encoding="utf-8").read()
    for side, url, label in labels:
        md = re.sub(rf'<a href="[^"]*"><img src="assets/scene/shop-{side}\.svg" width="50%" alt="[^"]*"></a>',
                    f'<a href="{url}"><img src="assets/scene/shop-{side}.svg" width="50%" alt="{escape(label, {chr(34): "&quot;"})}"></a>', md)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(md)


# ---------------------------------------------------------------- data screen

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
    # decorative status light
    g, _ = text("silk", "GRID LINK", px0 + 8, 88, fill=YEL)
    out.append(f'<g class="blink" style="animation-duration:1.4s"><rect x="{px0}" y="83" width="4" height="4" fill="{YEL}"/>{g}</g>')
    # stat chips
    chips = [(f"STREAK {cur}D", CYAN), (f"BEST {longest}D", PURP), (f"REPOS {user['repositories']['totalCount']}", GREEN)]
    x = 44
    for label, col in chips:
        g, w = text("silk", label, x + 4, 88, fill=col)
        out.append(f'<rect x="{x + .5:g}" y="80.5" width="{round(w) + 7}" height="10" fill="none" stroke="{col}" stroke-opacity=".6"/>{g}')
        x += w + 14
    alt = (f"{cal['totalContributions']} contributions in the last 12 months, current streak {cur} days, "
           f"longest streak {longest} days, top languages: " + ", ".join(n for n, _, _ in langs) +
           ". Below it, a rainy neon street with traffic.")
    return "".join(out), "".join(css), alt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist")
    ap.add_argument("--fixture", help="read the user data from a JSON file instead of the API")
    ap.add_argument("--readme", help="README to update with links to the chosen repos")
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
    with open(os.path.join(args.out, "city.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    labels = write_shops(user, args.out)
    write_terminal(user, args.out)
    if args.readme:
        update_readme(args.readme, labels)
    print("wrote", sorted(os.listdir(args.out)), "shops:", [u for _, u, _ in labels])


if __name__ == "__main__":
    main()
