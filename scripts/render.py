#!/usr/bin/env python3
"""Renders the animated cards for the profile README.

Writes into the output folder (default: dist/):
  starmap-dark.svg / starmap-light.svg   the last 12 months of contributions as a star map,
                                         scanned by a small ship
  stats-dark.svg   / stats-light.svg     contribution numbers, streaks and top languages

Only public data is read. Needs GITHUB_TOKEN (the Actions token is enough).
Local preview without network: python scripts/render.py --fixture fixture.json
"""
import argparse, datetime as dt, json, math, os, urllib.request
from xml.sax.saxutils import escape

LOGIN = os.environ.get("PROFILE_LOGIN", "simon-mzb")

THEMES = {
    "dark": dict(bg1="#0A0E1A", bg2="#18223F", ink="#F4EBD9", sub="#8FB8C9", frame="#2A3558",
                 dot="#3A4670", lv=["#8FB8C9", "#F2B134", "#E0612B", "#FFF4D6"], beam="#F2B134",
                 hull="#E9E1CF", vinyl="#05070D", groove="#1E2640"),
    "light": dict(bg1="#F6EEDD", bg2="#E9DCC2", ink="#1B2340", sub="#3B5566", frame="#CDBB98",
                  dot="#C9B995", lv=["#5E8FA3", "#D9962A", "#E0612B", "#A2401F"], beam="#E0612B",
                  hull="#FBF6EA", vinyl="#1B2340", groove="#33406A"),
}
MONO = "ui-monospace, SFMono-Regular, 'JetBrains Mono', Menlo, Consolas, monospace"
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

# Bebas Neue (SIL Open Font License 1.1) outlines for numbers, so the figures look the same everywhere.
GLYPHS = json.loads(r"""{"upm":1000,"g":{"0":[400,"M33 166V534Q33 618 76 664Q119 710 200 710Q281 710 324 664Q367 618 367 534V166Q367 82 324 36Q281 -10 200 -10Q119 -10 76 36Q33 82 33 166ZM257 159V541Q257 610 200 610Q143 610 143 541V159Q143 90 200 90Q257 90 257 159Z"],"1":[400,"M195 534H80V612Q127 612 156 620Q184 628 201 646Q218 665 231 700H305V0H195Z"],"2":[400,"M39 76Q39 151 63 204Q87 258 149 323Q210 388 234 434Q257 480 257 530Q257 575 242 592Q228 610 200 610Q143 610 143 541V466H39V534Q39 619 81 664Q123 710 203 710Q283 710 325 664Q367 619 367 534Q367 470 336 409Q306 348 231 269Q182 217 165 184Q148 152 148 115V100H357V0H39Z"],"3":[400,"M33 164V221H137V159Q137 90 194 90Q222 90 236 108Q251 125 251 169V226Q251 274 234 294Q217 315 179 315H142V415H182Q215 415 232 432Q248 449 248 489V540Q248 576 233 593Q218 610 193 610Q140 610 140 545V499H36V536Q36 620 78 665Q119 710 197 710Q276 710 317 666Q358 621 358 537V512Q358 455 339 420Q320 386 280 371V369Q323 353 342 317Q361 281 361 225V163Q361 79 320 34Q278 -10 197 -10Q116 -10 74 35Q33 80 33 164Z"],"4":[400,"M225 127H15V227L215 700H335V227H387V127H335V0H225ZM225 227V500H223L115 227Z"],"5":[400,"M38 166V221H142V158Q142 90 199 90Q256 90 256 158V315Q256 384 199 384Q142 384 142 315V309H38L58 700H348V600H156L147 433H149Q180 484 244 484Q304 484 335 443Q366 402 366 324V166Q366 81 324 36Q282 -10 202 -10Q122 -10 80 36Q38 81 38 166Z"],"6":[400,"M36 166V528Q36 710 204 710Q284 710 326 664Q368 619 368 534V521H264V541Q264 610 207 610Q176 610 161 591Q146 572 146 524V390H148Q177 451 248 451Q308 451 339 410Q370 369 370 291V166Q370 82 327 36Q284 -10 203 -10Q122 -10 79 36Q36 82 36 166ZM260 158V282Q260 351 203 351Q146 351 146 282V158Q146 90 203 90Q260 90 260 158Z"],"7":[400,"M256 600H34V700H364V604L192 0H80Z"],"8":[400,"M28 163V225Q28 277 45 312Q62 348 100 368V370Q65 389 48 422Q32 456 32 508V537Q32 621 76 666Q119 710 200 710Q281 710 324 666Q368 621 368 537V508Q368 408 300 370V368Q338 348 355 312Q372 277 372 225V163Q372 79 328 34Q283 -10 200 -10Q117 -10 72 34Q28 79 28 163ZM258 485V540Q258 610 200 610Q142 610 142 540V485Q142 415 200 415Q258 415 258 485ZM262 169V236Q262 315 200 315Q138 315 138 236V169Q138 90 200 90Q262 90 262 169Z"],"9":[400,"M32 166V179H136V159Q136 90 193 90Q224 90 239 109Q254 128 254 176V310H252Q223 249 152 249Q92 249 61 290Q30 331 30 409V534Q30 618 73 664Q116 710 197 710Q278 710 321 664Q364 618 364 534V172Q364 -10 196 -10Q116 -10 74 36Q32 81 32 166ZM254 418V542Q254 610 197 610Q140 610 140 542V418Q140 349 197 349Q254 349 254 418Z"],",":[188,"M77 0H41V106H147V11L92 -120H41Z"],".":[188,"M41 106H147V0H41Z"],"+":[400,"M161 311H27V389H161V524H239V389H373V311H239V174H161Z"],"-":[270,"M25 400H245V300H25Z"],"%":[589,"M35 423V598Q35 652 62 681Q89 710 141 710Q193 710 220 681Q247 652 247 598V423Q247 369 220 340Q193 311 141 311Q89 311 62 340Q35 369 35 423ZM395 700H465L194 0H124ZM177 418V603Q177 647 141 647Q105 647 105 603V418Q105 374 141 374Q177 374 177 418ZM342 102V277Q342 331 369 360Q396 389 448 389Q500 389 527 360Q554 331 554 277V102Q554 48 527 19Q500 -10 448 -10Q396 -10 369 19Q342 48 342 102ZM484 97V282Q484 326 448 326Q412 326 412 282V97Q412 53 448 53Q484 53 484 97Z"]}}
""")

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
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


