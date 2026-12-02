"""Draw the README calendar from the dated GitHub snapshot, using only the stdlib."""

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from shutil import copyfile

from brick_replay import plan_replay


@dataclass(frozen=True)
class Layout:
    width: int
    height: int
    left: int
    grid_y: int
    row_pitch: int
    row_height: int
    gap: float
    paddle_y: int


WIDE = Layout(900, 190, 22, 19, 16, 12, 3.5, 165)
COMPACT = Layout(400, 152, 12, 13, 13, 10, 2.5, 135)

# Presentation attributes keep the light artwork intact in static SVG readers.
# A containing GitHub page sets the color scheme for an SVG embedded as an image.
LIGHT = ("#191919", "#e8e8e8", "#b6b6b6", "#838383", "#525252", "#202020")
DARK = ("#f4f4f4", "#303030", "#686868", "#959595", "#bebebe", "#ededed")


def offset(seconds, period):
    return f"{100 * seconds / period:.5f}%"


def position_track(name, points, period):
    frames = []
    for t, x, y in points:
        frames.append(f"{offset(t, period)}{{transform:translate({x:.2f}px,{y:.2f}px)}}")
    return f"@keyframes {name}{{{''.join(frames)}}}"


def replay_art(replay, layout, radius, ink):
    """Use one clock for the ball, paddle, brick removal and impact marks."""
    if not replay.balls:
        return ""
    period = replay.duration
    rules = [
        f":root{{--period:{period:.6f}s}}",
        ".arcade{display:none}",
        "@media (prefers-reduced-motion:no-preference){"
        ".arcade{display:inline}"
        ".motion{--timing:linear;animation:var(--track) var(--period) var(--timing) var(--delay,0s) infinite}"
        ".brick,.in-flight{--timing:steps(1,end)}}",
        "#still:target .motion{animation:none}#still:target .arcade{display:none}",
    ]
    bursts = []
    for day, (t, x, y) in replay.hits.items():
        hit = offset(t, period)
        rules.append(f"@keyframes break-{day}{{0%{{opacity:1}}{hit},100%{{opacity:0}}}}")
        # Nothing is visible before impact. The shards expand and fade in 200 ms.
        rules.append(
            f"@keyframes spark-{day}{{0%,{hit}{{opacity:0;transform:scale(.25)}}"
            f"{offset(t + .015, period)}{{opacity:.95;transform:scale(.50)}}"
            f"{offset(t + .095, period)}{{opacity:.70;transform:scale(1)}}"
            f"{offset(t + .21, period)}{{opacity:0;transform:scale(1.45)}}"
            "100%{opacity:0}}"
        )
        size = radius / 4
        bursts.append(
            f'<g transform="translate({x:.2f} {y:.2f}) scale({size})">'
            f'<g class="motion" style="--track:spark-{day}" opacity="0">'
            '<use href="#splinters"/></g></g>'
        )
    paddle_track = [(t, x, 0) for t, x in replay.paddle]
    if paddle_track[-1][0] < period:
        paddle_track.append((period, paddle_track[0][1], 0))
    rules.append(position_track("paddle-track", paddle_track, period))
    actors = [
        f'<rect class="motion" style="--track:paddle-track" x="{-replay.paddle_width/2:.2f}" '
        f'y="{layout.paddle_y}" width="{replay.paddle_width:.2f}" height="3.4" rx="1.7" fill="{ink}"/>'
    ]
    for i, ball in enumerate(replay.balls):
        points = ball.points
        first_t, first_x, first_y = points[0]
        last_t, last_x, last_y = points[-1]
        track = f"flight-{i}"
        rules.append(position_track(track, [*points, (period, last_x, last_y)], period))
        before_launch = "0%{opacity:0}" if first_t > 0 else ""
        rules.append(f"@keyframes show-{i}{{{before_launch}{offset(first_t, period)}{{opacity:1}}"
                     f"{offset(last_t, period)},100%{{opacity:0}}}}")
        actors.append(f'<g class="motion in-flight" style="--track:show-{i}" opacity="0">')
        for delay, scale, opacity in ((.035, .58, .20), (.017, .78, .38), (0, 1, 1)):
            actors.append(f'<circle class="motion" style="--track:{track};--delay:{delay}s" '
                          f'transform="translate({first_x:.2f} {first_y:.2f})" r="{radius*scale:.2f}" '
                          f'fill="{ink}" opacity="{opacity}"/>')
        actors.append("</g>")
    splinters = (
        '<defs><path id="splinters" d="M-3-2l-7-3 1-2 7 4z M2-4l3-6 2 1-3 6z '
        'M4 1l7 2-1 2-6-2z M-2 3l-3 6-2-1 3-5z" '
        f'fill="{ink}"/><clipPath id="field"><rect x="{layout.left}" y="{layout.grid_y - 7}" '
        f'width="{layout.width-2*layout.left}" height="{layout.paddle_y-layout.grid_y+13}"/></clipPath></defs>'
    )
    return ("<style>" + "".join(rules) + "</style>" + splinters
            + '<g class="arcade" clip-path="url(#field)">' + "".join(bursts + actors) + "</g>")


