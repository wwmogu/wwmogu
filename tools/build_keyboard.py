"""Build the self-contained 60% keyboard and its keypress animation for GitHub."""

from collections import defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

from tool_marks import MARK_ATTRIBUTION, tool_mark


DOCS = Path(__file__).resolve().parents[1] / "docs"
UNIT = 48
WIDTH, HEIGHT = 760, 282
PHRASE = "build for fun live for joy"
AI = {
    "Digit1": "Claude",
    "Digit2": "ChatGPT",
    "Digit3": "Grok",
    "Digit4": "Gemini",
    "Digit5": "DeepSeek",
    "Digit6": "Devin",
    "Digit7": "Suno",
    "Digit8": "DoubaoTTS",
    "Digit9": "Higgsfield",
}


def layout():
    rows = [
        ["Backquote", *["Digit" + n for n in "1234567890"], "Minus", "Equal", ("Backspace", 2)],
        [("Tab", 1.5), *["Key" + c for c in "QWERTYUIOP"], "BracketLeft", "BracketRight", ("Backslash", 1.5)],
        [("CapsLock", 1.75), *["Key" + c for c in "ASDFGHJKL"], "Semicolon", "Quote", ("Enter", 2.25)],
        [("ShiftLeft", 2.25), *["Key" + c for c in "ZXCVBNM"], "Comma", "Period", "Slash", ("ShiftRight", 2.75)],
        [("ControlLeft", 1.25), ("MetaLeft", 1.25), ("AltLeft", 1.25), ("Space", 6.25),
         ("AltRight", 1.25), ("MetaRight", 1.25), ("ContextMenu", 1.25), ("ControlRight", 1.25)],
    ]
    keys = []
    for row, slots in enumerate(rows):
        x = 20
        for slot in slots:
            code, units = (slot, 1) if isinstance(slot, str) else slot
            keys.append((code, x, 20 + row * UNIT, units * UNIT, UNIT))
            x += units * UNIT
    return keys


PALETTE = """<style>
  :root { --case:#bdbdbb; --deck:#e4e4e2; --rim:#fbfbfa; --edge:#666665; --base:#515150;
          --well:#323232; --lit:#fff; --lit-edge:#aaa; --light-lip:#d5d5d5; }
  .pearl { --top:#fafaf8; --side:#c3c3c1; --line:#929290; --legend:#202020; }
  .ash { --top:#d4d4d1; --side:#a3a3a0; --line:#858583; --legend:#252525; }
  .graphite { --top:#494949; --side:#2d2d2d; --line:#252525; --legend:#fafafa; }
  .return { --top:#232323; --side:#131313; --line:#4a4a4a; --legend:#fff; }
  @media (prefers-color-scheme:dark) {
    :root { --case:#343535; --deck:#535453; --rim:#7a7b79; --edge:#777876; --base:#202020;
            --well:#171717; --lit:#fcfcfa; --lit-edge:#bdbdbb; --light-lip:#bebebc; }
    .pearl { --top:#d4d4d1; --side:#8b8c89; --line:#757673; --legend:#222; }
    .ash { --top:#848583; --side:#585957; --line:#646563; --legend:#141414; }
    .graphite { --top:#383939; --side:#222323; --line:#515251; --legend:#f5f5f5; }
    .return { --top:#202121; --side:#161717; --line:#666765; --legend:#fff; }
  }
</style>"""


def typing_sequence():
    """Start times in seconds. Give each spacebar press a longer beat between words."""
    events = []
    start = .48
    for char in PHRASE:
        code = "Space" if char == " " else "Key" + char.upper()
        events.append((code, start))
        start += 1.10 if char == " " else .72
    return events, round(start + 1.50, 4)


def animation_css(events, period):
    by_key = defaultdict(list)
    for code, start in events:
        by_key[code].append(start)
    rules = ["<style>"]
    selectors = []
    for code, starts in by_key.items():
        for name, target, rest, down in (
            ("press", "switch", "transform:translateY(0)", "transform:translateY(2.3px)"),
            ("glow", "light", "opacity:0", "opacity:1"),
        ):
            frames = ["0%,100%{" + rest + "}"]
            for t in starts:
                for dt, value in [(0, rest), (.06, down), (.58, down), (.66, rest)]:
                    frames.append(f"{100*(t+dt)/period:.5f}%{{{value}}}")
            timeline = f"{name}-{code}"
            rules.append("@keyframes " + timeline + "{" + "".join(frames) + "}")
            selectors.append(f"#key-{code} .{target}{{animation:{timeline} {period:g}s ease-in-out infinite}}")
    rules.extend(("@media (prefers-reduced-motion:no-preference){", *selectors, "}",
                  "#still:target .switch,#still:target .light{animation:none}", "</style>"))
    return "\n".join(rules)


