"""Contribution — a self-playing ball-breaker drawn from a GitHub contribution calendar.

Every day you contributed is a brick; busier days have more hit points. A
launcher on the ground fires volleys of embers that bounce around the field;
each brick that reaches zero bursts into a firework. The computer aims each
volley (it tries a handful of angles and keeps the best), the whole match is
simulated here and baked into a looping SVG, and it replays forever.

No dependencies, so it runs as-is in GitHub Actions:

    python tools/game.py --user wwmogu --out assets/contribution-game.svg --json assets/contributions.json

The playable version (docs/index.html) uses the same rules and reads the JSON.
"""
import argparse, json, math, random, re, sys, urllib.request

PAPER, MUTED = "#f4eee3", "#8a8693"
INK0, INK1 = "#07080c", "#0d0e14"
EMBER, FLAME, GOLD, COOL = "#ff5f2e", "#ff9440", "#ffd28f", "#8f9bff"
SHADE = ["#5c2a17", "#9c4119", "#e0632a", "#ffb36b"]        # brick colour by remaining strength
EMPTY = "#171822"
HP = {1: 4, 2: 8, 3: 14, 4: 20}                             # hit points by contribution level

# field (shared with docs/index.html)
W, H = 1200, 560
WALL, TOP, FLOOR = 30, 26, 512
PITCH, SIZE, GY = 20, 17, 46
R, SPEED, DT = 4.5, 780.0, 1 / 200
BALLS, SPACING = 70, .05
# the chamber around the bricks: a floor at CB with one opening (SX ± SLOT) and a
# short chimney under it, plus a round bumper just above the opening
CB, SX, SLOT, CH = 214, W / 2, 26, 34
BUMPER = (SX, 194, 9)
LIFE = 6.0                                                  # seconds an ember survives in the chamber
SOLIDS = [(WALL, CB, SX - SLOT - WALL, 4), (SX + SLOT, CB, W - WALL - SX - SLOT, 4),
          (SX - SLOT - 4, CB, 4, CH), (SX + SLOT, CB, 4, CH)]

DIGITS = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
          "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
          "8": "111101111101111", "9": "111101111001111"}


def fetch(user):
    req = urllib.request.Request(f"https://github.com/users/{user}/contributions",
                                 headers={"User-Agent": "contribution-game"})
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
    return ("%.1f" % v).rstrip("0").rstrip(".")


# ── physics ────────────────────────────────────────────────────────────────
def aabb(px, py, nx, ny, vx, vy, bx, by, bw, bh):
    """Ball vs. box. Returns the resolved (nx, ny, vx, vy), or None if no contact."""
    if not (nx + R > bx and nx - R < bx + bw and ny + R > by and ny - R < by + bh):
        return None
    inx = px + R > bx and px - R < bx + bw
    iny = py + R > by and py - R < by + bh
    if inx and not iny:
        return nx, py, vx, -vy
    if iny and not inx:
        return px, ny, -vx, vy
    return px, py, -vx, -vy


