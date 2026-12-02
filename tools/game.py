"""Compatibility entry point for the original contribution-game.svg and contributions.json."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from refresh_activity import refresh, USER


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default=USER)
    parser.add_argument("--out", type=Path, default=Path("assets/contribution-game.svg"))
    parser.add_argument("--json", type=Path, default=Path("assets/contributions.json"))
    args = parser.parse_args()
    if args.out.resolve() == args.json.resolve():
        parser.error("--out and --json must be distinct paths")
    with TemporaryDirectory() as directory:
        staging = Path(directory)
        yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
        refresh(staging, yesterday, user=args.user)
        for name, destination in (("contribution-game.svg", args.out), ("contributions.json", args.json)):
            destination.parent.mkdir(parents=True, exist_ok=True)
            copyfile(staging / name, destination)


if __name__ == "__main__":
    main()
