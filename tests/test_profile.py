"""Offline regressions for the data and artwork shared by the README and game."""

import json
import re
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from brick_replay import plan_replay
from build_keyboard import draw as draw_keyboard, layout as key_layout, typing_sequence
from draw_activity import COMPACT, WIDE, draw
from refresh_activity import board_snapshot, legacy_data


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads((ROOT / "assets/activity-days.json").read_text(encoding="utf-8"))

    def test_game_and_replay_share_the_same_active_days(self):
        bundle = (ROOT / "docs/activity-snapshot.js").read_text(encoding="utf-8").strip()
        payload = bundle.removeprefix("window.CONTRIBUTION_SNAPSHOT = ").removesuffix(";")
        self.assertEqual(json.loads(payload), self.snapshot)
        dates = {day["date"] for day in self.snapshot["days"] if day["count"]}
        for layout in (WIDE, COMPACT):
            svg = draw(self.snapshot, layout)
            cells = {g.get("data-day") for g in ET.fromstring(svg).iter() if g.get("data-day")}
            self.assertEqual(cells, dates)
            for day in dates:
                self.assertIn(f"@keyframes break-{day}{{", svg)
        assets = ROOT / "assets"
        self.assertEqual((assets / "activity-wide.svg").read_bytes(), (assets / "contribution-game.svg").read_bytes())

    def test_collision_is_on_the_brick_that_disappears(self):
        bricks = {"a": (10, 11, 20, 8), "b": (10, 24, 20, 8), "c": (90, 11, 20, 8)}
        replay = plan_replay(bricks, left=0, right=120, top=0, paddle_y=70, radius=2)
        self.assertEqual(set(replay.hits), set(bricks))
        self.assertGreater(replay.duration, replay.cleared_at)
        for key, (time, x, y) in replay.hits.items():
            left, top, width, height = bricks[key]
            self.assertTrue(left - 1e-5 <= x <= left + width + 1e-5)
            self.assertTrue(top - 1e-5 <= y <= top + height + 1e-5)
            self.assertLess(min(abs(x-left), abs(x-left-width), abs(y-top), abs(y-top-height)), 1e-5)
            centers = [(px, py) for t, px, py in replay.balls[0].points if abs(t-time) < 1e-6]
            self.assertTrue(any(abs((px-x)**2 + (py-y)**2 - 4) < 1e-4 for px, py in centers))

    def test_sparse_compatibility_format_uses_sunday_based_columns(self):
        rows = [
            {"date":"2025-12-28", "count":1, "level":1},
            {"date":"2025-12-31", "count":0, "level":0},
            {"date":"2026-01-03", "count":12, "level":3},
            {"date":"2026-01-04", "count":2, "level":1},
        ]
        snapshot = {"user":"wwmogu", "from":rows[0]["date"], "through":rows[-1]["date"], "days":rows}
        self.assertEqual(legacy_data(snapshot), {"user":"wwmogu", "cols":2, "cells":[[0,0,1],[0,6,3],[1,0,1]]})
        self.assertEqual(board_snapshot(self.snapshot)["days"], self.snapshot["days"])

    def test_compact_layout_and_ai_positions(self):
        keys = {row[0] for row in key_layout()}
        self.assertEqual(len(keys), 61)
        self.assertFalse(any(key.startswith(("Arrow", "Numpad")) for key in keys))
        self.assertTrue({"Enter", "Space", "KeyA", "KeyD"} <= keys)
        svg = (ROOT / "docs/keyboard.svg").read_text(encoding="utf-8")
        self.assertEqual(svg, draw_keyboard())
        nodes = {node.get("id"): node for node in ET.fromstring(svg).iter()}
        self.assertTrue(all("key-" + key in nodes for key in keys))
        marks = ("Claude", "ChatGPT", "Grok", "Gemini", "DeepSeek", "Devin", "Suno", "DoubaoTTS", "Higgsfield")
        for num, mark in enumerate(marks, 1):
            self.assertEqual(nodes[f"key-Digit{num}"].findtext("{*}title"), mark)
        self.assertEqual(nodes["key-Enter"].findtext("{*}title"), "C++")

    def test_lowercase_letters_only_appear_in_the_lit_layer(self):
        svg = ET.fromstring(draw_keyboard())
        letters = set("build for fun live for joy".replace(" ", ""))
        revealed = []
        for key in svg.findall("{*}g"):
            code = key.get("id", "").removeprefix("key-")
            legends = key.findall(".//{*}text")
            char = code.removeprefix("Key").lower()
            if code.startswith("Key") and char in letters:
                light = key.find('.//{*}g[@class="light"]')
                self.assertEqual(light.get("opacity"), "0")
                self.assertEqual(legends, light.findall("{*}text"))
                self.assertEqual([label.text for label in legends], [char])
                revealed.append(char)
            else:
                self.assertEqual(legends, [])
        self.assertCountEqual(revealed, letters)

    def test_phrase_types_real_keys_including_repeats_and_spaces(self):
        events, period = typing_sequence()
        phrase = "".join(" " if code == "Space" else code.removeprefix("Key").lower() for code, _ in events)
        self.assertEqual(phrase, "build for fun live for joy")
        svg = draw_keyboard()
        for (code, start), (_, following) in zip(events, events[1:]):
            self.assertGreaterEqual(following - start, 1.0 if code == "Space" else .65)
        # B appears once, so its two full-opacity keyframes bound one readable hold.
        glow = next(line for line in svg.splitlines() if line.startswith("@keyframes glow-KeyB{"))
        down, release = (float(p) for p in re.findall(r"([\d.]+)%\{opacity:1\}", glow))
        self.assertGreaterEqual((release - down) * period / 100, .5)
        self.assertGreaterEqual(period - events[-1][1], 2)
        for code, _ in events:
            self.assertIn(f"@keyframes glow-{code}{{", svg)
            self.assertIn(f"@keyframes press-{code}{{", svg)


if __name__ == "__main__":
    unittest.main()