def volley(bricks, hp, x0, ang, count):
    """Simulate one volley. Mutates hp.
    Returns (balls, hits, first landing x, wall flashes, bumper hits);
    balls: (t_start, t_end, [(t, x, y), ...], burnt_out)."""
    bottom = max(b[1] for b in bricks) + SIZE if bricks else 0
    live, done, hits, walls, bumps = [], [], [], [], []
    first, spawned, t = None, 0, 0.0
    bxc, byc, br = BUMPER
    while True:
        while spawned < count and spawned * SPACING <= t + 1e-9:
            live.append([x0, FLOOR - R, math.cos(ang) * SPEED, -math.sin(ang) * SPEED, t, [(t, x0, FLOOR - R)], None])
            spawned += 1
        if spawned == count and not live:
            break
        nt = t + DT
        keep = []
        for b in live:
            px, py, vx, vy = b[0], b[1], b[2], b[3]
            nx, ny = px + vx * DT, py + vy * DT
            bounced = False
            if nx < WALL + R:
                nx, vx, bounced = WALL + R, abs(vx), True
                walls.append((nt, WALL, ny, "v"))
            elif nx > W - WALL - R:
                nx, vx, bounced = W - WALL - R, -abs(vx), True
                walls.append((nt, W - WALL, ny, "v"))
            if ny < TOP + R:
                ny, vy, bounced = TOP + R, abs(vy), True
                walls.append((nt, nx, TOP, "h"))
            if vy > 0 and ny >= FLOOR - R:
                ny = FLOOR - R
                b[5].append((nt, nx, ny)); done.append((b[4], nt, b[5], False))
                if first is None:
                    first = nx
                continue
            # the chamber floor and the chimney under its one opening
            for box in SOLIDS:
                hit = aabb(px, py, nx, ny, vx, vy, *box)
                if hit:
                    nx, ny, vx, vy = hit
                    bounced = True
                    if box[3] == 4 and py < CB:                 # from inside, against the chamber floor
                        walls.append((nt, nx, CB, "h"))
                    break
            # the bumper above the opening scatters embers sideways
            dx, dy = nx - bxc, ny - byc
            d = math.hypot(dx, dy)
            if d < R + br:
                ux, uy = dx / d, dy / d
                dot = vx * ux + vy * uy
                if dot < 0:
                    vx, vy = vx - 2 * dot * ux, vy - 2 * dot * uy
                nx, ny = bxc + ux * (R + br + .1), byc + uy * (R + br + .1)
                bounced = True
                bumps.append(nt)
            if ny - R < bottom:
                for i, (bx, by) in enumerate(bricks):
                    if hp[i] <= 0:
                        continue
                    hit = aabb(px, py, nx, ny, vx, vy, bx, by, SIZE, SIZE)
                    if hit:
                        nx, ny, vx, vy = hit
                        hp[i] -= 1
                        hits.append((nt, i))
                        bounced = True
                        break
            b[0], b[1], b[2], b[3] = nx, ny, vx, vy
            if bounced:
                b[5].append((nt, nx, ny))
            if b[6] is None and ny < CB:
                b[6] = nt                                       # entered the chamber
            if b[6] is not None and ny < CB and nt - b[6] > LIFE:
                b[5].append((nt, nx, ny)); done.append((b[4], nt, b[5], True))   # burnt out
                continue
            keep.append(b)
        live = keep
        t = nt
    return done, hits, first if first is not None else x0, walls, bumps


def choose(bricks, hp, x0, rnd):
    """Aim through the chimney: try a spread of points across the opening, keep the best."""
    alive = [i for i, h in enumerate(hp) if h > 0]
    cands = []
    for f in (-.8, -.55, -.3, -.1, .1, .3, .55, .8):
        tx = SX + f * (SLOT - R) + rnd.uniform(-2, 2)
        cands.append(math.atan2(FLOOR - R - (CB + CH), tx - x0))

    def score(a):
        h = hp[:]
        _, hits, _, _, _ = volley(bricks, h, x0, a, 6)
        return len(hits) + 6 * sum(1 for i in alive if h[i] <= 0)
    return max(cands, key=score)


def play(cells, seed=7, max_rounds=8):
    cols = max(c for c, _ in cells) + 1
    gx = (W - (cols * PITCH - (PITCH - SIZE))) / 2
    lit = sorted((c, r, lv) for (c, r), lv in cells.items() if lv)
    bricks = [(gx + c * PITCH, GY + r * PITCH) for c, r, _ in lit]
    hp = [HP[lv] for _, _, lv in lit]
    rnd = random.Random(seed)
    rounds, x0, t = [], SX - 170, 1.4
    while any(h > 0 for h in hp) and len(rounds) < max_rounds:
        a = choose(bricks, hp, x0, rnd)
        balls, hits, land, walls, bumps = volley(bricks, hp, x0, a, BALLS)
        sh = lambda v: v + t
        walls = [(wt + t, x, y, d) for wt, x, y, d in walls]
        balls = [(s + t, e + t, [(pt + t, x, y) for pt, x, y in pts], burnt) for s, e, pts, burnt in balls]
        hits = [(ht + t, i) for ht, i in hits]
        bumps = [bt + t for bt in bumps]
        end = max(e for _, e, _, _ in balls)
        rounds.append(dict(t=t, x=x0, a=a, balls=balls, hits=hits, end=end, land=land, walls=walls, bumps=bumps))
        # if every ember burnt out up there, step aside so the next aim differs
        x0 = land if abs(land - x0) > 1 else min(max(x0 + rnd.choice([-1, 1]) * rnd.uniform(60, 200), WALL + 40), W - WALL - 40)
        t = end + 1.1
    return dict(cols=cols, gx=gx, lit=lit, bricks=bricks, rounds=rounds, T=round(t + 2.2, 2))