def number_width(text, size):
    return sum(GLYPHS["g"][c][0] for c in text if c in GLYPHS["g"]) * size / GLYPHS["upm"]


def big_number(text, x, y, size, fill, anchor="start"):
    s = size / GLYPHS["upm"]
    width = number_width(text, size)
    if anchor == "middle":
        x -= width / 2
    elif anchor == "end":
        x -= width
    parts = []
    for c in text:
        if c not in GLYPHS["g"]:
            continue
        adv, d = GLYPHS["g"][c]
        parts.append(f'<path transform="translate({x:.1f} {y:.1f}) scale({s:.4f} {-s:.4f})" d="{d}"/>')
        x += adv * s
    return f'<g fill="{fill}">{"".join(parts)}</g>'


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


def languages(repos, top=5):
    total, colors = {}, {}
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            total[n] = total.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"] or "#8FB8C9"
    s = sum(total.values()) or 1
    ranked = sorted(total.items(), key=lambda kv: -kv[1])
    out = [(n, v / s, colors[n]) for n, v in ranked[:top]]
    rest = sum(v for _, v in ranked[top:]) / s
    if rest > 0.005:
        out.append(("Other", rest, "#7A7F8F"))
    return out


def defs_common(t, w, h):
    return (f'<linearGradient id="bg" x1="0" y1="0" x2="0.3" y2="1"><stop offset="0" stop-color="{t["bg1"]}"/>'
            f'<stop offset="1" stop-color="{t["bg2"]}"/></linearGradient>'
            f'<clipPath id="frame"><rect width="{w}" height="{h}" rx="16"/></clipPath>')