def draw(snapshot, layout):
    ink, *shades = LIGHT
    theme = "".join(f'[fill="{light}"]{{fill:{dark}}}' for light, dark in zip(LIGHT, DARK))
    entries = [(date.fromisoformat(entry["date"]), entry) for entry in snapshot["days"]]
    first, last = entries[0][0], entries[-1][0]
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    columns = (last - sunday).days // 7 + 1
    total = sum(entry["count"] for _, entry in entries)
    grid = [(*divmod((when - sunday).days, 7), entry) for when, entry in entries]
    right = layout.width - layout.left
    pitch = (right - layout.left + layout.gap) / columns
    cell_width = pitch - layout.gap
    pieces = [
        f'<svg xmlns="http://www.w3.org/2000/svg" id="still" viewBox="0 0 {layout.width} {layout.height}" '
        f'width="{layout.width}" height="{layout.height}" role="img" aria-labelledby="title description">',
        '<title id="title">Contributions</title>',
        f'<desc id="description">GitHub calendar. {total:,} contributions from {first} through {last}. '
        'Weeks run left to right, Sunday through Saturday from top to bottom. '
        'The ball breaks each active day on contact. After the board is cleared, the full calendar returns.</desc>',
        f'<style>@media (prefers-color-scheme:dark){{{theme}}}</style>',
        '<style>:root{--edge:#666;--deck:#d5d5d3;--glass:#f7f7f6;--inner:#a0a09e}'
        '@media(prefers-color-scheme:dark){:root{--edge:#828381;--deck:#3e3f40;--glass:#191a1b;--inner:#626361}}</style>',
        f'<rect x="3" y="3" width="{layout.width-6}" height="{layout.height-6}" rx="8" '
        'fill="var(--edge)" stroke="var(--edge)"/>',
        f'<rect x="3" y="1.5" width="{layout.width-6}" height="{layout.height-8}" rx="8" '
        'fill="var(--deck)" stroke="var(--edge)" stroke-width="1.1"/>',
        f'<rect x="8" y="6.5" width="{layout.width-16}" height="{layout.height-18}" rx="4" '
        'fill="var(--glass)" stroke="var(--inner)" stroke-width="1"/>',
    ]

    bricks = {}
    for (when, _), (col, row, entry) in zip(entries, grid):
        x = layout.left + col * pitch
        y = layout.grid_y + row * layout.row_pitch
        level = entry["level"]
        rect = f'x="{x:.2f}" y="{y}" width="{cell_width:.2f}" height="{layout.row_height}" rx="1.5"'
        day = when.isoformat()
        pieces.append(f'<rect {rect} fill="{shades[0]}"><title>{day}: {entry["count"]}</title></rect>')
        if level:
            bricks[day] = (x, y, cell_width, layout.row_height)
            pieces.append(f'<g class="motion brick" data-day="{day}" style="--track:break-{day}">'
                          f'<rect {rect} fill="{shades[level]}"/>'
                          f'<path d="M{x+2:.2f} {y+layout.row_height-2}h{cell_width-4:.2f}" '
                          'fill="none" stroke="#fff" stroke-opacity=".22" stroke-width=".65"/></g>')

    radius = 3 if layout == COMPACT else 4
    replay = plan_replay(bricks, left=layout.left, right=right, top=layout.grid_y - 7,
                         paddle_y=layout.paddle_y, radius=radius, paddle_width=30 if layout == COMPACT else 50)
    pieces.append(replay_art(replay, layout, radius, ink))
    pieces.append('</svg>')
    return "\n".join(pieces) + "\n"


def render_activity(snapshot, assets_dir):
    for name, layout in (("wide", WIDE), ("compact", COMPACT)):
        target = assets_dir / f"activity-{name}.svg"
        target.write_text(draw(snapshot, layout), encoding="utf-8", newline="\n")
    copyfile(assets_dir / "activity-wide.svg", assets_dir / "contribution-game.svg")


if __name__ == "__main__":
    assets = Path(__file__).resolve().parents[1] / "assets"
    render_activity(json.loads((assets / "activity-days.json").read_text(encoding="utf-8")), assets)
