#!/usr/bin/env python3
"""Fills the neon city with live public profile data, once a day.

- city.svg: the ramen bar's window sign counts contributions of the last year
  as bowls served; the chalkboard lists the top languages.
- about.svg: the terminal names the two most recently pushed public repos.
- shop-left/right.svg: the two most successful public repos get the shop fronts.

Only public data is read. Needs GITHUB_TOKEN (the Actions token is enough).

Local preview without network: python scripts/render.py --fixture fixture.json
"""
import argparse, datetime as dt, json, os, urllib.request
from xml.sax.saxutils import escape

LOGIN = os.environ.get("PROFILE_LOGIN", "simon-mzb")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENE = os.path.join(ROOT, "assets", "scene")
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
    pullRequests(states: MERGED) { totalCount }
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
    # the final prompt line must stay inside the board (inner bottom at y 102)
    lx, ly0, width = 47, 22, 230
    lh = min(10.5, int((100 - ly0) / len(lines) * 2) / 2)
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
        label = f"Featured project shop: {title} {sub.lower()}. Click to open the {repo['name']} repository."
        import re
        h = int(re.search(r'viewBox="0 0 320 (\d+)"', svg).group(1))
        part = svg.replace(f'viewBox="0 0 320 {h}" width="1280"', f'viewBox="{i * 160} 0 160 {h}" width="640"').replace("LABEL", escape(label, {'"': "&quot;"}))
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


# ---------------------------------------------------------------- bazaar

def streak(user):
    """Current run of days with at least one contribution (today may still be empty)."""
    days = [d for w in user["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    if days and days[-1]["contributionCount"] == 0:
        days = days[:-1]
    n = 0
    for d in reversed(days):
        if d["contributionCount"] == 0:
            break
        n += 1
    return n


def holo(markup, col):
    """Hologram look for render-time text: colour fringes, glow, crisp core."""
    import re
    l = re.sub(r'<g fill="[^"]*"', '<g fill="#ff2a6d" opacity=".4" transform="translate(-1 0)"', markup, count=1)
    r = re.sub(r'<g fill="[^"]*"', '<g fill="#05d9e8" opacity=".4" transform="translate(1 0)"', markup, count=1)
    return l + r + neon(markup, col)


def stat_panel(x, y, w, h, big, small, col, core, cls):
    """A small holo panel: the number big, what it means in plain words below it."""
    cx = x + w / 2
    t, _ = text("silk", big, cx, y + 12, px=2, anchor="middle", fill=core)
    b, bw = text("silk", small, cx, y + h - 3, px=1, anchor="middle", fill="#ffffff")
    lines = "".join(f'<rect x="{x}" y="{yy}" width="{w}" height="1" fill="#05030a" opacity=".3"/>' for yy in range(y + 2, y + h - 1, 2))
    return (f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}" opacity=".10"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="1" fill="{col}" opacity=".6"/>{holo(t, col)}{lines}'
            f'<rect x="{cx - bw / 2 - 2:.0f}" y="{y + h - 9}" width="{bw + 4:.0f}" height="8" fill="#05030a" opacity=".7"/>{b}</g>')


def shop_stats(user):
    """Grill: current streak. Repair: merged pull requests. Florist: stars on public repos."""
    stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    prs = user.get("pullRequests", {}).get("totalCount", 0)
    return {"GRILL": stat_panel(150, 82, 38, 20, f"{streak(user)}D", "STREAK", "#ffd319", "#fff6c8", "hf2"),
            "REPAIR": stat_panel(203, 72, 52, 20, f"{prs}", "MERGED PRS", "#05d9e8", "#d8fcff", "hf3"),
            "FLOWERS": stat_panel(285, 56, 28, 20, f"{stars}", "STARS", "#3dffa0", "#d8ffe8", "hf")}, (streak(user), prs, stars)

def bazaar(user):
    """Ramen window sign: contributions of the last year as bowls served. Chalkboard: top languages."""
    total = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    # hologram in the window: number with chromatic fringes and scanlines
    t, _ = text("silk", f"{total}", 48, 68, px=2, anchor="middle", fill="#ffd6e8")
    b, _ = text("silk", "BOWLS", 48, 76, px=1, anchor="middle", fill="#c9fbff")
    fr_l = t.replace('fill="#ffd6e8"', 'fill="#ff2a6d" opacity=".4" transform="translate(-1 0)"', 1)
    fr_r = t.replace('fill="#ffd6e8"', 'fill="#05d9e8" opacity=".4" transform="translate(1 0)"', 1)
    lines = "".join(f'<rect x="30" y="{y}" width="36" height="1" fill="#2a0a1a" opacity=".35"/>' for y in range(58, 78, 2))
    plain, pw = text("silk", "CONTRIBS", 48, 84, px=1, anchor="middle", fill="#ffffff")
    sign = (f'<g class="hf"><rect x="30" y="56" width="36" height="22" fill="#ff2a6d" opacity=".08"/>{fr_l}{fr_r}'
            f'{neon(t, PINK)}{b}{lines}</g>'
            f'<rect x="{48 - pw / 2 - 2:.0f}" y="78" width="{pw + 4:.0f}" height="8" fill="#05030a" opacity=".7"/>{plain}')
    board = []
    for k, (name, share, col) in enumerate(languages(user["repositories"])[:3]):
        y = 78 + k * 5
        g, _ = text("silk", name[:2], 110, y, px=.8, fill="#e8f0e8")
        board.append(f'{g}<rect x="118" y="{y - 3}" width="{max(1, round(share * 5))}" height="2" fill="{escape(col)}"/>')
    return sign, "".join(board), f"{total} bowls served"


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
    os.makedirs(args.out, exist_ok=True)
    sign, board, _ = bazaar(user)
    panels, (st, prs, stars) = shop_stats(user)
    svg = open(os.path.join(SCENE, "city-bg.svg"), encoding="utf-8").read()
    svg = svg.replace("<!--BOWLS-->", sign).replace("<!--MENU-->", board)
    for k, v in panels.items():
        svg = svg.replace(f"<!--{k}-->", v)
    svg = svg.replace("/*CSS*/", "").replace(
        "LABEL", escape(f"Bazaar above a rainy neon street: a ramen bar whose neon window sign counts {user['contributionsCollection']['contributionCalendar']['totalContributions']} bowls, "
                        f"one for each contribution this year, a skewer grill showing a {st}-day streak, a repair shop with {prs} merged pull requests, a florist with {stars} stars, people with neon umbrellas, traffic and the occasional police chase."))
    with open(os.path.join(args.out, "city.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    labels = write_shops(user, args.out)
    write_terminal(user, args.out)
    if args.readme:
        update_readme(args.readme, labels)
    print("wrote", sorted(os.listdir(args.out)), "shops:", [u for _, u, _ in labels])


if __name__ == "__main__":
    main()