def cap(code, x, y, width, height, animated):
    if code in AI:
        material = "pearl"
    elif code == "Enter":
        material = "return"
    elif code.startswith("Key") or code == "Space":
        material = "graphite"
    else:
        material = "ash"
    w, h = width - 4, height - 5
    title = AI.get(code, "C++" if code == "Enter" else code)
    face = f'x="3" y=".5" width="{w-6:g}" height="{h-7:g}" rx="3.5"'
    parts = [
        f'<g id="key-{code}" class="{material}" transform="translate({x+2:g} {y+1:g})">',
        f'<title>{escape(title)}</title>',
        f'<rect y="2" width="{w:g}" height="{h:g}" rx="4.5" fill="var(--well)"/>',
        '<g class="switch">',
        f'<rect y="1" width="{w:g}" height="{h:g}" rx="4.2" fill="var(--side)" stroke="var(--line)" stroke-width=".9"/>',
        f'<rect {face} fill="var(--top)" stroke="var(--line)" stroke-width=".9"/>',
        f'<path d="m1.5 {h-1:g} 3.2-5.5m{w-9.4:g} 0 3.2 5.5" stroke="var(--line)" stroke-width=".7" fill="none"/>',
    ]
    if code in AI:
        mark = AI[code]
        size = {"Suno": 34, "DoubaoTTS": 28}.get(mark, 25)
        parts.append(f'<g transform="translate({(w-size)/2:g} {(h-7-size)/2:g}) scale({size/24:g})">'
                     + tool_mark(mark, "var(--legend)") + "</g>")
    elif code == "Enter":
        parts.append(f'<path transform="translate({w/2-20:g} {(h-7)/2:g})" d="M12-6C-1-12-3 11 12 6'
                     'M17 0h10m-5-5v10m10-5h10m-5-5v10" fill="none" stroke="var(--legend)" '
                     'stroke-width="2.7" stroke-linecap="square"/>')
    if animated:
        parts.extend(('<g class="light" opacity="0">',
                      f'<rect {face} fill="var(--lit)" stroke="var(--lit-edge)"/>',
                      f'<path d="M5 {h-5:g}h{w-10:g}" stroke="var(--light-lip)" fill="none"/>'))
        if code.startswith("Key"):
            letter = code.removeprefix("Key").lower()
            parts.append(f'<text x="{w/2:g}" y="{(h-7)/2+8:g}" text-anchor="middle" '
                         f'font-family="Arial, Helvetica, sans-serif" font-size="26" font-weight="700" '
                         f'fill="#191919" aria-hidden="true">{letter}</text>')
        parts.append('</g>')
    parts.append("</g></g>")
    return "".join(parts)


def draw():
    keys = layout()
    events, period = typing_sequence()
    animated = {code for code, start in events}
    art = [
        f'<svg xmlns="http://www.w3.org/2000/svg" id="still" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="name description">',
        '<title id="name">Compact mechanical keyboard</title>',
        f'<desc id="description">Each lit key briefly reveals its lowercase letter to spell “{PHRASE}”. C++ on Return. '
        + ", ".join(AI.values()) + ' in positions one through nine.</desc>',
        f'<metadata>{escape(MARK_ATTRIBUTION)}</metadata>',
        PALETTE, animation_css(events, period),
        '<rect x="4" y="9" width="752" height="268" rx="13" fill="var(--base)" stroke="var(--edge)" stroke-width="1.6"/>',
        '<rect x="4" y="3" width="752" height="266" rx="12" fill="var(--case)" stroke="var(--edge)" stroke-width="1.4"/>',
        '<rect x="7" y="6" width="746" height="259" rx="9" fill="var(--deck)" stroke="var(--rim)" stroke-width="1.5"/>',
        '<rect x="19" y="19" width="722" height="242" rx="5" fill="var(--well)"/>',
        '<path d="M17 271h726" stroke="var(--edge)" stroke-width="1.2"/>',
    ]
    art.extend(cap(*key, key[0] in animated) for key in keys)
    art.append("</svg>")
    return "\n".join(art) + "\n"


if __name__ == "__main__":
    (DOCS / "keyboard.svg").write_text(draw(), encoding="utf-8", newline="\n")
