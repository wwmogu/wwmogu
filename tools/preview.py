"""Build an offline preview from the actual GitHub profile README."""

import argparse
from html import escape
import os
from pathlib import Path
import re
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]


def render_readme(source):
    """The profile uses native HTML, with optional standalone Markdown headings and links."""
    heading = re.compile(r"^(#{1,6}) (.+)$", re.MULTILINE)
    link = re.compile(r"^\[([^\]\n]+)\]\(([^)\s]+)\)$", re.MULTILINE)
    # These generated images live on the daily contribution branch after publication.
    # The offline preview uses the exact snapshots and game bundled with this checkout.
    chart_url = re.compile(
        r'(<(?:img|source)\b[^>]*?\s(?:src|srcset)=["\'])'
        r'https://raw\.githubusercontent\.com/wwmogu/wwmogu/contribution_game/'
        r'(activity-(?:wide|compact)\.svg(?:#still)?)(?=["\'])',
        re.IGNORECASE,
    )
    source = re.sub(r"<!--.*?-->", "", source, flags=re.DOTALL)
    source = chart_url.sub(r"\g<1>./assets/\2", source)
    source = source.replace('href="https://wwmogu.github.io/wwmogu/"', 'href="./docs/index.html"')
    source = heading.sub(
        lambda m: f"<h{len(m[1])}>{escape(m[2])}</h{len(m[1])}>", source
    )
    return link.sub(
        lambda m: f'<p><a href="{escape(m[2], quote=True)}">{escape(m[1])}</a></p>',
        source,
    )


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <base href="{{BASE}}">
  <title>wwmogu · 主页设计预览</title>
  <style>
    * { box-sizing: border-box }
    :root {
      color-scheme: light;
      --canvas: #fff; --surround: #f6f8fa; --ink: #1f2328; --muted: #59636e;
      --line: #d1d9e0; --fine: #d1d9e0b3; --active: #e5e9ed; --link: #0969da;
    }
    :root[data-theme="dark"] {
      color-scheme: dark;
      --canvas: #0d1117; --surround: #090d12; --ink: #f0f6fc; --muted: #9198a1;
      --line: #3d444d; --fine: #3d444db3; --active: #30363d; --link: #4493f8;
    }
    body {
      margin: 0; color: var(--ink); background: var(--surround);
      font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    }
    .layout { width: min(912px, calc(100% - 48px)); margin: 0 auto 48px }
    .review-bar {
      min-height: 64px; display: flex; align-items: center;
      justify-content: space-between; gap: 16px;
      color: var(--muted); font-size: 12px;
    }
    .themes { display: inline-flex; margin: 0; padding: 2px; border: 1px solid var(--line); border-radius: 7px }
    .themes label { position: relative; cursor: pointer }
    .themes span { display: block; padding: 3px 9px; border-radius: 4px }
    .sr-only, .themes input {
      position: absolute; width: 1px; height: 1px; margin: -1px;
      overflow: hidden; clip-path: inset(50%); white-space: nowrap;
    }
    .themes input:checked + span { background: var(--active); color: var(--ink); font-weight: 600 }
    .themes input:focus-visible + span, .markdown-body :focus-visible { outline: 2px solid var(--link); outline-offset: 2px }
    .readme-panel { border: 1px solid var(--line); border-radius: 6px; background: var(--canvas) }
    .file-label { margin: 0; padding: 18px 24px 0; color: var(--muted); font: 12px/18px ui-monospace, Consolas, monospace }
    .file-label b { color: var(--ink); font-weight: 600 }
    .markdown-body { padding: 24px; overflow-wrap: break-word }
    .markdown-body > :first-child { margin-top: 0 }
    .markdown-body > :last-child { margin-bottom: 0 }
    .markdown-body p, .markdown-body details, .markdown-body ul { margin: 0 0 16px }
    .markdown-body h1, .markdown-body h2, .markdown-body h3 {
      margin: 24px 0 16px; font-weight: 600; line-height: 1.25;
    }
    .markdown-body h1, .markdown-body h2 { padding-bottom: .3em; border-bottom: 1px solid var(--fine) }
    .markdown-body h1 { font-size: 2em } .markdown-body h2 { font-size: 1.5em }
    .markdown-body img { max-width: 100%; height: auto; box-sizing: content-box; vertical-align: middle }
    .markdown-body a { color: var(--link); text-decoration: underline; text-underline-offset: .12em }
    .markdown-body a:hover { text-decoration-thickness: 2px }
    .markdown-body summary { display: list-item; cursor: pointer }
    .markdown-body details[open] > summary { margin-bottom: 12px }
    .markdown-body hr { height: .25em; border: 0; margin: 24px 0; background: var(--line) }
    @media (max-width: 600px) {
      body { background: var(--canvas) }
      .layout { width: 100%; margin-bottom: 24px }
      .review-bar { min-height: 48px; padding: 0 16px; background: var(--surround); border-bottom: 1px solid var(--line) }
      .readme-panel { border: 0; border-radius: 0 }
      .file-label { padding: 16px 16px 0 }
      .markdown-body { padding: 16px }
    }
    @media print {
      .review-bar, .file-label { display: none }
      .layout { width: 100%; margin: 0 } .readme-panel { border: 0 }
    }
  </style>
  <script>
    const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
    document.documentElement.dataset.theme = systemTheme.matches ? 'dark' : 'light';
  </script>
</head>
<body>
  <main class="layout">
    <div class="review-bar">
      <span>本地预览</span>
      <fieldset class="themes">
        <legend class="sr-only">预览主题</legend>
        <label><input type="radio" name="theme" value="system" checked><span>自动</span></label>
        <label><input type="radio" name="theme" value="light"><span>浅色</span></label>
        <label><input type="radio" name="theme" value="dark"><span>深色</span></label>
      </fieldset>
    </div>
    <section class="readme-panel" aria-label="GitHub 个人主页 README">
      <p class="file-label"><b>wwmogu</b> / README.md</p>
      <article class="markdown-body" lang="en">
<!-- LOCAL README -->
      </article>
    </section>
  </main>
  <script>
    const themes = document.querySelector('.themes');
    function applyTheme() {
      const choice = themes.querySelector(':checked').value;
      const theme = choice === 'system' ? (systemTheme.matches ? 'dark' : 'light') : choice;
      document.documentElement.dataset.theme = theme;
    }

    themes.addEventListener('change', applyTheme);
    systemTheme.addEventListener('change', applyTheme);
    applyTheme();
  </script>
</body>
</html>
"""


def build(output):
    output = output.resolve()
    base = quote(Path(os.path.relpath(ROOT, output.parent)).as_posix(), safe="/.") + "/"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    html = PAGE.replace("{{BASE}}", base).replace("<!-- LOCAL README -->", render_readme(readme))
    output.write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "preview.html")
    build(parser.parse_args().output)
