#!/usr/bin/env python3
"""Generate frameless monochrome SVG assets (dark + light) with embedded IBM Plex Mono Light."""

from __future__ import annotations

import base64
import html
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = "ilyemir"
API_BASE = "https://api.github.com"
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"
FONT_PATH = REPO_ROOT / "scripts" / "fonts" / "IBMPlexMono-Light.woff2"

MONO = "'IBM Plex Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"

THEMES = {
    "dark": {
        "title": "#fafafa",
        "subtitle": "#a1a1aa",
        "rule": "#27272a",
        "caption": "#a1a1aa",
        "caption_dim": "#52525b",
        "bars": ["#fafafa", "#a1a1aa", "#71717a", "#52525b", "#3f3f46", "#27272a"],
    },
    "light": {
        "title": "#111111",
        "subtitle": "#52525b",
        "rule": "#e4e4e7",
        "caption": "#52525b",
        "caption_dim": "#a1a1aa",
        "bars": ["#111111", "#52525b", "#71717a", "#a1a1aa", "#d4d4d8", "#e4e4e7"],
    },
}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load_font_style() -> str:
    b64 = base64.b64encode(FONT_PATH.read_bytes()).decode("ascii")
    return (
        "  <style>\n"
        "    @font-face {\n"
        "      font-family: 'IBM Plex Mono';\n"
        f"      src: url(data:font/woff2;base64,{b64}) format('woff2');\n"
        "      font-weight: 300;\n"
        "      font-style: normal;\n"
        "    }\n"
        "  </style>\n"
    )


def api_get(path: str, token: str | None) -> object:
    url = path if path.startswith("http") else f"{API_BASE}{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_languages(token: str | None) -> tuple[list[tuple[str, int]], int]:
    repos = api_get(f"/users/{USERNAME}/repos?per_page=100&type=owner", token)
    lang_bytes: dict[str, int] = {}
    for repo in repos:
        if repo.get("private") or repo.get("fork") or repo.get("name") == USERNAME:
            continue
        langs_url = repo.get("languages_url")
        if not langs_url:
            continue
        try:
            data = api_get(langs_url, token)
            if isinstance(data, dict):
                for lang, size in data.items():
                    if isinstance(size, int) and size > 0:
                        lang_bytes[lang] = lang_bytes.get(lang, 0) + size
        except urllib.error.HTTPError:
            continue

    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)
    total_bytes = sum(size for _, size in sorted_langs) or 1
    top_langs = sorted_langs[:5]
    other_bytes = sum(size for _, size in sorted_langs[5:])
    if other_bytes > 0:
        top_langs.append(("Other", other_bytes))
    return top_langs, total_bytes


def build_header(theme_name: str, font_style: str) -> str:
    t = THEMES[theme_name]
    w, h = 760, 96
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none">\n'
        f"{font_style}"
        f'  <text x="{w // 2}" y="41" text-anchor="middle" font-family="{MONO}" '
        f'font-size="30" font-weight="300" letter-spacing="-0.8" fill="{t["title"]}">'
        f'Emir Alkan</text>\n'
        f'  <text x="{w // 2}" y="66" text-anchor="middle" font-family="{MONO}" '
        f'font-size="11.5" font-weight="300" letter-spacing="0.6" fill="{t["subtitle"]}">'
        f'cs @ ankara univ  &#183;  rust, systems &amp; native apps</text>\n'
        f'  <line x1="280" y1="88" x2="480" y2="88" stroke="{t["rule"]}" stroke-width="1"/>\n'
        f'</svg>\n'
    )


def build_langs(
    langs: list[tuple[str, int]],
    total_bytes: int,
    theme_name: str,
    font_style: str,
) -> str:
    t = THEMES[theme_name]
    w, h = 760, 56
    bar_y = 10
    bar_h = 5
    gap = 2
    n = len(langs)

    segments: list[str] = []
    if n == 0:
        segments.append(f'  <rect x="0" y="{bar_y}" width="{w}" height="{bar_h}" fill="{t["rule"]}"/>')
        caption_svg = (
            f'  <text x="{w // 2}" y="36" text-anchor="middle" font-family="{MONO}" '
            f'font-size="11" font-weight="300" fill="{t["caption_dim"]}">no language data</text>'
        )
    else:
        avail_w = w - gap * max(0, n - 1)
        widths = [max(4, round((size / total_bytes) * avail_w)) for _, size in langs]
        widths[0] = max(4, widths[0] + (avail_w - sum(widths)))

        cur_x = 0
        tspans: list[str] = []
        for idx, ((name, size), sw) in enumerate(zip(langs, widths)):
            color = t["bars"][idx % len(t["bars"])]
            pct = (size / total_bytes) * 100.0
            segments.append(
                f'  <rect x="{cur_x}" y="{bar_y}" width="{sw}" height="{bar_h}" fill="{color}"/>'
            )
            cur_x += sw + gap
            if idx > 0:
                tspans.append(f'<tspan fill="{t["caption_dim"]}">  &#183;  </tspan>')
            label_color = t["title"] if idx == 0 else t["caption"]
            tspans.append(
                f'<tspan fill="{label_color}">{esc(name)} {pct:.1f}%</tspan>'
            )

        caption_svg = (
            f'  <text x="{w // 2}" y="36" text-anchor="middle" font-family="{MONO}" '
            f'font-size="11" font-weight="300" letter-spacing="0.2">'
            + "".join(tspans)
            + "</text>"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none">\n'
        f"{font_style}"
        + "\n".join(segments)
        + "\n"
        + caption_svg
        + "\n</svg>\n"
    )


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    font_style = load_font_style()
    langs, total_bytes = fetch_languages(token)

    for theme_name in ("dark", "light"):
        (ASSETS_DIR / f"header-{theme_name}.svg").write_text(
            build_header(theme_name, font_style), encoding="utf-8"
        )
        (ASSETS_DIR / f"langs-{theme_name}.svg").write_text(
            build_langs(langs, total_bytes, theme_name, font_style), encoding="utf-8"
        )

    summary = ", ".join(f"{k} {(v / total_bytes) * 100:.1f}%" for k, v in langs)
    print(f"Generated 4 IBM Plex Mono Light SVGs in {ASSETS_DIR} ({summary})")


if __name__ == "__main__":
    main()
