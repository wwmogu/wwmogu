# Working on the profile

The profile README shows a contribution replay above a compact 61-key keyboard. The nine AI marks occupy the 1–9 positions. Each letter appears on its key as it lights up to spell “build for fun live for joy”, then fades with the light. Spaces light the unlettered spacebar. Reduced motion displays the keyboard at rest.

Both images open the playable GitHub Pages game. The game uses the resting keyboard so its key presses follow the player. Move the paddle with the pointer, touch controls, arrow keys or A/D. Space launches the ball and pauses or resumes play.

## Local preview

Run these commands at the repository root with Python 3.12 or later. The tools use the standard library.

```sh
python tools/preview.py
python -m unittest discover -s tests
```

Open `preview.html` to follow the README-to-game path, or open `docs/index.html` directly. Both work offline with the checked-in calendar.

## Artwork and data

- `python tools/build_keyboard.py` rebuilds `docs/keyboard.svg`. The README and the game share this file.
- `python tools/refresh_activity.py` reads the public contribution calendar, regenerates the assets and updates the game's bundled snapshot. It stops at the last completed UTC date. A failed fetch leaves the last valid calendar in place.
- `tools/brick_replay.py` plans the replay by resolving actual collisions. `tools/draw_activity.py` renders both responsive SVGs from the same dates. A request for reduced motion selects the full static board.
- `docs/game.js` runs the playable version. `docs/activity-data.js` validates dated snapshots. On the deployed Pages site it tries the daily published data and can fall back to `docs/activity-snapshot.js`. A board already in play keeps its dates until the next game.

## Publishing paths

The Pages site is served from `main` at `/docs`. The daily workflow runs `python tools/refresh_activity.py --out dist` and publishes its five outputs to the `contribution_game` branch. The README uses the two SVGs from that branch. The game reads `activity-days.json`. All three use the same 26-week board, with one breakable brick for each active date.

The original public filenames still work. `contribution-game.svg` contains the wide replay, and `contributions.json` retains the 53-week sparse format used by earlier clients. The original `tools/game.py --user USER --out SVG --json JSON` command generates those two files.