SHIP = """<g>
  <path class="flame" d="M-21,-3.2 L-38,0 L-21,3.2Z" fill="#F2B134"/>
  <path d="M4,6 L-12,21 L-19,21 L-11,6Z" fill="#C8442B"/>
  <path d="M-4,-7 L-15,-17 L-20,-17 L-13,-7Z" fill="#C8442B"/>
  <path d="M42,0 C30,-5 16,-8 -12,-9 L-22,-5 L-22,5 L-12,9 C16,8 30,5 42,0Z" fill="HULL"/>
  <path d="M-12,9 C16,8 30,5 42,0 C30,2 14,4 -12,4Z" fill="#000" opacity=".18"/>
  <path d="M-18,-2 L20,-2" stroke="#C8442B" stroke-width="1.6"/>
  <ellipse cx="17" cy="-3.5" rx="8" ry="3" fill="#8FD3E8"/>
</g>"""


def starmap(user, theme):
    t = THEMES[theme]
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    n = len(weeks)
    step, x0, y0 = 17, 44, 92
    W = x0 * 2 + (n - 1) * step
    H = y0 + 6 * step + 56
    T = 16.0
    start, end = 4.0, 76.0  # percent of the loop in which the ship crosses the grid
    css, cells, labels = [], [], []
    for c in range(n):
        p = start + (end - start) * c / max(n - 1, 1)
        css.append(f"@keyframes c{c}{{0%,{p:.2f}%{{opacity:0;transform:scale(.2)}}"
                   f"{p + 1.2:.2f}%{{opacity:1;transform:scale(1.9)}}{p + 4:.2f}%,93%{{opacity:1;transform:scale(1)}}"
                   f"99%,100%{{opacity:0;transform:scale(.2)}}}}.c{c}{{animation-name:c{c}}}")
    last_month = None
    for c, wk in enumerate(weeks):
        for d in wk["contributionDays"]:
            date = dt.date.fromisoformat(d["date"])
            row = date.isoweekday() % 7  # Sunday on top, like GitHub
            cx, cy = x0 + c * step, y0 + row * step
            lvl = LEVELS.get(d["contributionLevel"], 0)
            cells.append(f'<circle cx="{cx}" cy="{cy}" r="1.6" fill="{t["dot"]}"/>')
            if lvl:
                col = t["lv"][lvl - 1]
                rad = 1.8 + lvl * 0.8
                star = f'<circle cx="{cx}" cy="{cy}" r="{rad:.1f}" fill="{col}"/>'
                if lvl >= 3:
                    k = rad * 2.1
                    star += (f'<path d="M{cx},{cy - k:.1f} Q{cx},{cy} {cx + k:.1f},{cy} Q{cx},{cy} {cx},{cy + k:.1f} '
                             f'Q{cx},{cy} {cx - k:.1f},{cy} Q{cx},{cy} {cx},{cy - k:.1f}Z" fill="{col}" opacity=".85"/>')
                cells.append(f'<g class="st c{c}"><circle cx="{cx}" cy="{cy}" r="{rad * 2.2:.1f}" '
                             f'fill="{col}" opacity=".18"/>{star}</g>')
            if date.day <= 7 and row == 0 and date.month != last_month and c < n - 1:
                last_month = date.month
                labels.append(f'<text x="{cx - 4}" y="{y0 + 6 * step + 30}">{date.strftime("%b").upper()}</text>')
    # The ship enters from the left, is above each column when it lights up, then leaves on the right.
    first, last = x0, x0 + (n - 1) * step
    L0, L1 = -70, W + 70
    f = lambda x: (x - L0) / (L1 - L0)
    key_t = f"0;{start / 100:.4f};{end / 100:.4f};0.86;1"
    key_p = f"0;{f(first):.4f};{f(last):.4f};1;1"
    total = cal["totalContributions"]
    beam_h = 6 * step + 26
    ship = SHIP.replace("HULL", t["hull"])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{total} contributions in the last year, drawn as a star map">
