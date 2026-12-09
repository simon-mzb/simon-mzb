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


HAND = ["..k.....", ".kwk....", ".kwk....", ".kwkkk..", ".kwwwwkk", "kkwwwwwk", "kwwwwwwk", ".kwwwwk.", "..kkkk.."]


def pixels(rows, colors, x0, y0):
    return "".join(f'<rect x="{x0 + x}" y="{y0 + y}" width="1" height="1" fill="{colors[c]}"/>'
                   for y, row in enumerate(rows) for x, c in enumerate(row) if c in colors)


def sign(repo, x0, x1, col, core, cls, k):
    """A hanging lightbox: metal bezel with rivets, a bent neon tube along the inside, the repo name in neon,
    a subtitle, a glass glare that sweeps across now and then, and a small tag below with the main language."""
    title, sub = sign_text(repo)
    cx = (x0 + x1) / 2
    t, tw = text("silk", title, cx, 17, px=2, anchor="middle", fill=core)
    st, sw = text("silk", sub, cx, 25, px=1, anchor="middle", fill="#e9e2ff")
    w = round(max(tw, sw) + 14); w += w % 2
    x, y, h = round(cx - w / 2), 4, 25
    o = []
    for cxh in (x + 8, x + w - 8):   # chains up to the pipe
        o.append("".join(f'<rect x="{cxh}" y="{yy}" width="1" height="1" fill="{"#5a5f78" if yy % 2 else "#3a3f58"}"/>' for yy in range(-3, y)))
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#1a1428"/>'
             f'<rect x="{x}" y="{y}" width="{w}" height="1" fill="#4a3e66"/><rect x="{x}" y="{y + h - 1}" width="{w}" height="1" fill="#0a0612"/>'
             f'<rect x="{x + 2}" y="{y + 2}" width="{w - 4}" height="{h - 4}" fill="#07040e"/>'
             f'<rect x="{x + 2}" y="{y + 2}" width="{w - 4}" height="{h - 4}" fill="{col}" opacity=".06"/>')
    o.append("".join(f'<rect x="{rx}" y="{ry}" width="1" height="1" fill="#8a8fa8"/>' for rx in (x + 1, x + w - 2) for ry in (y + 1, y + h - 2)))
    # neon tube inside the bezel, with a gap where the tube bends back behind the box
    gx = x + w - 14
    tube = (f'<path d="M{gx},{y + 3.5} H{x + 3.5} V{y + h - 3.5} H{x + w - 3.5} V{y + 3.5} H{gx + 4}" fill="none" stroke="{col}" stroke-width="1" shape-rendering="auto"/>')
    o.append(f'<g class="{cls}"><g filter="url(#glow)" opacity=".8">{tube}</g>{tube.replace(f'stroke="{col}"', 'stroke="#ffffff" stroke-opacity=".55"')}</g>')
    o.append(neon(t, col, cls) + neon(st, "#c9b6ff"))
    # glass glare
    o.append(f'<clipPath id="sc{k}"><rect x="{x + 2}" y="{y + 2}" width="{w - 4}" height="{h - 4}"/></clipPath>'
             f'<g clip-path="url(#sc{k})"><path class="glare" style="animation-delay:-{k * 3.1:.1f}s" d="M{x - 10},{y + h} l8,-{h} h3 l-8,{h}z" fill="#ffffff" opacity="0"/></g>')
    # language tag hanging below
    langs = repo.get("languages", {}).get("edges", [])
    if langs:
        n = langs[0]["node"]
        lt, lw = text("silk", ABBR.get(n["name"], n["name"]) if len(n["name"]) > 8 else n["name"], 0, 0)
        tw2 = round(lw) + 9
        tx, ty = round(cx - tw2 / 2), y + h + 2
        lt, _ = text("silk", ABBR.get(n["name"], n["name"]) if len(n["name"]) > 8 else n["name"], tx + 6, ty + 6, fill="#d8d0ec")
        o.append(f'<rect x="{tx + 2}" y="{y + h}" width="1" height="2" fill="#5a5f78"/><rect x="{tx + tw2 - 3}" y="{y + h}" width="1" height="2" fill="#5a5f78"/>'
                 f'<rect x="{tx}" y="{ty}" width="{tw2}" height="8" fill="#120c1e"/><rect x="{tx}" y="{ty}" width="{tw2}" height="1" fill="#3a2e52"/>'
                 f'<rect x="{tx + 2}" y="{ty + 3}" width="2" height="2" fill="{escape(n["color"] or col)}"/>{lt}')
    # a pixel hand taps the corner: the sign is a link
    o.append(f'<g class="tap"><g transform="translate({x + w - 7} {y + h - 6})">{pixels(HAND, {"k": "#05030a", "w": "#f4ecff"}, 0, 0)}</g></g>'
             f'<circle class="ring" cx="{x + w - 5}" cy="{y + h - 6}" r="3" fill="none" stroke="{col}" stroke-width=".8" shape-rendering="auto"/>')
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
    svg = open(os.path.join(SCENE, "shops-bg.svg"), encoding="utf-8").read().replace("<!--SHOPS-->", body).replace("/*CSS*/", "")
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


