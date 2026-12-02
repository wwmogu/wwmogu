"""Plan one collision-driven Breakout replay in SVG coordinates and seconds."""

from dataclasses import dataclass
from math import hypot, sqrt


EPS = 1e-7


@dataclass
class Ball:
    points: list  # (seconds, center x, center y), including the final catch


@dataclass
class Replay:
    duration: float
    balls: list
    hits: dict  # brick key -> (seconds, contact x, contact y)
    paddle: list  # (seconds, center x)
    paddle_width: float
    cleared_at: float


def _impact(x, y, dx, dy, rect, radius):
    """Ray against a rectangle expanded by the moving ball's circular footprint."""
    l, t, w, h = rect
    r, b = l + w, t + h
    candidates = []
    if abs(dx) > EPS:
        nx = -1 if dx > 0 else 1
        d = ((l if dx > 0 else r) + nx * radius - x) / dx
        if d >= -EPS and t - EPS <= y + d * dy <= b + EPS:
            candidates.append((max(0, d), nx, 0))
    if abs(dy) > EPS:
        ny = -1 if dy > 0 else 1
        d = ((t if dy > 0 else b) + ny * radius - y) / dy
        if d >= -EPS and l - EPS <= x + d * dx <= r + EPS:
            candidates.append((max(0, d), 0, ny))
    for cx, sx in ((l, -1), (r, 1)):
        for cy, sy in ((t, -1), (b, 1)):
            px, py = x - cx, y - cy
            dot = px * dx + py * dy
            disc = dot * dot - (px * px + py * py - radius * radius)
            if disc <= EPS or dot >= 0:
                continue
            d = -dot - sqrt(disc)
            nx, ny = (px + d * dx) / radius, (py + d * dy) / radius
            if d >= -EPS and nx * sx >= -EPS and ny * sy >= -EPS:
                candidates.append((max(0, d), nx, ny))
    return min(candidates, default=None)


def _launch(x, floor, left, right, ceiling, bricks, radius, turn):
    """Choose a reachable shot. A bank off the ceiling can reach distant low bricks."""
    desired_slope = (1.25, 1.85, .80, 1.45, 2.2, 1.05)[turn % 6]
    desired_sign = (-1, 1, 1, -1, 1)[turn % 5]
    best_score = float("inf")
    for l, t, w, h in bricks.values():
        cx = l + w / 2
        lower_face = t + h + radius
        upper_face = t - radius
        targets_y = [lower_face]
        if upper_face > ceiling + EPS:
            targets_y.append(2 * ceiling - upper_face)
        for ceiling_bank, target_y in enumerate(targets_y):
            vy = target_y - floor
            for side_bank, target_x in enumerate((cx, 2 * left - cx, 2 * right - cx)):
                vx = target_x - x
                slope = abs(vx / vy)
                distance = hypot(vx, vy)
                bank_cost = (.1 if turn % 5 == 3 else .45) * bool(side_bank) + .35 * ceiling_bank
                score = (abs(slope - desired_slope) + bank_cost
                         + .32 * abs(distance / (floor - ceiling) - .95)
                         + .56 * (vx * desired_sign < 0))
                if score < best_score:
                    best_score = score
                    best = vx / distance, vy / distance
    return best


def _paddle_track(catches, left, right, width):
    def center(x):
        return max(left + width / 2, min(right - width / 2, x))

    track = [(catches[0][0], center(catches[0][1]))]
    for (start, old), (end, new) in zip(catches, catches[1:]):
        old, new = center(old), center(new)
        if old != new:
            duration = end - start
            track.extend(((start + .14 * duration, old), (end - .10 * duration, new)))
        track.append((end, new))
    return track


