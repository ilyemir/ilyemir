#!/usr/bin/env python3
"""Generate brutalist-minimalist obsidian/crimson SVG dashboard assets for ilyemir."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = "ilyemir"
API_BASE = "https://api.github.com"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

BG = "#050505"
PANEL = "#0a0a0a"
BORDER = "#262626"
DIVIDER = "#1f1f1f"
ROW_RULE = "#161618"
CRIMSON = "#dc2626"
CRIMSON_DIM = "#b91c1c"
TEXT_HI = "#fafafa"
TEXT_MID = "#e4e4e7"
TEXT_BODY = "#a1a1aa"
TEXT_MUTED = "#71717a"
TEXT_FAINT = "#52525b"

MONO = "'JetBrains Mono', 'Fira Code', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"
SANS = "'Space Grotesk', 'IBM Plex Sans', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"

LANG_PALETTE = [
    CRIMSON,
    "#e4e4e7",
    "#a1a1aa",
    "#52525b",
    "#27272a",
    "#1c1c1f",
]

FEATURED_PROJECTS = [
    {
        "repo": "vigil",
        "title": "vigil",
        "tag": "RUST",
        "desc": [
            "Study chronometer with 5 pixel-art worlds,",
            "Flowmodoro engine, DSP mixer & Braille TUI.",
        ],
    },
    {
        "repo": "feather-doc",
        "title": "feather-doc",
        "tag": "RUST / TAURI",
        "desc": [
            "Lightweight, zero-bloat Linux desktop reader",
            "& editor for DOCX, PPTX, and PDF files.",
        ],
    },
    {
        "repo": "antena-tv",
        "title": "antena-tv",
        "tag": "KOTLIN",
        "desc": [
            "Native Android TV IPTV client powered by",
            "Media3 ExoPlayer for Xiaomi Mi Box.",
        ],
    },
    {
        "repo": "oxocarbon-morph",
        "title": "oxocarbon-morph",
        "tag": "RUST",
        "desc": [
            "Fast, minimal Rust-based theme engine built",
            "for Wayland and Hyprland setups.",
        ],
    },
]


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def api_get(path: str, token: str | None) -> object:
    url = path if path.startswith("http") else f"{API_BASE}{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-dashboard",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1_000_000:
        return f"{num_bytes / 1_000_000:.1f} MB"
    if num_bytes >= 1_000:
        return f"{num_bytes / 1_000:.1f} KB"
    return f"{num_bytes} B"


def collect_data(token: str | None) -> dict:
    user = api_get(f"/users/{USERNAME}", token)
    repos = api_get(f"/users/{USERNAME}/repos?per_page=100&type=owner&sort=pushed", token)

    public_repos = [r for r in repos if not r.get("private")]
    owned_non_fork = [r for r in public_repos if not r.get("fork")]
    repo_map = {r["name"]: r for r in owned_non_fork}

    total_stars = sum(int(r.get("stargazer_count", r.get("stargazers_count", 0)) or 0) for r in owned_non_fork)
    last_push_raw = max((r.get("pushed_at") or "" for r in owned_non_fork), default="")
    last_push = last_push_raw[:10] if last_push_raw else "N/A"

    lang_bytes: dict[str, int] = {}
    for repo in owned_non_fork:
        if repo["name"] == USERNAME:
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

    today = dt.datetime.now(dt.timezone.utc).date()
    days = [today - dt.timedelta(days=i) for i in range(29, -1, -1)]
    day_counts = {d.isoformat(): 0 for d in days}
    recent_commits = 0

    try:
        events = api_get(f"/users/{USERNAME}/events/public?per_page=100", token)
        if isinstance(events, list):
            for ev in events:
                created = (ev.get("created_at") or "")[:10]
                ev_type = ev.get("type", "")
                if ev_type == "PushEvent":
                    payload = ev.get("payload") or {}
                    commits = payload.get("size")
                    if not isinstance(commits, int) or commits <= 0:
                        commit_list = payload.get("commits")
                        commits = len(commit_list) if isinstance(commit_list, list) and commit_list else 1
                    recent_commits += commits
                    if created in day_counts:
                        day_counts[created] += commits
                elif created in day_counts and ev_type in {
                    "CreateEvent",
                    "PullRequestEvent",
                    "IssuesEvent",
                    "ReleaseEvent",
                }:
                    day_counts[created] += 1
    except urllib.error.HTTPError:
        pass

    return {
        "user": user,
        "public_repo_count": int(user.get("public_repos", len(owned_non_fork))),
        "total_stars": total_stars,
        "last_push": last_push,
        "recent_commits": recent_commits,
        "daily_activity": [day_counts[d.isoformat()] for d in days],
        "languages": top_langs,
        "total_bytes": total_bytes,
        "repo_map": repo_map,
    }


def render_svg_shell(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" fill="none">\n'
        f'  <rect width="{width}" height="{height}" fill="{BG}"/>\n'
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
        f'stroke="{BORDER}" stroke-width="1" fill="none"/>\n'
        f"{body}\n"
        f"</svg>\n"
    )


def corner_ticks(width: int, height: int, inset: int = 12, arm: int = 4, color: str = TEXT_FAINT) -> str:
    pts = [
        (inset, inset),
        (width - inset, inset),
        (inset, height - inset),
        (width - inset, height - inset),
    ]
    lines = []
    for x, y in pts:
        lines.append(
            f'  <line x1="{x - arm}" y1="{y}" x2="{x + arm}" y2="{y}" stroke="{color}" stroke-width="1"/>'
        )
        lines.append(
            f'  <line x1="{x}" y1="{y - arm}" x2="{x}" y2="{y + arm}" stroke="{color}" stroke-width="1"/>'
        )
    return "\n".join(lines)


def build_header() -> str:
    w, h = 900, 168
    readout = [
        ("LOC", "ANKARA, TR", False),
        ("ENV", "UBUNTU 26.04", False),
        ("ORG", "YAZGIT", False),
        ("STATE", "BUILDING", True),
    ]
    rows_svg = []
    for idx, (k, v, is_state) in enumerate(readout):
        y = 47 + idx * 27
        if idx > 0:
            rows_svg.append(
                f'  <line x1="606" y1="{y - 18}" x2="866" y2="{y - 18}" stroke="{ROW_RULE}" stroke-width="1"/>'
            )
        rows_svg.append(
            f'  <text x="606" y="{y}" font-family="{MONO}" font-size="10" fill="{TEXT_FAINT}" '
            f'letter-spacing="1.6">{esc(k)}</text>'
        )
        if is_state:
            rows_svg.append(f'  <rect x="789" y="{y - 7}" width="6" height="6" fill="{CRIMSON}"/>')
            rows_svg.append(
                f'  <text x="866" y="{y}" text-anchor="end" font-family="{MONO}" font-size="10.5" '
                f'font-weight="600" fill="{TEXT_HI}" letter-spacing="1.2">{esc(v)}</text>'
            )
        else:
            rows_svg.append(
                f'  <text x="866" y="{y}" text-anchor="end" font-family="{MONO}" font-size="10.5" '
                f'fill="{TEXT_MID}" letter-spacing="0.8">{esc(v)}</text>'
            )

    body = "\n".join(
        [
            corner_ticks(w, h, inset=11, arm=3.5, color="#3f3f46"),
            f'  <rect x="0" y="0" width="3" height="{h}" fill="{CRIMSON}"/>',
            f'  <rect x="34" y="30" width="6" height="6" fill="{CRIMSON}"/>',
            f'  <text x="48" y="37" font-family="{MONO}" font-size="10.5" fill="{TEXT_BODY}" '
            f'letter-spacing="2.2">SYS // ILYEMIR</text>',
            f'  <text x="34" y="88" font-family="{SANS}" font-size="44" font-weight="700" '
            f'fill="{TEXT_HI}" letter-spacing="-1">EMIR ALKAN</text>',
            f'  <text x="34" y="114" font-family="{MONO}" font-size="11" fill="{TEXT_BODY}" '
            f'letter-spacing="0.7">CS @ ANKARA UNIV  /  SYSTEMS &#183; RUST &#183; SECURITY &#183; NATIVE</text>',
            f'  <text x="34" y="138" font-family="{MONO}" font-size="10.5" fill="{TEXT_FAINT}" '
            f'letter-spacing="0.4">// zero bloat. control is an illusion.</text>',
            f'  <line x1="578" y1="26" x2="578" y2="{h - 26}" stroke="{DIVIDER}" stroke-width="1"/>',
            *rows_svg,
        ]
    )
    return render_svg_shell(w, h, body)


def build_telemetry(data: dict) -> str:
    w, h = 900, 215
    metrics = [
        ("PUBLIC REPOS", str(data["public_repo_count"]), 28, 60, 22),
        ("RECENT COMMITS", str(data["recent_commits"]), 238, 60, 22),
        ("STARS", str(data["total_stars"]), 28, 108, 22),
        ("LAST PUSH", str(data["last_push"]), 238, 108, 16),
    ]
    metric_svg = [
        f'  <line x1="28" y1="90" x2="420" y2="90" stroke="{ROW_RULE}" stroke-width="1"/>',
        f'  <line x1="224" y1="48" x2="224" y2="132" stroke="{ROW_RULE}" stroke-width="1"/>',
    ]
    for label, value, x, y, size in metrics:
        metric_svg.append(
            f'  <text x="{x}" y="{y}" font-family="{MONO}" font-size="9.5" fill="{TEXT_FAINT}" '
            f'letter-spacing="1.4">{esc(label)}</text>'
        )
        metric_svg.append(
            f'  <text x="{x}" y="{y + 23}" font-family="{MONO}" font-size="{size}" font-weight="700" '
            f'fill="{TEXT_HI}" letter-spacing="-0.4">{esc(value)}</text>'
        )

    activity = data["daily_activity"]
    max_act = max(activity) if activity else 0
    bar_x0 = 28
    bar_w = 10
    bar_gap = 3
    base_y = 194
    max_h = 28
    bars_svg = []
    for i, val in enumerate(activity):
        bx = bar_x0 + i * (bar_w + bar_gap)
        if val <= 0 or max_act == 0:
            bars_svg.append(
                f'  <rect x="{bx}" y="{base_y - 3}" width="{bar_w}" height="3" fill="{DIVIDER}"/>'
            )
        else:
            bh = max(6, round((val / max_act) * max_h))
            fill = CRIMSON if val == max_act else ("#71717a" if val >= max_act * 0.5 else "#3f3f46")
            bars_svg.append(
                f'  <rect x="{bx}" y="{base_y - bh}" width="{bar_w}" height="{bh}" fill="{fill}"/>'
            )

    langs = data["languages"]
    total_bytes = data["total_bytes"] or 1
    seg_x = 476
    seg_y = 54
    seg_w = 396
    seg_h = 14
    seg_gap = 2
    n_langs = len(langs)
    avail_w = seg_w - seg_gap * max(0, n_langs - 1)

    bar_segments = []
    legend_rows = []
    if n_langs == 0:
        bar_segments.append(
            f'  <rect x="{seg_x}" y="{seg_y}" width="{seg_w}" height="{seg_h}" fill="{DIVIDER}"/>'
        )
        legend_rows.append(
            f'  <text x="476" y="96" font-family="{MONO}" font-size="11" fill="{TEXT_FAINT}">NO LANGUAGE DATA</text>'
        )
    else:
        raw_widths = [max(4, round((size / total_bytes) * avail_w)) for _, size in langs]
        diff = avail_w - sum(raw_widths)
        raw_widths[0] = max(4, raw_widths[0] + diff)

        cur_x = seg_x
        for idx, ((name, size), sw) in enumerate(zip(langs, raw_widths)):
            color = LANG_PALETTE[idx % len(LANG_PALETTE)]
            pct = (size / total_bytes) * 100.0
            bar_segments.append(
                f'  <rect x="{cur_x}" y="{seg_y}" width="{sw}" height="{seg_h}" fill="{color}"/>'
            )
            cur_x += sw + seg_gap

            ly = 93 + idx * 19
            legend_rows.append(f'  <rect x="476" y="{ly - 8}" width="8" height="8" fill="{color}"/>')
            legend_rows.append(
                f'  <text x="494" y="{ly}" font-family="{MONO}" font-size="11" fill="{TEXT_MID}">{esc(name)}</text>'
            )
            legend_rows.append(
                f'  <text x="794" y="{ly}" text-anchor="end" font-family="{MONO}" font-size="10" '
                f'fill="{TEXT_FAINT}">{esc(format_bytes(size))}</text>'
            )
            legend_rows.append(
                f'  <text x="872" y="{ly}" text-anchor="end" font-family="{MONO}" font-size="11" '
                f'font-weight="600" fill="{TEXT_HI if idx == 0 else TEXT_BODY}">{pct:.1f}%</text>'
            )

    body = "\n".join(
        [
            f'  <line x1="448" y1="20" x2="448" y2="{h - 20}" stroke="{DIVIDER}" stroke-width="1"/>',
            f'  <rect x="28" y="23" width="5" height="5" fill="{CRIMSON}"/>',
            f'  <text x="40" y="29" font-family="{MONO}" font-size="10.5" fill="{TEXT_BODY}" '
            f'letter-spacing="2">TELEMETRY</text>',
            f'  <text x="420" y="29" text-anchor="end" font-family="{MONO}" font-size="9.5" '
            f'fill="{TEXT_FAINT}" letter-spacing="1.2">30D WINDOW</text>',
            f'  <line x1="28" y1="39" x2="420" y2="39" stroke="{DIVIDER}" stroke-width="1"/>',
            *metric_svg,
            f'  <line x1="28" y1="138" x2="420" y2="138" stroke="{ROW_RULE}" stroke-width="1"/>',
            f'  <text x="28" y="155" font-family="{MONO}" font-size="9.5" fill="{TEXT_FAINT}" '
            f'letter-spacing="1.4">ACTIVITY // 30 DAYS</text>',
            f'  <text x="415" y="155" text-anchor="end" font-family="{MONO}" font-size="9.5" '
            f'fill="{TEXT_MUTED}" letter-spacing="1">PEAK: {max_act}</text>',
            *bars_svg,
            f'  <rect x="476" y="23" width="5" height="5" fill="{CRIMSON}"/>',
            f'  <text x="488" y="29" font-family="{MONO}" font-size="10.5" fill="{TEXT_BODY}" '
            f'letter-spacing="2">LANGUAGES</text>',
            f'  <text x="872" y="29" text-anchor="end" font-family="{MONO}" font-size="9.5" '
            f'fill="{TEXT_FAINT}" letter-spacing="1.2">BYTE SHARE</text>',
            f'  <line x1="476" y1="39" x2="872" y2="39" stroke="{DIVIDER}" stroke-width="1"/>',
            *bar_segments,
            *legend_rows,
        ]
    )
    return render_svg_shell(w, h, body)


def build_project_card(project: dict, repo_info: dict | None) -> str:
    w, h = 444, 126
    pushed = ((repo_info or {}).get("pushed_at") or "")[:10] or "N/A"
    stars = int((repo_info or {}).get("stargazers_count", 0) or 0)
    archived = bool((repo_info or {}).get("archived", False))
    status = "ARCHIVED" if archived else "ACTIVE"
    status_color = TEXT_MUTED if archived else CRIMSON

    meta = f"PUSHED {pushed}  /  STARS {stars}  /  {status}"
    body = "\n".join(
        [
            f'  <rect x="0" y="0" width="3" height="{h}" fill="{CRIMSON if not archived else CRIMSON_DIM}"/>',
            f'  <text x="22" y="31" font-family="{SANS}" font-size="18" font-weight="700" '
            f'fill="{TEXT_HI}" letter-spacing="-0.3">{esc(project["title"])}</text>',
            f'  <text x="422" y="30" text-anchor="end" font-family="{MONO}" font-size="10" '
            f'fill="{TEXT_BODY}" letter-spacing="1.2">[{esc(project["tag"])}]</text>',
            f'  <text x="22" y="57" font-family="{MONO}" font-size="11" fill="{TEXT_BODY}">{esc(project["desc"][0])}</text>',
            f'  <text x="22" y="74" font-family="{MONO}" font-size="11" fill="{TEXT_BODY}">{esc(project["desc"][1])}</text>',
            f'  <line x1="22" y1="93" x2="422" y2="93" stroke="{DIVIDER}" stroke-width="1"/>',
            f'  <rect x="22" y="106" width="4" height="4" fill="{status_color}"/>',
            f'  <text x="32" y="112" font-family="{MONO}" font-size="9.5" fill="{TEXT_MUTED}" '
            f'letter-spacing="0.9">{esc(meta)}</text>',
            f'  <text x="422" y="112" text-anchor="end" font-family="{MONO}" font-size="9.5" '
            f'fill="{TEXT_FAINT}" letter-spacing="1">OPEN -&gt;</text>',
        ]
    )
    return render_svg_shell(w, h, body)


def build_dossier() -> str:
    w, h = 900, 188
    stack = [
        ("SYSTEMS", "Rust, C, Linux, Tauri"),
        ("NATIVE / WEB", "Kotlin, Vanilla JS, HTML/CSS"),
        ("SECURITY", "Web AppSec, Burp Suite, IDOR / XSS"),
        ("WORKFLOW", "Ubuntu, Zsh, Git, Cargo, ADB"),
    ]
    signal = [
        ("AUDIO", "Shoegaze, Alt-Indie, TR Rap"),
        ("SCREEN", "Steins;Gate, Mr. Robot, Cyberpunk"),
        ("RANKED", "Immortal 1 (VAL), Diamond (LoL)"),
        ("RIG", "ThinkBook 14 · RX 7600 Desktop"),
    ]

    lines = [
        f'  <line x1="448" y1="20" x2="448" y2="{h - 20}" stroke="{DIVIDER}" stroke-width="1"/>',
        f'  <rect x="28" y="23" width="5" height="5" fill="{CRIMSON}"/>',
        f'  <text x="40" y="29" font-family="{MONO}" font-size="10.5" fill="{TEXT_BODY}" '
        f'letter-spacing="2">STACK</text>',
        f'  <text x="420" y="29" text-anchor="end" font-family="{MONO}" font-size="9.5" '
        f'fill="{TEXT_FAINT}" letter-spacing="1.2">RUNTIME</text>',
        f'  <line x1="28" y1="39" x2="420" y2="39" stroke="{DIVIDER}" stroke-width="1"/>',
        f'  <rect x="476" y="23" width="5" height="5" fill="{CRIMSON}"/>',
        f'  <text x="488" y="29" font-family="{MONO}" font-size="10.5" fill="{TEXT_BODY}" '
        f'letter-spacing="2">SIGNAL</text>',
        f'  <text x="872" y="29" text-anchor="end" font-family="{MONO}" font-size="9.5" '
        f'fill="{TEXT_FAINT}" letter-spacing="1.2">PROFILE</text>',
        f'  <line x1="476" y1="39" x2="872" y2="39" stroke="{DIVIDER}" stroke-width="1"/>',
    ]

    for idx, (k, v) in enumerate(stack):
        y = 66 + idx * 31
        if idx > 0:
            lines.append(
                f'  <line x1="28" y1="{y - 19}" x2="420" y2="{y - 19}" stroke="{ROW_RULE}" stroke-width="1"/>'
            )
        lines.append(
            f'  <text x="28" y="{y}" font-family="{MONO}" font-size="10" fill="{TEXT_FAINT}" '
            f'letter-spacing="1.1">{esc(k)}</text>'
        )
        lines.append(
            f'  <text x="420" y="{y}" text-anchor="end" font-family="{MONO}" font-size="11" '
            f'fill="{TEXT_MID}">{esc(v)}</text>'
        )

    for idx, (k, v) in enumerate(signal):
        y = 66 + idx * 31
        if idx > 0:
            lines.append(
                f'  <line x1="476" y1="{y - 19}" x2="872" y2="{y - 19}" stroke="{ROW_RULE}" stroke-width="1"/>'
            )
        lines.append(
            f'  <text x="476" y="{y}" font-family="{MONO}" font-size="10" fill="{TEXT_FAINT}" '
            f'letter-spacing="1.1">{esc(k)}</text>'
        )
        lines.append(
            f'  <text x="872" y="{y}" text-anchor="end" font-family="{MONO}" font-size="11" '
            f'fill="{TEXT_MID}">{esc(v)}</text>'
        )

    return render_svg_shell(w, h, "\n".join(lines))


def build_link_button(label: str) -> str:
    w, h = 219, 38
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none">\n'
        f'  <rect width="{w}" height="{h}" fill="{PANEL}"/>\n'
        f'  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" '
        f'stroke="{BORDER}" stroke-width="1" fill="none"/>\n'
        f'  <rect x="0" y="0" width="2" height="{h}" fill="{CRIMSON}"/>\n'
        f'  <text x="{w // 2}" y="23" text-anchor="middle" font-family="{MONO}" font-size="11" '
        f'font-weight="600" letter-spacing="1.6">'
        f'<tspan fill="{CRIMSON}">// </tspan>'
        f'<tspan fill="{TEXT_MID}">{esc(label)}</tspan>'
        f'</text>\n'
        f"</svg>\n"
    )


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    data = collect_data(token)

    (ASSETS_DIR / "header.svg").write_text(build_header(), encoding="utf-8")
    (ASSETS_DIR / "telemetry.svg").write_text(build_telemetry(data), encoding="utf-8")

    for proj in FEATURED_PROJECTS:
        info = data["repo_map"].get(proj["repo"])
        (ASSETS_DIR / f"proj-{proj['repo']}.svg").write_text(
            build_project_card(proj, info), encoding="utf-8"
        )

    (ASSETS_DIR / "dossier.svg").write_text(build_dossier(), encoding="utf-8")

    links = [
        ("linkedin", "LINKEDIN"),
        ("letterboxd", "LETTERBOXD"),
        ("mal", "MYANIMELIST"),
        ("repos", "ALL REPOS"),
    ]
    for slug, label in links:
        (ASSETS_DIR / f"link-{slug}.svg").write_text(build_link_button(label), encoding="utf-8")

    print(
        f"Generated 11 SVGs in {ASSETS_DIR} "
        f"(repos={data['public_repo_count']}, commits={data['recent_commits']}, "
        f"stars={data['total_stars']}, langs={[k for k, _ in data['languages']]})"
    )


if __name__ == "__main__":
    main()
