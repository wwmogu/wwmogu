"""Contribution fireworks — a self-playing SVG game drawn from a GitHub contribution calendar.

A small launcher sweeps along the ground and fires a spark at every day you
contributed; each hit square bursts into a firework, then the sky resets and it
plays again. No dependencies, so it runs as-is in GitHub Actions:

    python tools/game.py --user wwmogu --out assets/contribution-fireworks.svg
"""
import argparse, math, random, re, sys, urllib.request

COL = dict(INK0="#07080c", INK1="#0d0e14", PAPER="#f4eee3", MUTED="#8a8693",
           EMBER="#ff5f2e", FLAME="#ff9440", GOLD="#ffd28f", COOL="#8f9bff")
LEVEL = ["#1a1b25", "#5c2a17", "#9c4119", "#e0632a", "#ffb36b"]   # empty → brightest
SPENT = "#13141c"


def fetch(user):
    req = urllib.request.Request(f"https://github.com/users/{user}/contributions",
                                 headers={"User-Agent": "contribution-fireworks"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf8")
    cells = {}
    for td in re.findall(r"<td[^>]*ContributionCalendar-day[^>]*>", html):
        m = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', td)
        lv = re.search(r'data-level="(\d)"', td)
        if m and lv:
            cells[(int(m.group(2)), int(m.group(1)))] = int(lv.group(1))   # (col, row)
    if not cells:
        raise ValueError("no contribution cells found")
    return cells


def demo():
    rnd = random.Random(1)
    return {(c, r): rnd.choices([0, 1, 2, 3, 4], [70, 18, 6, 4, 2])[0] for c in range(53) for r in range(7)}


def n(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def build(cells):
    cols = max(c for c, _ in cells) + 1
    W, H = 1200, 330
    pitch, size = 20, 15
    gx = (W - (cols * pitch - (pitch - size))) / 2
    gy = 44
    ground, nozzle = 292, 270
    t0 = 1.0
    lit_cols = {c for (c, _), lv in cells.items() if lv}
    # zip across empty stretches, linger where there are fireworks
    at, t_ = [], t0
    for c in range(cols):
        at.append(t_)
        t_ += .5 if (c in lit_cols or c + 1 in lit_cols) else .07
    S = at[-1] - t0
    T = round(t0 + S + 4.2, 2)
    k = lambda t: n(min(max(t / T, 0), 1))          # seconds → keyTime

    cx = lambda c: gx + c * pitch + size / 2
    cy = lambda r: gy + r * pitch + size / 2

    grid, fx = [], []
    for (c, r), lv in sorted(cells.items()):
        x, y = gx + c * pitch, gy + r * pitch
        grid.append(f'<rect x="{n(x)}" y="{n(y)}" width="{size}" height="{size}" rx="3" fill="{LEVEL[lv]}"/>')

    targets = sorted(((c, r, lv) for (c, r), lv in cells.items() if lv), key=lambda v: (v[0], -v[1]))
    per_col = {}
    for c, r, lv in targets:
        i = per_col.get(c, 0); per_col[c] = i + 1
        tf = at[c] + i * .07
        travel = .22 + (nozzle - cy(r)) / 900
        th = tf + travel
        x, y = cx(c), cy(r)
        end = T - 1.4
        # spark: rises from the nozzle to the square
        fx.append(
            f'<g opacity="0"><circle cx="{n(x)}" cy="0" r="7" fill="{COL["GOLD"]}" opacity=".28"/>'
            f'<circle cx="{n(x)}" cy="0" r="2.6" fill="#fff6e6"/>'
            f'<animateTransform attributeName="transform" type="translate" dur="{T}s" repeatCount="indefinite" '
            f'values="0 {nozzle};0 {nozzle};0 {n(y)};0 {n(y)}" keyTimes="0;{k(tf)};{k(th)};1" calcMode="spline" keySplines="0 0 1 1;.3 .6 .5 1;0 0 1 1"/>'
            f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;1;0;0" keyTimes="0;{k(tf - .01)};{k(tf)};{k(th - .02)};{k(th)};1"/></g>')
        # the square goes dark once hit, and comes back at the end of the round
        fx.append(
            f'<rect x="{n(x - size / 2)}" y="{n(y - size / 2)}" width="{size}" height="{size}" rx="3" fill="{SPENT}" opacity="0">'
            f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;1;0;0" keyTimes="0;{k(th + .05)};{k(th + .3)};{k(end)};{k(end + .8)};1"/></rect>')
        # flash + burst
        rays = 7 + lv * 2
        R = 9 + lv * 4.5
        col = [None, COL["FLAME"], COL["FLAME"], COL["GOLD"], "#fff2d9"][lv]
        ray = "".join(
            f'<path d="M{n(math.cos(a) * 3.5)},{n(math.sin(a) * 3.5)} L{n(math.cos(a) * R)},{n(math.sin(a) * R)}"/>'
            for a in (2 * math.pi * j / rays + c * .37 for j in range(rays)))
        fx.append(
            f'<g transform="translate({n(x)} {n(y)})"><g opacity="0" stroke="{col}" stroke-width="1.5" stroke-linecap="round">'
            f'<circle r="{n(4 + lv)}" fill="#fff6e6" stroke="none"/>{ray}'
            f'<animateTransform attributeName="transform" type="scale" dur="{T}s" repeatCount="indefinite" values=".2;.2;1;1.25;1.25" keyTimes="0;{k(th)};{k(th + .28)};{k(th + .7)};1"/>'
            f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;0;0" keyTimes="0;{k(th - .01)};{k(th)};{k(th + .75)};1"/></g></g>')

    x_first, x_last = cx(0), cx(cols - 1)
    pts = [(0, x_first)] + [(at[c], cx(c)) for c in range(cols)] + [(T - 1.6, x_last), (T, x_first)]
    move = (f'<animateTransform attributeName="transform" type="translate" dur="{T}s" repeatCount="indefinite" '
            f'values="{";".join(f"{n(x)} 0" for _, x in pts)}" keyTimes="{";".join("0" if i == 0 else n(tt / T) for i, (tt, _) in enumerate(pts))}"/>')
    launcher = (f'<g>{move}'
                f'<ellipse cx="0" cy="{ground - 2}" rx="34" ry="8" fill="{COL["FLAME"]}" opacity=".22"/>'
                f'<path d="M-13,{ground} L-8,{ground - 14} L8,{ground - 14} L13,{ground}Z" fill="url(#lg)"/>'
                f'<rect x="-3.5" y="{nozzle}" width="7" height="{ground - 14 - nozzle}" rx="2" fill="{COL["GOLD"]}"/>'
                f'<circle class="pilot" cx="0" cy="{nozzle - 2}" r="3" fill="#fff6e6"/></g>')
    stars = "".join(
        f'<circle class="st" style="animation-delay:{random.Random(i).uniform(0, 4):.1f}s" cx="{random.Random(i * 7).uniform(20, W - 20):.0f}" '
        f'cy="{random.Random(i * 13).uniform(gy + 7 * pitch + 14, ground - 40):.0f}" r=".9" fill="{COL["PAPER"]}"/>' for i in range(26))

    css = (".pilot{animation:pl 1.1s ease-in-out infinite}@keyframes pl{50%{opacity:.35}}"
           ".st{opacity:.15;animation:st 4s ease-in-out infinite}@keyframes st{50%{opacity:.6}}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    defs = (f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{COL["INK1"]}"/><stop offset="1" stop-color="{COL["INK0"]}"/></linearGradient>'
            f'<linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{COL["GOLD"]}"/><stop offset="1" stop-color="{COL["EMBER"]}"/></linearGradient>'
            f'<linearGradient id="gl" x1="0" x2="1"><stop offset="0" stop-color="{COL["FLAME"]}" stop-opacity="0"/><stop offset=".5" stop-color="{COL["FLAME"]}" stop-opacity=".55"/><stop offset="1" stop-color="{COL["FLAME"]}" stop-opacity="0"/></linearGradient>'
            f'<radialGradient id="hz" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(600 {H + 40}) scale(760 150)"><stop offset="0" stop-color="{COL["EMBER"]}" stop-opacity=".28"/><stop offset="1" stop-color="{COL["EMBER"]}" stop-opacity="0"/></radialGradient>'
            f'<clipPath id="clip"><rect width="{W}" height="{H}" rx="24"/></clipPath>')
    body = (f'<g clip-path="url(#clip)"><rect width="{W}" height="{H}" fill="url(#bg)"/><rect width="{W}" height="{H}" fill="url(#hz)"/>'
            + stars + "".join(grid) + "".join(fx)
            + f'<rect x="40" y="{ground}" width="{W - 80}" height="1.2" fill="url(#gl)"/>' + launcher + '</g>'
            + f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="23.25" fill="none" stroke="#fff" stroke-opacity=".09" stroke-width="1.5"/>')
    lit = len(targets)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="Contribution fireworks: {lit} contribution days, each one a firework">'
            f'<title>Contribution fireworks</title><style>{css}</style><defs>{defs}</defs>{body}</svg>')


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="wwmogu")
    ap.add_argument("--out", default="assets/contribution-fireworks.svg")
    ap.add_argument("--demo", action="store_true", help="use made-up data instead of fetching")
    a = ap.parse_args()
    try:
        cells = demo() if a.demo else fetch(a.user)
    except Exception as e:                     # keep the workflow green; fall back to demo data
        print(f"fetch failed ({e}); using demo data", file=sys.stderr)
        cells = demo()
    svg = build(cells)
    with open(a.out, "w", encoding="utf8", newline="\n") as fh:
        fh.write(svg)
    print(f"{a.out}: {len(svg) / 1024:.1f} KB, {sum(1 for v in cells.values() if v)} fireworks")
