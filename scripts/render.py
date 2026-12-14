#!/usr/bin/env python3
"""Fills the neon city with live public profile data, once a day.

- city.svg: the ramen bar's window sign counts contributions of the last year
  as bowls served; the chalkboard lists the top languages.
- about.svg: the terminal names the two most recently pushed public repos.
- shop-left/right.svg: the two most successful public repos get the shop fronts.

Only public data is read. Needs GITHUB_TOKEN (the Actions token is enough).

Local preview without network: python scripts/render.py --fixture fixture.json
"""
import argparse, datetime as dt, json, os, random, urllib.request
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
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    pullRequests(states: MERGED) { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        name description url stargazerCount forkCount pushedAt createdAt isArchived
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


VT_USED = set()


def vt_text(s, x, y, px=0.4):
    """VT323 text as <use> references to one outline per character (see vt_defs)."""
    sc = px / 40
    parts, cx = [], x
    for c in s:
        c = c if c in VT else "?"
        adv, d = VT[c]
        if d:
            VT_USED.add(c)
            parts.append(f'<use href="#vg{ord(c)}" transform="translate({cx:.2f} {y:g}) scale({sc:g} {-sc:g})"/>')
        cx += adv * sc
    return "".join(parts), cx - x


def vt_defs():
    return "<defs>" + "".join(f'<path id="vg{ord(c)}" d="{VT[c][1]}"/>' for c in sorted(VT_USED)) + "</defs>"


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
    return vt_defs() + "".join(texts) + "".join(covers) + prompt, "".join(css), alt


def write_terminal(user, out):
    body, css, alt = terminal(user)
    svg = open(os.path.join(SCENE, "about-bg.svg"), encoding="utf-8").read()
    svg = svg.replace("<!--TERM-->", body).replace("/*CSS*/", css + PHASE_CSS).replace("LABEL", escape(alt, {'"': "&quot;"}))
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


HAND = ["..k.....", ".kwk....", ".kwk....", ".kwkkk..", ".kwwwwkk", "kkwwwwwk", "kwwwwwwk", ".kwwwwk.", "..kkkk.."]


def pixels(rows, colors, x0, y0):
    return "".join(f'<rect x="{x0 + x}" y="{y0 + y}" width="1" height="1" fill="{colors[c]}"/>'
                   for y, row in enumerate(rows) for x, c in enumerate(row) if c in colors)


def runs(px):
    """Pixels {(x, y): colour} as one stroked path per colour, one horizontal run per segment."""
    by = {}
    for (x, y), c in px.items():
        by.setdefault(c, {}).setdefault(y, []).append(x)
    out = []
    for c, rows in by.items():
        d = []
        for y in sorted(rows):
            xs = sorted(rows[y]); s = p = xs[0]; end = None
            for x in xs[1:] + [None]:
                if x is not None and x == p + 1:
                    p = x; continue
                d.append(f"M{s} {y}.5h{p - s + 1}" if end is None else f"m{s - end} 0h{p - s + 1}")
                end = p + 1
                if x is not None: s = p = x
        out.append(f'<path stroke="{c}" d="{"".join(d)}"/>')
    return "".join(out)


def frame(x, y, w, h, k):
    """Pixel-art bezel: dark outline with cut corners, bevelled metal, corner brackets with rivets,
    screws along the long edges, grime, a rust streak, mounting brackets and chains to the pipe."""
    P = {}
    put = lambda px, py, c: P.__setitem__((px, py), c)
    for i in range(x + 1, x + w - 1):
        put(i, y, "#05030a"); put(i, y + h - 1, "#05030a")
        put(i, y + 1, "#5a4e7a"); put(i, y + 2, "#3a2e54")                      # lit top bevel
        put(i, y + h - 2, "#140e22"); put(i, y + h - 3, "#22183a")              # shaded bottom bevel
    for j in range(y + 1, y + h - 1):
        put(x, j, "#05030a"); put(x + w - 1, j, "#05030a")
        if y + 1 <= j <= y + h - 2:
            put(x + 1, j, "#4a3e66"); put(x + w - 2, j, "#140e22")
        if y + 2 <= j <= y + h - 3:
            put(x + 2, j, "#33284c"); put(x + w - 3, j, "#22183a")
    for i in range(x + 3, x + w - 3):
        put(i, y + 3, "#030208")                                                # inner shadow
    r = random.Random(f"frame{k}")
    for _ in range(w // 6):                                                     # grime on the bevel
        i = r.randrange(x + 2, x + w - 2)
        put(i, r.choice((y + 1, y + 2, y + h - 2, y + h - 3)), r.choice(("#2a2040", "#1a1228", "#4a3a5e")))
    for sx in range(x + 12, x + w - 10, 14):                                    # screws along top and bottom
        put(sx, y + 1, "#a8acc4"); put(sx, y + 2, "#3a3f58")
        put(sx, y + h - 2, "#8a8fa8"); put(sx, y + h - 3, "#2a2f48")
    for cx_, cy_, dx, dy in ((x, y, 1, 1), (x + w - 1, y, -1, 1), (x, y + h - 1, 1, -1), (x + w - 1, y + h - 1, -1, -1)):
        for t in range(5):                                                      # L-shaped corner bracket
            put(cx_ + dx * t, cy_ + dy, "#6a6f88"); put(cx_ + dx, cy_ + dy * t, "#6a6f88")
            put(cx_ + dx * t, cy_ + dy * 2, "#3a3f58"); put(cx_ + dx * 2, cy_ + dy * t, "#3a3f58")
        put(cx_ + dx * 2, cy_ + dy * 2, "#d8dcf0"); put(cx_ + dx * 3, cy_ + dy * 3, "#05030a")
        P.pop((cx_, cy_), None)                                                 # cut corner
    rx = x + w - 3                                                             # rust streak under a rivet
    for j, c in ((y + h, "#5a2e2a"), (y + h + 1, "#3a1e1e")):
        put(rx, j, c)
    for bx in (x + 10, x + w - 11):                                            # mounting brackets and chains
        put(bx - 1, y - 1, "#6a6f88"); put(bx, y - 1, "#8a8fa8"); put(bx + 1, y - 1, "#6a6f88")
        for j in range(-4, y - 1):
            put(bx, j, "#6a6f88" if j % 2 else "#3a3f58")
    return runs(P)


def tube_pixels(x, y, w, h, gap):
    """A bent neon tube with rounded corners and a gap where it turns behind the box."""
    T = set()
    for i in range(x + 1, x + w - 1):
        if not (gap <= i < gap + 5): T.add((i, y))
        T.add((i, y + h - 1))
    for j in range(y + 1, y + h - 1):
        T.add((x, j)); T.add((x + w - 1, j))
    return T


LANG_TAG = False   # small tag with the repo's main language under each sign (off: it read like a random word)


def sign(repo, x0, x1, col, core, cls, k):
    """A hanging lightbox: detailed metal bezel, a bent neon tube with clips and electrodes, the repo name
    in neon, a subtitle, a glass glare now and then, and a small tag below with the main language."""
    title, sub = sign_text(repo)
    cx = (x0 + x1) / 2
    t, tw = text("silk", title, cx, 20, px=2, anchor="middle", fill=core)
    st, sw = text("silk", sub, cx, 27, px=1, anchor="middle", fill="#e9e2ff")
    lo, hi = (23, 157) if x0 < 160 else (163, 297)          # stay inside this half of the slice
    w = min(round(max(tw, sw) + 28), hi - lo); w -= w % 2
    x, y, h = min(max(round(cx - w / 2), lo), hi - w), 1, 34
    cx = x + w / 2
    t, tw = text("silk", title, cx, 20, px=2, anchor="middle", fill=core)
    st, sw = text("silk", sub, cx, 27, px=1, anchor="middle", fill="#e9e2ff")
    o = [f'<rect x="{x + 3}" y="{y + 4}" width="{w - 6}" height="{h - 7}" fill="#07040e"/>'
         f'<rect x="{x + 3}" y="{y + 4}" width="{w - 6}" height="{h - 7}" fill="{col}" opacity=".05"/>',
         frame(x, y, w, h, k)]
    gap = x + w - 18
    T = tube_pixels(x + 4, y + 5, w - 8, h - 10, gap)
    tp = runs({p: col for p in T})
    o.append(f'<g class="{cls}"><g filter="url(#glow)" opacity=".85" shape-rendering="auto">{tp}</g>'
             f'<g opacity=".75">{runs({p: core for p in T})}</g></g>')
    clips = {}
    for i in range(x + 14, x + w - 12, 18):                                    # tube clips
        for yy in (y + 4, y + 6, y + h - 6, y + h - 4):
            clips[(i, yy)] = "#2a2440"
    for e in (gap - 1, gap + 5):                                               # electrodes at the gap
        clips[(e, y + 5)] = "#9a9fb8"; clips[(e, y + 4)] = "#4a4e66"
    o.append(runs(clips))
    o.append(neon(t, col, cls) + neon(st, "#c9b6ff"))
    # brass plate with the year the project was started riveted over the top edge, vent slots in the bottom bevel
    est = f"EST. {repo['createdAt'][:4]}" if repo.get("createdAt") else "ON TAP"
    pt, pw = text("silk", est, cx, y + 4, anchor="middle", fill="#2a1a08")
    pw = round(pw) + 8; px_ = round(cx - pw / 2)
    plate = {}
    for i in range(px_, px_ + pw):
        plate[(i, y - 2)] = "#05030a"; plate[(i, y + 5)] = "#05030a"
        plate[(i, y - 1)] = "#ffe08a"; plate[(i, y + 4)] = "#a87a20"
    for j in range(y - 1, y + 5):
        plate[(px_, j)] = "#05030a"; plate[(px_ + pw - 1, j)] = "#05030a"
    for rx_ in (px_ + 2, px_ + pw - 3):
        plate[(rx_, y + 1)] = "#fff6c8"; plate[(rx_, y + 2)] = "#7a5410"
    vents = {}
    for i in range(round(cx) - 12, round(cx) + 12, 3):
        vents[(i, y + h - 2)] = "#05030a"; vents[(i + 1, y + h - 2)] = "#05030a"
    o.append(f'<rect x="{px_ + 1}" y="{y}" width="{pw - 2}" height="4" fill="#d8a838"/>{runs(plate)}{pt}{runs(vents)}')
    o.append(f'<clipPath id="sc{k}"><rect x="{x + 3}" y="{y + 4}" width="{w - 6}" height="{h - 7}"/></clipPath>'
             f'<g clip-path="url(#sc{k})"><path class="glare" style="animation-delay:-{k * 3.1:.1f}s" d="M{x - 10},{y + h} l9,-{h} h3 l-9,{h}z" fill="#ffffff" opacity="0"/></g>')
    langs = repo.get("languages", {}).get("edges", []) if LANG_TAG else []
    if langs:
        n = langs[0]["node"]
        name = ABBR.get(n["name"], n["name"]) if len(n["name"]) > 8 else n["name"]
        _, lw = text("silk", name, 0, 0)
        tw2 = round(lw) + 11
        tx, ty = x + 8, y + h + 2
        lt, _ = text("silk", name, tx + 7, ty + 6, fill="#d8d0ec")
        tag = {}
        for i in range(tx, tx + tw2):
            tag[(i, ty)] = "#3a2e52"; tag[(i, ty + 7)] = "#0a0612"
        for j in range(ty, ty + 8):
            tag[(tx, j)] = "#2a2040"; tag[(tx + tw2 - 1, j)] = "#0a0612"
        tag[(tx + 2, y + h)] = tag[(tx + 2, y + h + 1)] = "#6a6f88"
        tag[(tx + tw2 - 3, y + h)] = tag[(tx + tw2 - 3, y + h + 1)] = "#6a6f88"
        tag[(tx + tw2 - 3, ty + 2)] = "#8a8fa8"
        o.append(f'<rect x="{tx + 1}" y="{ty + 1}" width="{tw2 - 2}" height="6" fill="#120c1e"/>{runs(tag)}'
                 f'<rect x="{tx + 3}" y="{ty + 3}" width="2" height="2" fill="{escape(n["color"] or col)}"/>{lt}')
    o.append(f'<g class="tap"><g transform="translate({x + w - 9} {y + h - 9})">{runs({(i, j): {"k": "#05030a", "w": "#f4ecff"}[c] for j, row in enumerate(HAND) for i, c in enumerate(row) if c in "kw"})}</g></g>'
             f'<circle class="ring" cx="{x + w - 7}" cy="{y + h - 9}" r="3" fill="none" stroke="{col}" stroke-width=".8" shape-rendering="auto"/>')
    return "".join(o), title, sub


def shops(user):
    repos = top_repos(user)
    body, chosen = [], []
    for k, ((x0, x1, col, core, cls), repo) in enumerate(zip(SLOTS, repos)):
        markup, title, sub = sign(repo, x0, x1, col, core, cls, k)
        body.append(markup)
        chosen.append((repo, title, sub))
    return "".join(body), chosen


def write_shops(user, out):
    body, chosen = shops(user)
    svg = open(os.path.join(SCENE, "shops-bg.svg"), encoding="utf-8").read().replace("<!--SHOPS-->", body).replace("/*CSS*/", PHASE_CSS)
    labels = []
    for i, side in enumerate(("left", "right")):
        if i >= len(chosen):
            break
        repo, title, sub = chosen[i]
        label = f"Neon balcony bar, featured project on tap: {title} {sub.lower()}. Click to open the {repo['name']} repository."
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


def holo(markup, col, fringe=.22):
    """Hologram look for render-time text: faint colour fringes, glow, crisp core."""
    import re
    l = re.sub(r'<g fill="[^"]*"', f'<g fill="#ff2a6d" opacity="{fringe}" transform="translate(-1 0)"', markup, count=1)
    r = re.sub(r'<g fill="[^"]*"', f'<g fill="#05d9e8" opacity="{fringe}" transform="translate(1 0)"', markup, count=1)
    return l + r + neon(markup, col)


def label_plate(cx, y, label, col, core):
    """The caption under every shop number, in one style: dark plate, thin line in the shop colour, light text.
    y is the top of the plate (8 high). It does not flicker, so it always reads."""
    b, bw = text("silk", label, cx, y + 7, px=1, anchor="middle", fill=core)
    x = round(cx - bw / 2 - 3)
    return (f'<rect x="{x}" y="{y}" width="{round(bw) + 6}" height="9" fill="#05030a" opacity=".88"/>'
            f'<rect x="{x}" y="{y}" width="{round(bw) + 6}" height="1" fill="{col}" opacity=".8"/>{b}')


def stat_panel(x, y, w, h, big, small, col, core, cls):
    """A small holo panel: the number big, what it means in plain words below it."""
    cx = x + w / 2
    t, tw = text("silk", big, cx, y + 12, px=2, anchor="middle", fill=core)
    if tw + 4 > w:   # a long number widens the panel around its centre
        w = round(tw + 4); x = min(round(cx - w / 2), 318 - w); cx = x + w / 2
        t, tw = text("silk", big, cx, y + 12, px=2, anchor="middle", fill=core)
    lines = "".join(f'<rect x="{x}" y="{yy}" width="{w}" height="1" fill="#05030a" opacity=".15"/>' for yy in range(y + 2, y + 13, 2))
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h - 6}" fill="#05030a" opacity=".55"/>'
            f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h - 6}" fill="{col}" opacity=".10"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="1" fill="{col}" opacity=".6"/>{holo(t, col)}{lines}</g>'
            + label_plate(cx, y + h - 9, small, col, core))