def plan_replay(bricks, *, left, right, top, paddle_y, radius=3, paddle_width=None):
    """Return a deterministic rally for {key: (x, y, width, height)}.

    Bounds describe the inner faces of the walls and the top of the paddle.
    Include a ball-radius clearance above and below the calendar. Only positive
    contribution days should be passed. Each such day takes exactly one hit.
    """
    width = right - left
    if paddle_width is None:
        paddle_width = min(44.0, max(22.0, width * .053))
    if not bricks:
        return Replay(0, [], {}, [], paddle_width, 0)
    wall_l, wall_r = left + radius, right - radius
    ceiling, floor = top + radius, paddle_y - radius
    remaining = dict(sorted(bricks.items(), key=lambda item: (*item[1], str(item[0]))))
    count = len(remaining)
    speed = max(width * .48, (floor - ceiling) * 2.9) * min(1.65, max(1, sqrt(count / 51)))
    # Open at the densest bottom edge, where the first contact is easy to see.
    average_x = sum(l + w / 2 for l, _, w, _ in remaining.values()) / count
    anchor = min(remaining.values(), key=lambda v: (-(v[1] + v[3]), abs(v[0] + v[2]/2 - average_x)))
    aim_x, aim_y = anchor[0] + anchor[2] / 2, anchor[1] + anchor[3] + radius
    lead = min(width * .045, (floor - ceiling) * .22)
    x = max(wall_l + radius, min(wall_r - radius, aim_x + (-lead if aim_x > (left + right)/2 else lead)))
    y = floor
    dx, dy = aim_x - x, aim_y - y
    magnitude = hypot(dx, dy)
    dx, dy = dx / magnitude, dy / magnitude
    time = .15
    points = [(0, x, y), (time, x, y)]
    catches = [(0, x)]
    hits = {}
    turn = 0

    # Each outgoing paddle shot aims at a live brick, directly or via a wall.
    # Intervening bricks are resolved first by the swept-circle collision test.
    for _ in range(100 + count * 70):
        events = []
        if dx > EPS:
            events.append(((wall_r - x) / dx, -1, 0, "wall", None))
        elif dx < -EPS:
            events.append(((wall_l - x) / dx, 1, 0, "wall", None))
        if dy > EPS:
            events.append(((floor - y) / dy, 0, -1, "paddle", None))
        elif dy < -EPS:
            events.append(((ceiling - y) / dy, 0, 1, "wall", None))
        for key, rect in remaining.items():
            impact = _impact(x, y, dx, dy, rect, radius)
            if impact is not None:
                events.append((*impact, "brick", key))
        distance = max(0.0, min(event[0] for event in events))
        contacts = [event for event in events if abs(event[0] - distance) <= EPS]
        x, y = x + distance * dx, y + distance * dy
        time += distance / speed
        if distance > EPS:
            points.append((time, x, y))

        struck = [event for event in contacts if event[3] == "brick"]
        for _, nx, ny, _, key in struck:
            hits[key] = (time, x - nx * radius, y - ny * radius)
            del remaining[key]
        if any(ev[3] == "paddle" for ev in contacts):
            catches.append((time, x))
            if not remaining:
                break
            turn += 1
            dx, dy = _launch(x, floor, wall_l, wall_r, ceiling, remaining, radius, turn)
            continue
        # A double impact in a corner reverses both axes. Nearly tangent impacts
        # get the usual Breakout minimum vertical speed to keep the rally playable.
        nx, ny = sum(e[1] for e in contacts), sum(e[2] for e in contacts)
        magnitude = hypot(nx, ny)
        if magnitude < EPS:
            nx, ny = contacts[0][1:3]
        else:
            nx, ny = nx / magnitude, ny / magnitude
        dot = dx * nx + dy * ny
        dx, dy = dx - 2 * dot * nx, dy - 2 * dot * ny
        if struck and abs(dy) < .28:
            dy = .28 if dy >= 0 else -.28
            dx = (1 if dx >= 0 else -1) * sqrt(1 - dy * dy)
    else:
        raise RuntimeError("The replay exceeded the collision budget before the final catch.")

    return Replay(time + 1.25, [Ball(points)], hits, _paddle_track(catches, left, right, paddle_width),
                  paddle_width, max(hit[0] for hit in hits.values()))