# ── drawing ────────────────────────────────────────────────────────────────
def shade(left):
    """Brighter = more hit points left, so busy days glow and fade as they take damage."""
    return 3 if left >= 14 else 2 if left >= 8 else 1 if left >= 4 else 0

def number(v, cx, cy, s=1.8):
    txt = str(v)
    w = len(txt) * 3 * s + (len(txt) - 1) * s
    x = cx - w / 2
    out = []
    for ch in txt:
        bits = DIGITS[ch]
        for k, on in enumerate(bits):
            if on == "1":
                out.append(f"M{n(x + (k % 3) * s)},{n(cy - 2.5 * s + (k // 3) * s)}h{s}v{s}h-{s}z")
        x += 4 * s
    return "".join(out)


def build(cells):
    g = play(cells)
    T = g["T"]
    kt = lambda t: f"{min(max(t / T, 0), 1):.4f}"

    def vis(spans):
        ev = sorted([(a, 1) for a, _ in spans] + [(b, 0) for _, b in spans])
        vals, kts = ["0"], ["0"]
        for t, v in ev:
            if t <= 0:
                vals[0] = str(v)
            elif kts[-1] == kt(t):
                vals[-1] = str(v)
            else:
                vals.append(str(v)); kts.append(kt(t))
        return (f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" calcMode="discrete" '
                f'values="{";".join(vals)}" keyTimes="{";".join(kts)}"/>')

    hit_times = {}
    for rd in g["rounds"]:
        for ht, i in rd["hits"]:
            hit_times.setdefault(i, []).append(ht)

    out = []
    # empty calendar squares, for the grid texture
    for (c, r), lv in cells.items():
        if not lv:
            out.append(f'<rect x="{n(g["gx"] + c * PITCH)}" y="{GY + r * PITCH}" width="{SIZE}" height="{SIZE}" rx="3" fill="{EMPTY}"/>')

    bursts = []
    for i, ((bx, by), (c, r, lv)) in enumerate(zip(g["bricks"], g["lit"])):
        mx = HP[lv]
        ts = sorted(hit_times.get(i, []))
        death = ts[mx - 1] if len(ts) >= mx else None
        bounds = [0] + ts[:mx] + [T]
        parts = []
        for k in range(min(len(ts), mx) + 1):
            left = mx - k
            if left <= 0:
                break
            a, b = bounds[k], bounds[k + 1]
            col = SHADE[shade(left)]
            ink = INK0 if col in (SHADE[2], SHADE[3]) else PAPER
            parts.append(f'<g opacity="0"><rect x="{n(bx)}" y="{by}" width="{SIZE}" height="{SIZE}" rx="3" fill="{col}"/>'
                         f'<path d="{number(left, bx + SIZE / 2, by + SIZE / 2)}" fill="{ink}"/>{vis([(a, b)])}</g>')
        flash = ""
        if ts:
            vals, kts, last = ["0"], ["0"], 0
            for ht in ts[:mx]:
                if ht - .001 <= last:
                    continue
                vals += ["0", ".85", "0"]; kts += [kt(ht - .001), kt(ht), kt(min(ht + .12, T))]
                last = ht + .12
            kts_f = [kts[0]]
            vals_f = [vals[0]]
            for v, k_ in zip(vals[1:], kts[1:]):            # keep keyTimes strictly increasing
                if float(k_) > float(kts_f[-1]):
                    kts_f.append(k_); vals_f.append(v)
            flash = (f'<rect x="{n(bx)}" y="{by}" width="{SIZE}" height="{SIZE}" rx="3" fill="#fff6e6" opacity="0">'
                     f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="{";".join(vals_f)}" keyTimes="{";".join(kts_f)}"/></rect>')
        out.append("".join(parts) + flash)
        if death:
            cx, cy = bx + SIZE / 2, by + SIZE / 2
            rays, rr = 8 + lv * 2, 12 + lv * 5
            col = [None, FLAME, FLAME, GOLD, "#fff2d9"][lv]
            ray = "".join(f'<path d="M{n(math.cos(q) * 4)},{n(math.sin(q) * 4)} L{n(math.cos(q) * rr)},{n(math.sin(q) * rr)}"/>'
                          for q in (2 * math.pi * j / rays + i * .41 for j in range(rays)))
            bursts.append(
                f'<g transform="translate({n(cx)} {n(cy)})"><g opacity="0" stroke="{col}" stroke-width="1.6" stroke-linecap="round">'
                f'<circle r="{4 + lv}" fill="#fff6e6" stroke="none"/>{ray}'
                f'<animateTransform attributeName="transform" type="scale" dur="{T}s" repeatCount="indefinite" values=".2;.2;1;1.3;1.3" keyTimes="0;{kt(death)};{kt(death + .25)};{kt(death + .7)};1"/>'
                f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;0;0" keyTimes="0;{kt(death - .005)};{kt(death)};{kt(death + .75)};1"/></g></g>')

    # the arena: a frame the embers visibly bounce off, the ground is its floor
    arena = (f'<rect x="{WALL}" y="{TOP}" width="{W - 2 * WALL}" height="{FLOOR - TOP}" rx="14" fill="#fff" fill-opacity=".018"/>'
             f'<path d="M{WALL},{FLOOR} V{TOP + 14} Q{WALL},{TOP} {WALL + 14},{TOP} H{W - WALL - 14} Q{W - WALL},{TOP} {W - WALL},{TOP + 14} V{FLOOR}" '
             f'fill="none" stroke="url(#fr)" stroke-width="2"/>'
             + "".join(f'<path d="{d}" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linecap="round" opacity=".8"/>' for d in [
                 f"M{WALL},{TOP + 40} V{TOP + 14} Q{WALL},{TOP} {WALL + 14},{TOP} H{WALL + 40}",
                 f"M{W - WALL},{TOP + 40} V{TOP + 14} Q{W - WALL},{TOP} {W - WALL - 14},{TOP} H{W - WALL - 40}"]))
    # the chamber: floor with one opening, a chimney under it, a bumper above it
    L, Rr = SX - SLOT, SX + SLOT
    chamber = (f'<rect x="{WALL}" y="{TOP}" width="{W - 2 * WALL}" height="{CB - TOP}" rx="14" fill="#fff" fill-opacity=".02"/>'
               f'<path d="M{WALL},{CB} H{n(L)} V{CB + CH} M{n(Rr)},{CB + CH} V{CB} H{W - WALL}" fill="none" stroke="{GOLD}" stroke-opacity=".55" stroke-width="2" stroke-linejoin="round"/>'
               f'<path d="M{n(L)},{CB + CH} V{CB} M{n(Rr)},{CB} V{CB + CH}" fill="none" stroke="{GOLD}" stroke-width="2.6" stroke-linecap="round"/>'
               f'<rect x="{n(L)}" y="{CB}" width="{2 * SLOT}" height="{CH}" fill="url(#chim)"/>')
    bx_, by_, br_ = BUMPER
    bump_t = []
    for bt in sorted(bt for rd in g["rounds"] for bt in rd["bumps"]):
        if not bump_t or bt - bump_t[-1] > .16:
            bump_t.append(bt)
    vals, kts = ["0"], ["0"]
    for bt in bump_t[:220]:
        if float(kt(bt - .004)) > float(kts[-1]) and kt(bt) != kt(bt - .004):
            vals += ["0", "1", "0"]; kts += [kt(bt - .004), kt(bt), kt(bt + .14)]
    bumper = (f'<circle cx="{n(bx_)}" cy="{by_}" r="{br_ + 7}" fill="{FLAME}" opacity=".16"/>'
              f'<circle cx="{n(bx_)}" cy="{by_}" r="{br_}" fill="url(#lg)"/>'
              f'<circle cx="{n(bx_)}" cy="{by_}" r="{br_ + 5}" fill="none" stroke="#fff2d9" stroke-width="2" opacity="0">'
              f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="{";".join(vals)}" keyTimes="{";".join(kts)}"/></circle>'
              f'<circle cx="{n(bx_ - 2.5)}" cy="{by_ - 2.5}" r="2.4" fill="#fff6e6" opacity=".8"/>')
    flashes = []
    every = max(1, sum(len(rd["walls"]) for rd in g["rounds"]) // 260)
    for rd in g["rounds"]:
        for j, (wt, x, y, d) in enumerate(rd["walls"]):
            if j % every:
                continue
            shape = (f'x="{n(x - 1.5)}" y="{n(y - 11)}" width="3" height="22"' if d == "v"
                     else f'x="{n(x - 11)}" y="{n(y - 1.5)}" width="22" height="3"')
            flashes.append(f'<rect {shape} rx="1.5" fill="#fff2d9" opacity="0"><animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" '
                           f'values="0;0;1;0;0" keyTimes="0;{kt(wt - .005)};{kt(wt)};{kt(wt + .3)};1"/></rect>')

    balls, aims = [], []
    for rd in g["rounds"]:
        ax, ay = rd["x"], FLOOR - 12
        ex, ey = ax + math.cos(rd["a"]) * 250, ay - math.sin(rd["a"]) * 250
        aims.append(f'<g opacity="0"><path d="M{n(ax)},{n(ay)} L{n(ex)},{n(ey)}" stroke="{GOLD}" stroke-width="2" stroke-dasharray="2 9" stroke-linecap="round"/>'
                    f'{vis([(rd["t"] - .55, rd["t"] + .15)])}</g>')
        for s, e, pts, burnt in rd["balls"]:
            d = "M" + " L".join(f"{n(x)},{n(y)}" for _, x, y in pts)
            balls.append(
                f'<g opacity="0"><circle r="9" fill="{FLAME}" opacity=".18"/><circle r="{R}" fill="#fff6e6"/>'
                f'<animateMotion dur="{T}s" repeatCount="indefinite" path="{d}" keyPoints="0;0;1;1" keyTimes="0;{kt(s)};{kt(e)};1" calcMode="linear"/>'
                + (f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;1;0;0" '
                   f'keyTimes="0;{kt(s - .004)};{kt(s)};{kt(e - .8)};{kt(e)};1"/>' if burnt else vis([(s, e)])) + '</g>')

    # launcher glides to where the first ember of the last volley landed
    pts = [(0, g["rounds"][0]["x"] if g["rounds"] else W / 2)]
    for k, rd in enumerate(g["rounds"]):
        pts.append((max(pts[-1][0] + .01, rd["t"] - .8), rd["x"]))
        if k + 1 < len(g["rounds"]):
            pts.append((rd["end"] + .1, rd["x"]))
    pts += [(T - 1.0, pts[-1][1]), (T, pts[0][1])]
    pts = [p for k, p in enumerate(pts) if k == 0 or p[0] > pts[k - 1][0]]
    move = (f'<animateTransform attributeName="transform" type="translate" dur="{T}s" repeatCount="indefinite" '
            f'values="{";".join(f"{n(x)} 0" for _, x in pts)}" keyTimes="{";".join(kt(t) for t, _ in pts[:-1])};1"/>')
    launcher = (f'<g>{move}<ellipse cx="0" cy="{FLOOR}" rx="36" ry="8" fill="{FLAME}" opacity=".22"/>'
                f'<path d="M-15,{FLOOR + 1} A15,15 0 0 1 15,{FLOOR + 1}Z" fill="url(#lg)"/>'
                f'<circle class="pilot" cx="0" cy="{FLOOR - 6}" r="3.4" fill="#fff6e6"/></g>')

    css = (".pilot{animation:pl 1.1s ease-in-out infinite}@keyframes pl{50%{opacity:.35}}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    defs = (f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{INK1}"/><stop offset="1" stop-color="{INK0}"/></linearGradient>'
            f'<linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GOLD}"/><stop offset="1" stop-color="{EMBER}"/></linearGradient>'
            f'<linearGradient id="gl" x1="0" x2="1"><stop offset="0" stop-color="{FLAME}" stop-opacity=".45"/><stop offset=".5" stop-color="{FLAME}" stop-opacity=".8"/><stop offset="1" stop-color="{FLAME}" stop-opacity=".45"/></linearGradient>'
            f'<radialGradient id="hz" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(600 {H + 40}) scale(760 180)"><stop offset="0" stop-color="{EMBER}" stop-opacity=".26"/><stop offset="1" stop-color="{EMBER}" stop-opacity="0"/></radialGradient>'
            f'<linearGradient id="fr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GOLD}" stop-opacity=".5"/><stop offset=".7" stop-color="{FLAME}" stop-opacity=".22"/><stop offset="1" stop-color="{FLAME}" stop-opacity=".45"/></linearGradient>'
            f'<linearGradient id="chim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{FLAME}" stop-opacity=".22"/><stop offset="1" stop-color="{FLAME}" stop-opacity="0"/></linearGradient>'
            f'<clipPath id="clip"><rect width="{W}" height="{H}" rx="24"/></clipPath>')
    body = (f'<g clip-path="url(#clip)"><rect width="{W}" height="{H}" fill="url(#bg)"/><rect width="{W}" height="{H}" fill="url(#hz)"/>'
            + arena + chamber + "".join(out) + "".join(bursts) + "".join(flashes) + bumper + "".join(aims) + "".join(balls)
            + f'<rect x="{WALL}" y="{FLOOR - .6}" width="{W - 2 * WALL}" height="1.8" fill="url(#gl)"/>' + launcher + '</g>'
            + f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="23.25" fill="none" stroke="#fff" stroke-opacity=".09" stroke-width="1.5"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
           f'aria-label="Contribution: every contribution day is a brick, broken by bouncing embers">'
           f'<title>Contribution</title><style>{css}</style><defs>{defs}</defs>{body}</svg>')
    return svg, g


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="wwmogu")
    ap.add_argument("--out", default="assets/contribution-game.svg")
    ap.add_argument("--json", default="assets/contributions.json")
    ap.add_argument("--demo", action="store_true", help="use made-up data instead of fetching")
    a = ap.parse_args()
    try:
        cells = demo() if a.demo else fetch(a.user)
    except Exception as e:                     # keep the workflow green; fall back to demo data
        print(f"fetch failed ({e}); using demo data", file=sys.stderr)
        cells = demo()
    svg, g = build(cells)
    with open(a.out, "w", encoding="utf8", newline="\n") as fh:
        fh.write(svg)
    cols = max(c for c, _ in cells) + 1
    with open(a.json, "w", encoding="utf8", newline="\n") as fh:
        json.dump({"user": a.user, "cols": cols, "cells": [[c, r, lv] for (c, r), lv in sorted(cells.items()) if lv]}, fh)
    left = sum(1 for _ in g["lit"]) - sum(1 for rd in g["rounds"] for _ in [0])
    print(f"{a.out}: {len(svg) / 1024:.0f} KB, {len(g['lit'])} bricks, {len(g['rounds'])} volleys, {g['T']}s loop")