def holo(markup, col):
    """Hologram look for render-time text: colour fringes, glow, crisp core."""
    import re
    l = re.sub(r'<g fill="[^"]*"', '<g fill="#ff2a6d" opacity=".4" transform="translate(-1 0)"', markup, count=1)
    r = re.sub(r'<g fill="[^"]*"', '<g fill="#05d9e8" opacity=".4" transform="translate(1 0)"', markup, count=1)
    return l + r + neon(markup, col)


def stat_panel(x, y, w, h, big, small, col, core, cls):
    """A small holo panel: the number big, what it means in plain words below it."""
    cx = x + w / 2
    t, tw = text("silk", big, cx, y + 12, px=2, anchor="middle", fill=core)
    if tw + 4 > w:   # a long number widens the panel around its centre
        w = round(tw + 4); x = min(round(cx - w / 2), 318 - w); cx = x + w / 2
        t, tw = text("silk", big, cx, y + 12, px=2, anchor="middle", fill=core)
    b, bw = text("silk", small, cx, y + h - 3, px=1, anchor="middle", fill="#ffffff")
    lines = "".join(f'<rect x="{x}" y="{yy}" width="{w}" height="1" fill="#05030a" opacity=".3"/>' for yy in range(y + 2, y + h - 1, 2))
    return (f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}" opacity=".10"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="1" fill="{col}" opacity=".6"/>{holo(t, col)}{lines}'
            f'<rect x="{cx - bw / 2 - 2:.0f}" y="{y + h - 9}" width="{bw + 4:.0f}" height="8" fill="#05030a" opacity=".7"/>{b}</g>')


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


def shop_stats(user):
    pool = stat_pool(user)
    choice = pick_stats(pool)
    panels, said = {}, []
    for name, x, y, w, h, col, core, cls, _ in PANELS:
        val, big, long_, short, _m = pool[choice[name]]
        label = long_ if text("silk", long_, 0, 0)[1] <= w + 12 else short
        if val == 0:   # nothing worth showing yet: the shop is simply open
            big, label, long_ = "OPEN", "24/7", "open 24/7"
        panels[name] = stat_panel(x, y, w, h, big, label, col, core, cls)
        said.append(f"{big} {long_.lower()}")
    return panels, said


ABBR = {"Python": "PY", "Jupyter Notebook": "NB", "TypeScript": "TS", "JavaScript": "JS", "HTML": "HTML", "CSS": "CSS",
        "Shell": "SH", "R": "R", "C++": "C++", "C#": "C#", "C": "C", "Java": "JAVA", "Go": "GO", "Rust": "RUST",
        "TeX": "TEX", "Kotlin": "KT", "Swift": "SWFT", "Ruby": "RB", "PHP": "PHP", "Dart": "DART", "Other": "ETC"}


def bazaar(user):
    """Ramen window sign: contributions of the last year. Chalkboard: top languages."""
    total = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    t, _ = text("silk", compact(total) if total else "---", 48, 68, px=2, anchor="middle", fill="#ffd6e8")
    fr_l = t.replace('fill="#ffd6e8"', 'fill="#ff2a6d" opacity=".4" transform="translate(-1 0)"', 1)
    fr_r = t.replace('fill="#ffd6e8"', 'fill="#05d9e8" opacity=".4" transform="translate(1 0)"', 1)
    # a little steaming bowl under the number: the counter still reads as "bowls served"
    bowl = ('<g transform="translate(44 71)"><rect x="0" y="2" width="9" height="1" fill="#ff8ab0"/><rect x="1" y="3" width="7" height="1" fill="#ff2a6d"/>'
            '<rect x="2" y="4" width="5" height="1" fill="#c81e56"/><rect x="2" y="1" width="1" height="1" fill="#ffd319"/><rect x="5" y="1" width="2" height="1" fill="#fff6c8"/>'
            '<rect x="7" y="-2" width="1" height="4" fill="#e8e0d0"/><rect x="8" y="-3" width="1" height="4" fill="#e8e0d0"/></g>')
    lines = "".join(f'<rect x="30" y="{y}" width="36" height="1" fill="#2a0a1a" opacity=".35"/>' for y in range(58, 78, 2))
    plain, pw = text("silk", "CONTRIBS", 48, 84, px=1, anchor="middle", fill="#ffffff")
    sign = (f'<g class="hf"><rect x="30" y="56" width="36" height="22" fill="#ff2a6d" opacity=".08"/>{fr_l}{fr_r}'
            f'{neon(t, PINK)}{bowl}{lines}</g>'
            f'<rect x="{48 - pw / 2 - 2:.0f}" y="78" width="{pw + 4:.0f}" height="8" fill="#05030a" opacity=".7"/>{plain}')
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
    panels, said = shop_stats(user)
    svg = open(os.path.join(SCENE, "city-bg.svg"), encoding="utf-8").read()
    svg = svg.replace("<!--BOWLS-->", sign).replace("<!--MENU-->", board)
    for k, v in panels.items():
        svg = svg.replace(f"<!--{k}-->", v)
    svg = svg.replace("/*CSS*/", "").replace(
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
