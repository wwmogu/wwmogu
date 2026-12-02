"""Fetch the public GitHub contribution calendar and render the profile's activity charts."""

import argparse
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request, urlopen


USER = "wwmogu"
DEFAULT_ASSETS = Path(__file__).resolve().parents[1] / "assets"
CHARTS = ["activity-wide.svg", "activity-compact.svg"]
OUTPUTS = [*CHARTS, "activity-days.json", "contribution-game.svg", "contributions.json"]


class CalendarParser(HTMLParser):
    """Join each dated calendar cell to its accessible contribution-count tooltip."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.tooltip_for = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "td" and "ContributionCalendar-day" in attributes.get("class", "").split():
            self.cells[attributes["id"]] = (attributes["data-date"], int(attributes["data-level"]))
        if tag == "tool-tip":
            self.tooltip_for = attributes.get("for")
            if self.tooltip_for:
                self.tooltips[self.tooltip_for] = ""

    def handle_data(self, data):
        if self.tooltip_for:
            self.tooltips[self.tooltip_for] += data

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tooltip_for = None

    def days(self, start, end):
        for cell_id, (stamp, level) in self.cells.items():
            if not start <= stamp <= end:
                continue
            label = self.tooltips.get(cell_id, "").strip()
            count = re.match(r"^(No|[0-9][0-9,]*) contributions? on\b", label)
            if not count or not 0 <= level <= 4:
                raise ValueError(f"Unrecognized public activity cell on {stamp}: {label!r}")
            total = 0 if count[1] == "No" else int(count[1].replace(",", ""))
            if (level == 0) != (total == 0):
                raise ValueError(f"Inconsistent count and level on {stamp}")
            yield {"date": stamp, "count": total, "level": level}


def weeks_start(through, weeks):
    return through - timedelta(days=(through.weekday() + 1) % 7 + 7 * (weeks - 1))


def read_calendar(url, start, end):
    request = Request(url, headers={
        "User-Agent": "wwmogu-public-profile-calendar/1.0",
        "Accept-Language": "en-US",
    })
    with urlopen(request, timeout=30) as response:
        calendar = CalendarParser()
        calendar.feed(response.read().decode("utf-8"))
        calendar.close()
    return list(calendar.days(start.isoformat(), end.isoformat()))


def fetch_snapshot(through, user=USER):
    """Read one rolling public calendar for the normal daily update, including legacy days."""
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user):
        raise ValueError("Invalid GitHub username")
    first = weeks_start(through, 53)
    source = f"https://github.com/users/{user}/contributions"
    expected = [first + timedelta(days=i) for i in range((through - first).days + 1)]
    rows = {}
    sources = []

    def read(url, oldest, newest):
        for row in read_calendar(url, oldest, newest):
            if row["date"] in rows:
                raise ValueError(f"Duplicate public activity date: {row['date']}")
            rows[row["date"]] = row
        sources.append(url)

    today = datetime.now(timezone.utc).date()
    if through > today - timedelta(days=7):
        read(source, first, through)

    # The year selector supplies archived dates for an explicitly backdated run,
    # or the preceding week if a new rolling calendar has just started on Sunday.
    missing = [day for day in expected if day.isoformat() not in rows]
    for year in sorted({day.year for day in missing}):
        archived = [day for day in missing if day.year == year]
        query = urlencode({"from": f"{year}-01-01", "to": f"{year}-12-31"})
        for row in read_calendar(f"{source}?{query}", archived[0], archived[-1]):
            rows.setdefault(row["date"], row)
        sources.append(f"{source}?{query}")
    absent = [day for day in expected if day.isoformat() not in rows]
    if absent:
        raise ValueError(f"Public calendar omitted {len(absent)} day(s), starting {absent[0]}")
    return {
        "user": user,
        "source": source,
        "source_urls": sources,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "from": first.isoformat(),
        "through": through.isoformat(),
        "days": [rows[day.isoformat()] for day in expected],
    }


def board_snapshot(full):
    """Both README and game present the last 26 Sunday-based weeks."""
    first = weeks_start(date.fromisoformat(full["through"]), 26).isoformat()
    return {**full, "from": first, "days": [day for day in full["days"] if day["date"] >= first]}


def legacy_data(full):
    """Match the original Sunday-based [week, weekday, GitHub level] sparse format."""
    first = date.fromisoformat(full["from"])
    cells = []
    for day in full["days"]:
        if day["level"]:
            week, weekday = divmod((date.fromisoformat(day["date"]) - first).days, 7)
            cells.append([week, weekday, day["level"]])
    cols = (date.fromisoformat(full["through"]) - first).days // 7 + 1
    return {"user": full["user"], "cols": cols, "cells": cells}


def write_json(path, value, *, pretty=False):
    options = {"indent": 2} if pretty else {"separators": (",", ":")}
    path.write_text(json.dumps(value, **options) + "\n", encoding="utf-8", newline="\n")


def write_bundle(board, target):
    """Emit an external script because browsers disallow fetching JSON over file://."""
    target.parent.mkdir(parents=True, exist_ok=True)
    text = "window.CONTRIBUTION_SNAPSHOT = " + json.dumps(board, separators=(",", ":")) + ";\n"
    with TemporaryDirectory(dir=target.parent) as scratch:
        staged = Path(scratch) / target.name
        staged.write_text(text, encoding="utf-8", newline="\n")
        staged.replace(target)


def refresh(assets_dir, through, *, user=USER, bundle=None):
    from draw_activity import render_activity

    full = fetch_snapshot(through, user)
    board = board_snapshot(full)
    assets_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".activity-", dir=assets_dir) as scratch:
        staging = Path(scratch)
        render_activity(board, staging)
        write_json(staging / "activity-days.json", board, pretty=True)
        write_json(staging / "contributions.json", legacy_data(full))
        if not all((staging / name).is_file() for name in OUTPUTS):
            raise ValueError("Activity render did not produce all five published files")
        for name in OUTPUTS:
            (staging / name).replace(assets_dir / name)
    if bundle is not None:
        write_bundle(board, bundle)
    return board


def main():
    last_complete = datetime.now(timezone.utc).date() - timedelta(days=1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_ASSETS)
    parser.add_argument("--user", default=USER)
    parser.add_argument("--through", type=date.fromisoformat, default=last_complete,
                        help="Last complete date (YYYY-MM-DD). Defaults to yesterday in UTC.")
    args = parser.parse_args()
    if args.through > last_complete:
        parser.error("--through must be a completed UTC date")
    bundle = DEFAULT_ASSETS.parent / "docs/activity-snapshot.js" if args.out.resolve() == DEFAULT_ASSETS else None
    board = refresh(args.out, args.through, user=args.user, bundle=bundle)
    print(f"Rendered {len(board['days'])} calendar days for {board['user']}, {board['from']} to {board['through']}")


if __name__ == "__main__":
    main()