def calendar_days(user):
    days = [d for w in user["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return sorted(days, key=lambda d: d["date"])


def best_run(user):
    best = run = 0
    for d in calendar_days(user):
        run = run + 1 if d["contributionCount"] else 0
        best = max(best, run)
    return best


def compact(n):
    return f"{n / 1000:.1f}K".replace(".0K", "K") if n >= 1000 else str(n)


def stat_pool(user):
    """Every stat a shop panel can show: (key, value, number text, long label, short label, minimum to look good).
    Stars or PRs may stay small for a long time, so each panel falls back to the next stat that looks decent."""
    repos = user["repositories"]["nodes"]
    days = calendar_days(user)
    cc = user["contributionsCollection"]
    v = {"streak": streak(user), "run": best_run(user),
         "prs": user.get("pullRequests", {}).get("totalCount", 0),
         "stars": sum(r.get("stargazerCount", 0) for r in repos),
         "active": sum(1 for d in days if d["contributionCount"]),
         "commits": cc.get("totalCommitContributions", 0),
         "repos": user["repositories"].get("totalCount", len(repos)),
         "langs": len({e["node"]["name"] for r in repos for e in r["languages"]["edges"]}),
         "topday": max((d["contributionCount"] for d in days), default=0)}
    meta = {"streak": ("{}D", "STREAK", "STREAK", 3), "run": ("{}D", "BEST RUN", "RUN", 5),
            "prs": ("{}", "MERGED PRS", "PRS", 3), "stars": ("{}", "STARS", "STARS", 10),
            "active": ("{}", "ACTIVE DAYS", "DAYS", 10), "commits": ("{}", "COMMITS", "COMMITS", 20),
            "repos": ("{}", "REPOS", "REPOS", 3), "langs": ("{}", "LANGUAGES", "LANGS", 3),
            "topday": ("{}", "BEST DAY", "TOP DAY", 5)}
    return {k: (v[k], meta[k][0].format(compact(v[k])), *meta[k][1:]) for k in meta}


PANELS = [  # marker, x, y, w, h, colours, flicker class, preferred stats in order
    ("GRILL", 150, 82, 38, 20, "#ffd319", "#fff6c8", "hf2", ["streak", "run", "active", "topday", "commits"]),
    ("REPAIR", 203, 72, 52, 20, "#05d9e8", "#d8fcff", "hf3", ["prs", "commits", "active", "repos", "langs"]),
    ("FLOWERS", 285, 56, 28, 20, "#3dffa0", "#d8ffe8", "hf", ["stars", "repos", "langs", "run", "active"])]


def pick_stats(pool, panels=PANELS):
    """Each panel takes its first preferred stat that clears its minimum and is not shown elsewhere.
    If none does, it takes the unused stat that is largest relative to its minimum."""
    used, out = set(), {}
    for name, *_, prefs in panels:
        ok = [k for k in prefs if k not in used and pool[k][0] >= pool[k][4]]
        k = ok[0] if ok else max((k for k in pool if k not in used), key=lambda k: pool[k][0] / pool[k][4])
        used.add(k); out[name] = k
    return out


ZERO = {"GRILL": ("HOT", "SKEWERS"), "REPAIR": ("FIX", "ANYTHING"), "FLOWERS": ("NEW", "BLOOMS")}


def shop_stats(user):
    pool = stat_pool(user)
    choice = pick_stats(pool)
    panels, said = {}, []
    for name, x, y, w, h, col, core, cls, _ in PANELS:
        val, big, long_, short, _m = pool[choice[name]]
        label = long_ if text("silk", long_, 0, 0)[1] <= w + 12 else short
        if val == 0:   # nothing worth showing yet: each shop shows its own little slogan instead
            big, label = ZERO[name]; long_ = f"{big} {label}".lower()
        panels[name] = stat_panel(x, y, w, h, big, label, col, core, cls)
        said.append(f"{big} {long_.lower()}")
    return panels, said


ABBR = {"Python": "PY", "Jupyter Notebook": "NB", "TypeScript": "TS", "JavaScript": "JS", "HTML": "HTML", "CSS": "CSS",
        "Shell": "SH", "R": "R", "C++": "C++", "C#": "C#", "C": "C", "Java": "JAVA", "Go": "GO", "Rust": "RUST",
        "TeX": "TEX", "Kotlin": "KT", "Swift": "SWFT", "Ruby": "RB", "PHP": "PHP", "Dart": "DART", "Other": "ETC"}


def bazaar(user):
    """Ramen window sign: contributions of the last year. Chalkboard: top languages."""
    total = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    t, _ = text("silk", compact(total) if total else "OPEN", 48, 68, px=2, anchor="middle", fill="#ffd6e8")
    fr_l = t.replace('fill="#ffd6e8"', 'fill="#ff2a6d" opacity=".22" transform="translate(-1 0)"', 1)
    fr_r = t.replace('fill="#ffd6e8"', 'fill="#05d9e8" opacity=".22" transform="translate(1 0)"', 1)
    # a little steaming bowl under the number: the counter still reads as "bowls served"
    bowl = ('<g transform="translate(44 71)"><rect x="0" y="2" width="9" height="1" fill="#ff8ab0"/><rect x="1" y="3" width="7" height="1" fill="#ff2a6d"/>'
            '<rect x="2" y="4" width="5" height="1" fill="#c81e56"/><rect x="2" y="1" width="1" height="1" fill="#ffd319"/><rect x="5" y="1" width="2" height="1" fill="#fff6c8"/>'
            '<rect x="7" y="-2" width="1" height="4" fill="#e8e0d0"/><rect x="8" y="-3" width="1" height="4" fill="#e8e0d0"/></g>')
    lines = "".join(f'<rect x="30" y="{y}" width="36" height="1" fill="#2a0a1a" opacity=".18"/>' for y in range(58, 70, 2))
    sign = (f'<rect x="30" y="56" width="36" height="22" fill="#05030a" opacity=".45"/>'
            f'<g class="hf"><rect x="30" y="56" width="36" height="22" fill="#ff2a6d" opacity=".08"/>{fr_l}{fr_r}'
            f'{neon(t, PINK)}{bowl}{lines}</g>' + label_plate(48, 78, "CONTRIBS" if total else "NOODLES", PINK, "#ffd6e8"))
    # chalkboard: three dishes of the day, one per top language, with a bar for its share
    board = [f'<rect x="104.5" y="71.5" width="22" height="22" fill="#14201c" stroke="#6a4a2a"/>'
             f'<path d="M107,95 l-2,5 M124,95 l2,5" stroke="#5a3a2a" stroke-width="1"/>'
             f'<rect x="107" y="74" width="17" height="1" fill="#e8f0e8" opacity=".35"/>']
    for k, (name, share, col) in enumerate(languages(user["repositories"])[:3]):
        y = 81 + k * 6
        ab = ABBR.get(name, name[:3].upper())
        g, gw = text("silk", ab, 107, y, px=1, fill="#e8f0e8")
        if gw > 13:
            g, gw = text("silk", ab[:2], 107, y, px=1, fill="#e8f0e8")
        board.append(f'{g}<rect x="121" y="{y - 4}" width="3" height="4" fill="#0c1410"/>'
                     f'<rect x="121" y="{y - max(1, round(share * 4))}" width="3" height="{max(1, round(share * 4))}" fill="{escape(col)}"/>')
    return sign, "".join(board), f"{total} contributions this year"


# ---------------------------------------------------------------- time of day, events, zeppelin

PHASE_CSS = ""   # set in main(): which variant of the scene the slices show


def self_commits():
    """Days on which this workflow committed to the profile repo ({date: count}), so the stats
    do not count the city's own daily updates as contributions."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", ROOT, "log", "--format=%ad", "--date=short", "--fixed-strings",
                              "--grep=Update the neon city"], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return {}
    days = {}
    for d in out.split():
        days[d] = days.get(d, 0) + 1
    return days


def discount_self(user, own):
    cal = user["contributionsCollection"]["contributionCalendar"]
    removed = 0
    for w in cal.get("weeks", []):
        for d in w["contributionDays"]:
            n = min(own.get(d["date"], 0), d["contributionCount"])
            d["contributionCount"] -= n; removed += n
    cal["totalContributions"] = max(0, cal["totalContributions"] - removed)
    cc = user["contributionsCollection"]
    if "totalCommitContributions" in cc:
        cc["totalCommitContributions"] = max(0, cc["totalCommitContributions"] - removed)


def city_clock(now):
    """Local time of the city: UTC plus CITY_UTC_OFFSET hours, plus one hour in summer when CITY_DST=eu
    (last Sunday of March to last Sunday of October, switching at 01:00 UTC)."""
    off = int(os.environ.get("CITY_UTC_OFFSET", "0"))
    if os.environ.get("CITY_DST") == "eu":
        def last_sunday(month):
            d = dt.datetime(now.year, month, 31 if month in (3, 10) else 30, 1, tzinfo=dt.timezone.utc)
            return d - dt.timedelta(days=(d.weekday() + 1) % 7)
        if last_sunday(3) <= now < last_sunday(10):
            off += 1
    return now + dt.timedelta(hours=off), off


def sun_times(local, std_off):
    """Rough sunrise and sunset in local hours for latitude CITY_LAT, from the day of the year.
    Good to a quarter of an hour or so, which is all the sky needs."""
    import math
    lat = math.radians(float(os.environ.get("CITY_LAT", "50")))
    n = local.timetuple().tm_yday
    decl = math.radians(23.44) * math.sin(2 * math.pi * (284 + n) / 365)
    x = max(-1.0, min(1.0, -math.tan(lat) * math.tan(decl)))
    half = math.degrees(math.acos(x)) / 15                        # half the day length, in hours
    noon = 12.3                                                   # solar noon in standard time, roughly
    return noon - half, noon + half


def phase_of(now):
    """Dawn around sunrise, day, dusk around sunset, night, on the city's clock and season."""
    local, off = city_clock(now)
    std = int(os.environ.get("CITY_UTC_OFFSET", "0"))
    rise, sset = sun_times(local, std)
    rise += off - std; sset += off - std                          # summer time shifts the clock, not the sun
    h = local.hour + local.minute / 60
    if rise - .75 <= h < rise + 1.5: return "dawn"
    if rise + 1.5 <= h < sset - 1: return "day"
    if sset - 1 <= h < sset + .75: return "dusk"
    return "night"


def big_day(user):
    """True when today or yesterday had a lot of contributions compared with a usual active day."""
    days = calendar_days(user)
    active = sorted(d["contributionCount"] for d in days if d["contributionCount"])
    if not active:
        return False
    median = active[len(active) // 2]
    recent = max((d["contributionCount"] for d in days[-2:]), default=0)
    return recent >= max(8, 3 * median)


def phase_css(phase, party, event):
    css = {"dawn": ".sky-dawn{display:inline}.tint{fill:#ffa070;opacity:.10;mix-blend-mode:screen}.crowd2,.djon{display:none}.lastcall{display:inline}",
           "day": ".sky-day{display:inline}.tint{fill:#a8b8d8;opacity:.16;mix-blend-mode:screen}.crowd1,.crowd2,.djon,.cones{display:none}.closed{display:inline}",
           "dusk": ".sky-dusk{display:inline}.tint{fill:#ff6a8a;opacity:.07;mix-blend-mode:screen}.djon{display:none}",
           "night": ""}[phase]
    if party or event:
        css += ".party{display:inline}.closed,.lastcall{display:none}.crowd1,.crowd2,.djon,.cones{display:inline}"
    if event:
        css += ".fw{display:inline}"
    return css


def newest_repo(user):
    repos = [r for r in user["repositories"]["nodes"] if r.get("createdAt") and r["name"].lower() != LOGIN.lower()]
    return max(repos, key=lambda r: r["createdAt"]) if repos else None


ZEPPELIN = False   # the airship is switched off for now; set to True to bring it back


def zeppelin(repo):
    """A slow airship crossing the sky with an LED banner naming the newest project."""
    if not repo or not ZEPPELIN:
        return "", ""
    words = [w.upper() for w in repo["name"].replace("_", "-").split("-") if w]
    label = "NEW: " + (fit(words, 74) or words[0][:12])
    t, tw = text("silk", label, 0, 0)
    bw = round(tw) + 6
    L = bw + 30
    P = {}
    import math
    for x in range(L):
        u = (x - L / 2) / (L / 2)
        half = max(1, round(6.5 * math.sqrt(max(0, 1 - u ** 4))))
        for yy in range(7 - half, 7 + half):
            c = "#3a2e52"
            if yy <= 7 - half + 1: c = "#5a4e7a"
            elif yy >= 7 + half - 2: c = "#1e1630"
            if x % 7 == 3 and 7 - half + 1 < yy < 7 + half - 2: c = "#32284a"
            P[(x, yy)] = c
        P[(x, 7 - half - 1)] = P[(x, 7 + half)] = "#05030a"
    for k in range(4):                                                        # tail fins on the right
        for fx in range(L - 6 + k, L + 1):
            P[(fx, 1 + k)] = "#2a2040"; P[(fx, 12 - k)] = "#2a2040"
    gx = L // 2 - 7
    for x in range(gx, gx + 14):                                              # gondola
        for yy in (14, 15, 16):
            P[(x, yy)] = "#2a2440"
        P[(x, 17)] = "#05030a"
    for x in range(gx + 2, gx + 13, 3):
        P[(x, 15)] = "#ffd319"
    bx = (L - bw) // 2 - 3
    zep = (runs(P) + f'<rect x="{bx}" y="4" width="{bw}" height="7" fill="#05030a"/>'
           f'<rect x="{bx}" y="4" width="{bw}" height="7" fill="{PINK}" opacity=".08"/>'
           + neon(text("silk", label, bx + 3, 10, fill="#ffd0de")[0], PINK, "fk")
           + f'<rect class="blink" x="-1" y="7" width="1" height="1" fill="{GREEN}"/>'
           f'<rect class="blink" x="{L}" y="7" width="1" height="1" fill="#ff3030" style="animation-delay:-.8s"/>'
           f'<path d="M{L / 2 - 1},17 L{L / 2 - 14},60 L{L / 2 + 10},60 L{L / 2 + 1},17Z" fill="#7ef9ff" opacity=".07" shape-rendering="auto"/>')
    css = ("@keyframes zep{from{transform:translate(330px,20px)}to{transform:translate(" + str(-L - 12) + "px,24px)}}"
           ".zep{animation:zep 90s linear infinite;animation-delay:-30s}")
    return f'<g class="zep"><g class="bobz">{zep}</g></g>', css + ".bobz{animation:bobz 3.1s ease-in-out infinite alternate}@keyframes bobz{to{transform:translateY(1.5px)}}"


def write_hero(user, out, phase, event):
    repo = newest_repo(user)
    zep, zcss = zeppelin(repo)
    svg = open(os.path.join(SCENE, "hero-bg.svg"), encoding="utf-8").read()
    when = {"dawn": "at dawn", "day": "on an overcast day", "dusk": "at dusk", "night": "at night"}[phase]
    label = (f"SIMON-MZB in pink neon on a rooftop above a rainy pixel-art city {when}, where a black cat sometimes wanders"
             + (f", an airship advertises the newest project, {repo['name']}" if repo and ZEPPELIN else "")
             + (", fireworks over the skyline" if event else "") + ". NLP, human-centred AI, data.")
    svg = svg.replace("<!--ZEP-->", zep).replace("/*CSS*/", zcss + PHASE_CSS).replace("LABEL", escape(label, {'"': "&quot;"}))
    with open(os.path.join(out, "hero.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist")
    ap.add_argument("--fixture", help="read the user data from a JSON file instead of the API")
    ap.add_argument("--readme", help="README to update with links to the chosen repos")
    ap.add_argument("--phase", choices=["auto", "dawn", "day", "dusk", "night"], default="auto")
    ap.add_argument("--party", action="store_true", help="force the weekend party on the balcony")
    ap.add_argument("--event", action="store_true", help="force the fireworks of a big contribution day")
    args = ap.parse_args()
    if args.fixture:
        with open(args.fixture) as fh:
            user = json.load(fh)
    else:
        user = fetch(os.environ["GITHUB_TOKEN"])
    os.makedirs(args.out, exist_ok=True)
    if not args.fixture:
        discount_self(user, self_commits())
    now = dt.datetime.now(dt.timezone.utc)
    phase = phase_of(now) if args.phase == "auto" else args.phase
    local, _ = city_clock(now)
    party = args.party or (local.weekday() in (4, 5) and phase == "night")
    event = args.event or big_day(user)
    global PHASE_CSS
    PHASE_CSS = phase_css(phase, party, event)
    write_hero(user, args.out, phase, event)
    sign, board, _ = bazaar(user)
    panels, said = shop_stats(user)
    svg = open(os.path.join(SCENE, "city-bg.svg"), encoding="utf-8").read()
    svg = svg.replace("<!--BOWLS-->", sign).replace("<!--MENU-->", board)
    for k, v in panels.items():
        svg = svg.replace(f"<!--{k}-->", v)
    svg = svg.replace("/*CSS*/", PHASE_CSS).replace(
        "LABEL", escape(f"Bazaar above a rainy neon street: a ramen bar whose neon window sign counts {compact(user['contributionsCollection']['contributionCalendar']['totalContributions'])} contributions this year, "
                        f"holo signs at the grill, repair shop and florist showing {said[0]}, {said[1]} and {said[2]}, people with neon umbrellas, traffic and the occasional police chase."))
    with open(os.path.join(args.out, "city.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    labels = write_shops(user, args.out)
    write_terminal(user, args.out)
    if args.readme:
        update_readme(args.readme, labels)
    print("wrote", sorted(os.listdir(args.out)), "shops:", [u for _, u, _ in labels])


if __name__ == "__main__":
    main()