<title>{total} contributions in the last year</title>
<defs>
  {defs_common(t, W, H)}
  <linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['beam']}" stop-opacity=".45"/><stop offset="1" stop-color="{t['beam']}" stop-opacity="0"/></linearGradient>
  <style>
    .st {{ opacity:0; transform-box: fill-box; transform-origin: center; animation-duration:{T}s; animation-iteration-count: infinite; animation-timing-function: ease-out; }}
    {"".join(css)}
    .flame {{ transform-box: fill-box; transform-origin: right; animation: fl .12s linear infinite alternate; }}
    @keyframes fl {{ from {{ transform: scaleX(.7) }} to {{ transform: scaleX(1.15) }} }}
    .bob {{ animation: bob 2.4s ease-in-out infinite; }}
    @keyframes bob {{ 0%,100% {{ transform: translateY(0) }} 50% {{ transform: translateY(-3px) }} }}
    .beam {{ animation: beam .5s ease-in-out infinite alternate; }}
    @keyframes beam {{ from {{ opacity:.55 }} to {{ opacity:1 }} }}
    text {{ font-family: {MONO}; font-size: 11px; letter-spacing: .12em; fill: {t['sub']}; }}
    @media (prefers-reduced-motion: reduce) {{ .st {{ animation: none; opacity: 1; }} .flame,.bob,.beam {{ animation: none; }} }}
  </style>
</defs>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  <text x="{x0 - 4}" y="38" style="fill:{t['ink']};font-size:12px;font-weight:700">▸ STARMAP</text>
  <text x="{x0 + 86}" y="38">THE LAST 12 MONTHS</text>
  {''.join(cells)}
  {''.join(labels)}
  <g>
    <g class="bob">
      <path class="beam" d="M-5,8 L5,8 L{step * 0.9:.0f},{12 + beam_h} L{-step * 0.9:.0f},{12 + beam_h}Z" fill="url(#beam)"/>
      <g transform="scale(.62)">{ship}</g>
    </g>
    <animateMotion dur="{T}s" repeatCount="indefinite" calcMode="linear" keyTimes="{key_t}" keyPoints="{key_p}" path="M{L0},{y0 - 30} L{L1},{y0 - 30}"/>
  </g>
  {big_number(f"{total:,}", W - x0 + 4, 46, 32, t['ink'], anchor="end")}
  <text x="{W - x0 - number_width(f"{total:,}", 32) - 8}" y="38" text-anchor="end">CONTRIBUTIONS</text>
</g>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="15" fill="none" stroke="{t['frame']}" stroke-width="2"/>
</svg>'''


def arc(cx, cy, r, a0, a1):
    large = 1 if a1 - a0 > math.pi else 0
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    return f"M{cx},{cy} L{x0:.2f},{y0:.2f} A{r},{r} 0 {large} 1 {x1:.2f},{y1:.2f}Z"


def stats(user, theme):
    t = THEMES[theme]
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    cur, longest = streaks(days)
    langs = languages(user["repositories"])
    W, H = 1000, 230
    cx, cy, R = 128, 115, 88
    grooves = "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["groove"]}" stroke-width=".8"/>'
                      for r in range(40, R - 3, 4))
    a = -math.pi / 2
    label = []
    for name, share, col in langs:
        a1 = a + share * 2 * math.pi
        if share >= 0.999:
            label.append(f'<circle cx="{cx}" cy="{cy}" r="33" fill="{col}"/>')
        else:
            label.append(f'<path d="{arc(cx, cy, 33, a, a1)}" fill="{col}"/>')
        a = a1
    if not langs:
        label.append(f'<circle cx="{cx}" cy="{cy}" r="33" fill="{t["sub"]}"/>')
    legend = []
    for i, (name, share, col) in enumerate(langs[:6]):
        y = 60 + i * 25
        legend.append(f'<circle cx="266" cy="{y - 4}" r="5" fill="{col}"/>'
                      f'<text x="280" y="{y}" style="fill:{t["ink"]}">{escape(name)}</text>'
                      f'<text x="476" y="{y}" text-anchor="end">{share * 100:.1f}%</text>'
                      f'<rect x="280" y="{y + 6}" width="196" height="3" rx="1.5" fill="{t["groove"]}" opacity=".35"/>'
                      f'<rect class="bar" x="280" y="{y + 6}" width="{max(196 * share, 3):.1f}" height="3" rx="1.5" '
                      f'fill="{col}" style="animation-delay:{i * .15:.2f}s"/>')
    blocks = []
    figures = [(f"{cal['totalContributions']:,}", "CONTRIBUTIONS", "last 12 months"),
               (f"{cur}", "CURRENT STREAK", "days in a row"),
               (f"{longest}", "LONGEST STREAK", "last 12 months")]
    for i, (num, lab, sub) in enumerate(figures):
        x = 616 + i * 140
        blocks.append(big_number(num, x, 122, 66, t['ink'], anchor="middle") +
                      f'<text x="{x}" y="152" text-anchor="middle" style="fill:{t["ink"]};font-weight:700">{lab}</text>'
                      f'<text x="{x}" y="170" text-anchor="middle">{sub}</text>')
        if i:
            blocks.append(f'<line x1="{x - 70}" y1="62" x2="{x - 70}" y2="172" stroke="{t["frame"]}" stroke-width="1.5"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{cal['totalContributions']} contributions in the last year, current streak {cur} days, longest streak {longest} days">
<title>GitHub stats</title>
<defs>
  {defs_common(t, W, H)}
  <linearGradient id="sheen" x1="0" y1="0" x2="1" y2="1"><stop offset=".3" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".16"/><stop offset=".7" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <style>
    text {{ font-family: {MONO}; font-size: 11px; letter-spacing: .1em; fill: {t['sub']}; }}
    .spin {{ transform-origin: {cx}px {cy}px; animation: spin 3.6s linear infinite; }}
    @keyframes spin {{ to {{ transform: rotate(360deg) }} }}
    .bar {{ transform-box: fill-box; transform-origin: left; animation: grow 1.4s cubic-bezier(.2,.8,.2,1) both; }}
    @keyframes grow {{ from {{ transform: scaleX(0) }} }}
    .arm {{ transform-origin: 226px 32px; animation: arm 6s ease-in-out infinite; }}
    @keyframes arm {{ 0%,100% {{ transform: rotate(0deg) }} 50% {{ transform: rotate(2deg) }} }}
    @media (prefers-reduced-motion: reduce) {{ .spin,.bar,.arm {{ animation: none; }} }}
  </style>
</defs>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  <circle cx="{cx}" cy="{cy}" r="{R}" fill="{t['vinyl']}"/>
  {grooves}
  <g class="spin">
    {''.join(label)}
    <path d="M{cx},{cy - 26} a26,26 0 0 1 22,12" fill="none" stroke="#fff" stroke-width="2" opacity=".5"/>
  </g>
  <circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#sheen)"/>
  <circle cx="{cx}" cy="{cy}" r="3.5" fill="{t['bg1']}"/>
  <g class="arm"><circle cx="226" cy="32" r="9" fill="{t['sub']}"/><path d="M226,32 L214,118 L194,140" fill="none" stroke="{t['ink']}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/><rect x="184" y="135" width="17" height="9" rx="2" transform="rotate(35 192 140)" fill="{t['ink']}"/></g>
  <text x="266" y="36" style="fill:{t['ink']};font-weight:700">▸ NOW SPINNING</text>
  <text x="384" y="36">TOP LANGUAGES</text>
  {''.join(legend)}
  {''.join(blocks)}
  <text x="{W - 28}" y="{H - 22}" text-anchor="end" style="font-size:10px">PUBLIC REPOS · {user['repositories']['totalCount']}   ·   UPDATED {dt.date.today().isoformat()}</text>
</g>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="15" fill="none" stroke="{t['frame']}" stroke-width="2"/>
</svg>'''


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
    os.makedirs(args.out, exist_ok=True)
    for theme in THEMES:
        for name, fn in (("starmap", starmap), ("stats", stats)):
            with open(os.path.join(args.out, f"{name}-{theme}.svg"), "w", encoding="utf-8") as fh:
                fh.write(fn(user, theme))
    print("wrote", sorted(os.listdir(args.out)))


if __name__ == "__main__":
    main()
