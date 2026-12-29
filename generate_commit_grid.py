#!/usr/bin/env python3
"""
Generate an animated GitHub Profile "Commit Grid" SVG from real public GitHub data.
Inspired by the "everything drawn in contribution squares, building card by card" aesthetic.

Optional dependency:
  Pillow (PIL) — used to convert the portrait photo in assets/ into a 24x24 green
  contribution-square mosaic. Gracefully falls back if Pillow is not installed.

Usage:
  # Fetch live data from GitHub (default, used in GitHub Actions)
  python generate_commit_grid.py --username Pickle08

  # Generate from previously saved profile.json, repos.json & contributions.html
  python generate_commit_grid.py --username Pickle08 --cached-dir path/to/cache
"""

from __future__ import annotations

import argparse
import base64
import collections
import datetime as dt
import hashlib
import html
import json
import math
import pathlib
import re
import urllib.parse
import urllib.request

try:
    from PIL import Image, ImageEnhance, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# Commit Grid palette (deep green-black GitHub aesthetic)
PALETTE = {
    "bg": "#080c0a",
    "dot": "#132018",
    "card": "#0b130e",
    "card_inner": "#080f0a",
    "border": "#192d1f",
    "border_subtle": "#142419",
    "text": "#f0f6fc",
    "muted": "#8ea394",
    "dim": "#586e5f",
    "empty_cell": "#111d15",
    "empty_stroke": "#16261b",
    "levels": {
        0: "#111d15",
        1: "#0e4429",
        2: "#006d32",
        3: "#26a641",
        4: "#39d353",
    },
    "portrait_levels": {
        0: "#0c1610",
        1: "#0e4429",
        2: "#006d32",
        3: "#26a641",
        4: "#39d353",
    },
    "bar_levels": [
        "#123320",
        "#104225",
        "#0e4e2a",
        "#0b5c2f",
        "#066d34",
        "#12803a",
        "#1d9640",
        "#26a641",
        "#31bd4a",
        "#39d353",
    ],
    "waffle": [
        "#39d353",
        "#26a641",
        "#006d32",
        "#0e4429",
        "#8b9e90",
    ],
    "streak_outline": "#e6edf3",
    "accent": "#39d353",
}

LANG_COLORS = {
    "JavaScript": "#f1e05a",
    "Jupyter Notebook": "#da5b0b",
    "TypeScript": "#3178c6",
    "Python": "#3572a5",
    "PHP": "#777bb4",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SQL": "#e38c00",
    "Blade": "#f7523f",
}

IMAGE_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
PREFERRED_AVATAR_NAMES = ("avatar", "photo", "profile", "pfp", "me")

# 7-row LED dot-matrix font (variable width, clean uppercase + lowercase)
FONT_7H: dict[str, list[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["111", "010", "010", "010", "010", "010", "111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "a": ["0000", "0000", "0110", "0001", "0111", "1001", "0111"],
    "b": ["1000", "1000", "1110", "1001", "1001", "1001", "1110"],
    "c": ["0000", "0000", "0111", "1000", "1000", "1000", "0111"],
    "d": ["0001", "0001", "0111", "1001", "1001", "1001", "0111"],
    "e": ["0000", "0000", "0110", "1001", "1111", "1000", "0111"],
    "f": ["0011", "0100", "1110", "0100", "0100", "0100", "0100"],
    "g": ["0000", "0000", "0111", "1001", "0111", "0001", "0110"],
    "h": ["1000", "1000", "1110", "1001", "1001", "1001", "1001"],
    "i": ["01", "00", "11", "01", "01", "01", "11"],
    "j": ["001", "000", "011", "001", "001", "101", "010"],
    "k": ["1000", "1000", "1001", "1010", "1100", "1010", "1001"],
    "l": ["10", "10", "10", "10", "10", "10", "01"],
    "m": ["00000", "00000", "11010", "10101", "10101", "10001", "10001"],
    "n": ["0000", "0000", "1110", "1001", "1001", "1001", "1001"],
    "o": ["0000", "0000", "0110", "1001", "1001", "1001", "0110"],
    "p": ["0000", "0000", "1110", "1001", "1110", "1000", "1000"],
    "q": ["0000", "0000", "0111", "1001", "0111", "0001", "0001"],
    "r": ["0000", "0000", "1011", "1100", "1000", "1000", "1000"],
    "s": ["0000", "0000", "0111", "1000", "0110", "0001", "1110"],
    "t": ["010", "010", "111", "010", "010", "010", "001"],
    "u": ["0000", "0000", "1001", "1001", "1001", "1001", "0111"],
    "v": ["0000", "0000", "1001", "1001", "1001", "0110", "0110"],
    "w": ["00000", "00000", "10001", "10001", "10101", "11011", "10001"],
    "x": ["0000", "0000", "1001", "0110", "0110", "1001", "1001"],
    "y": ["0000", "0000", "1001", "1001", "0111", "0001", "0110"],
    "z": ["0000", "0000", "1111", "0010", "0100", "1000", "1111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["0010", "0110", "0010", "0010", "0010", "0010", "0111"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    ".": ["00", "00", "00", "00", "00", "11", "11"],
    "-": ["000", "000", "000", "111", "000", "000", "000"],
    "_": ["000", "000", "000", "000", "000", "000", "111"],
    " ": ["00", "00", "00", "00", "00", "00", "00"],
}

PREFERRED_PROJECTS = [
    "renewble_energy_cp",
    "company-profile-website",
    "ovenly",
    "ISHA",
]

LANG_LABELS = {
    "Jupyter Notebook": "Jupyter",
}


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def short_hash(seed: str) -> str:
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:7]


def http_get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "commit-grid-svg-generator"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_search_count(query: str) -> int:
    try:
        encoded = urllib.parse.quote(query, safe="")
        data = json.loads(http_get(f"https://api.github.com/search/issues?q={encoded}&per_page=1"))
        return int(data.get("total_count", 0))
    except Exception:
        return 0


def load_data(username: str, cached_dir: pathlib.Path | None) -> tuple[dict, list[dict], str, dict]:
    if cached_dir is not None:
        repos = json.loads((cached_dir / "repos.json").read_text(encoding="utf-8"))
        contrib_html = (cached_dir / "contributions.html").read_text(encoding="utf-8")
        profile_path = cached_dir / "profile.json"
        if profile_path.exists():
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        else:
            profile = {
                "login": username,
                "name": username,
                "bio": "Developer",
                "location": "",
                "public_repos": len(repos),
                "followers": 0,
            }
        extra = {"prs": 0, "issues": 0}
        extra_path = cached_dir / "stats.json"
        if extra_path.exists():
            extra.update(json.loads(extra_path.read_text(encoding="utf-8")))
        return profile, repos, contrib_html, extra

    profile = json.loads(http_get(f"https://api.github.com/users/{username}"))
    repos = json.loads(http_get(f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated"))
    contrib_html = http_get(f"https://github.com/users/{username}/contributions")
    extra = {
        "prs": fetch_search_count(f"author:{username} type:pr"),
        "issues": fetch_search_count(f"author:{username} type:issue"),
    }
    return profile, repos, contrib_html, extra


def find_avatar_path(avatar_arg: pathlib.Path | None) -> pathlib.Path | None:
    if avatar_arg is not None:
        if not avatar_arg.exists():
            raise FileNotFoundError(f"Avatar file not found: {avatar_arg}")
        return avatar_arg

    assets_dir = pathlib.Path(__file__).resolve().parent / "assets"
    if not assets_dir.is_dir():
        return None

    candidates = sorted(
        p for p in assets_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_MIME_TYPES
    )
    if not candidates:
        return None

    for preferred in PREFERRED_AVATAR_NAMES:
        for p in candidates:
            if p.stem.lower() == preferred:
                return p
    return candidates[0]


def parse_contributions(
    contrib_html: str,
) -> tuple[int, list[tuple[dt.date, int]], int, int, tuple[dt.date, dt.date] | None, int, tuple[dt.date, dt.date] | None]:
    total_match = re.search(r"([0-9,]+)\s+contributions?\s+in\s+(?:the\s+last\s+year|\d{4})", contrib_html)
    total = int(total_match.group(1).replace(",", "")) if total_match else 0

    pairs = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', contrib_html)
    if not pairs:
        raw = re.findall(r'data-level="(\d)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"', contrib_html)
        pairs = [(d, l) for l, d in raw]

    day_map: dict[dt.date, int] = {}
    for date_str, lvl_str in pairs:
        d = dt.date.fromisoformat(date_str)
        day_map[d] = max(0, min(4, int(lvl_str)))

    days = sorted(day_map.items(), key=lambda x: x[0])
    active_days = sum(1 for _, lvl in days if lvl > 0)

    longest = 0
    longest_range: tuple[dt.date, dt.date] | None = None
    streak = 0
    cur_start: dt.date | None = None
    for d, lvl in days:
        if lvl > 0:
            if streak == 0:
                cur_start = d
            streak += 1
            if streak > longest and cur_start is not None:
                longest = streak
                longest_range = (cur_start, d)
        else:
            streak = 0

    # Current streak (walk backward from latest day; allow today=0 if yesterday>0)
    current = 0
    current_range: tuple[dt.date, dt.date] | None = None
    if days:
        idx = len(days) - 1
        if days[idx][1] == 0 and idx > 0 and days[idx - 1][1] > 0:
            idx -= 1
        end_d = days[idx][0]
        start_d = end_d
        while idx >= 0 and days[idx][1] > 0:
            start_d = days[idx][0]
            current += 1
            idx -= 1
        if current > 0:
            current_range = (start_d, end_d)

    return total, days, active_days, longest, longest_range, current, current_range


def pick_projects(repos: list[dict]) -> list[dict]:
    own = [r for r in repos if not r.get("fork")]
    by_name = {r["name"]: r for r in own}
    selected: list[dict] = []

    for name in PREFERRED_PROJECTS:
        if name in by_name:
            selected.append(by_name[name])

    if len(selected) < 4:
        used = {r["name"] for r in selected}
        rest = sorted(
            [r for r in own if r["name"] not in used],
            key=lambda x: (x.get("stargazers_count", 0), bool(x.get("description")), x.get("pushed_at", "")),
            reverse=True,
        )
        selected.extend(rest[: 4 - len(selected)])

    return selected[:4]


def icon_3x3(x: float, y: float, size: float = 4, gap: float = 1.6, bright_pattern: tuple[int, ...] = (4, 3, 2, 3, 4, 3, 2, 3, 4), phase: float = 0.0) -> str:
    out = []
    for i in range(9):
        r, c = divmod(i, 3)
        lvl = bright_pattern[i]
        fill = PALETTE["levels"][lvl]
        delay = phase + (r + c) * 0.14
        out.append(
            f'<rect class="ico-sq" x="{x + c * (size + gap):.1f}" y="{y + r * (size + gap):.1f}" '
            f'width="{size}" height="{size}" rx="1" fill="{fill}" style="animation-delay:{delay:.2f}s"/>'
        )
    return "".join(out)


def build_less_more(x: float, y: float, align_right: bool = True) -> str:
    # Total width: text "Less" (26) + 5*9 (45) + 4 gap + "More" (28) ~ 108px
    start_x = x - 108 if align_right else x
    out = [
        f'<text x="{start_x:.1f}" y="{y + 7.5:.1f}" fill="{PALETTE["dim"]}" font-size="9">Less</text>'
    ]
    sx = start_x + 28
    for lvl in range(5):
        stroke = f' stroke="{PALETTE["empty_stroke"]}" stroke-width="0.6"' if lvl == 0 else ""
        out.append(
            f'<rect x="{sx + lvl * 10:.1f}" y="{y:.1f}" width="8" height="8" rx="1.6" '
            f'fill="{PALETTE["levels"][lvl]}"{stroke}/>'
        )
    out.append(
        f'<text x="{sx + 53:.1f}" y="{y + 7.5:.1f}" fill="{PALETTE["dim"]}" font-size="9">More</text>'
    )
    return "".join(out)


def build_portrait_mosaic(avatar_path: pathlib.Path | None, x0: float, y0: float, cols: int = 24, rows: int = 24, cell: float = 7.0, gap: float = 1.5) -> tuple[list[str], list[str]]:
    defs_elems: list[str] = []
    elems: list[str] = []
    step = cell + gap
    total_w = cols * step - gap
    total_h = rows * step - gap

    # Subtle recessed frame behind the mosaic
    elems.append(
        f'<rect x="{x0 - 6:.1f}" y="{y0 - 6:.1f}" width="{total_w + 12:.1f}" height="{total_h + 12:.1f}" '
        f'rx="8" fill="{PALETTE["card_inner"]}" stroke="{PALETTE["border_subtle"]}" stroke-width="1"/>'
    )

    if avatar_path is None:
        # Clean stylized pixel avatar silhouette fallback
        for r in range(rows):
            for c in range(cols):
                nx = (c - cols / 2 + 0.5) / (cols / 2)
                ny = (r - rows / 2 + 0.5) / (rows / 2)
                head = (nx * nx / 0.16 + (ny + 0.25) ** 2 / 0.18) < 1.0
                body = (nx * nx / 0.55 + (ny - 0.85) ** 2 / 0.45) < 1.0
                lvl = 3 if head else (2 if body else 0)
                if lvl == 0 and (r in (0, rows - 1) or c in (0, cols - 1)):
                    lvl = 1
                delay = 0.10 + (r + c) * 0.013
                elems.append(
                    f'<rect class="px" x="{x0 + c * step:.1f}" y="{y0 + r * step:.1f}" '
                    f'width="{cell}" height="{cell}" rx="1.4" fill="{PALETTE["portrait_levels"][lvl]}" '
                    f'style="animation-delay:{delay:.3f}s"/>'
                )
        return defs_elems, elems

    if not HAS_PIL:
        # Fallback to embedded rounded photo if Pillow isn't installed
        mime = IMAGE_MIME_TYPES.get(avatar_path.suffix.lower(), "image/jpeg")
        b64 = base64.b64encode(avatar_path.read_bytes()).decode("ascii")
        defs_elems.append(
            f'  <clipPath id="portraitClip"><rect x="{x0:.1f}" y="{y0:.1f}" width="{total_w:.1f}" height="{total_h:.1f}" rx="6"/></clipPath>'
        )
        elems.append(
            f'<image href="data:{mime};base64,{b64}" x="{x0:.1f}" y="{y0:.1f}" '
            f'width="{total_w:.1f}" height="{total_h:.1f}" preserveAspectRatio="xMidYMid slice" '
            f'clip-path="url(#portraitClip)"/>'
        )
        return defs_elems, elems

    img = Image.open(avatar_path).convert("L")
    w, h = img.size
    # Trim thin outer margins slightly & focus square crop on the face
    side = int(min(w, h) * 0.86)
    left = max(0, (w - side) // 2)
    top = max(0, int((h - side) * 0.32))
    img = img.crop((left, top, left + side, top + side))
    img = ImageOps.autocontrast(img, cutoff=2)
    img = ImageEnhance.Contrast(img).enhance(1.38)
    img = ImageEnhance.Brightness(img).enhance(1.06)
    img = img.resize((cols, rows), Image.Resampling.LANCZOS)

    px = img.load()
    for r in range(rows):
        for c in range(cols):
            val = int(px[c, r])
            # Gentle vignette around outer ring for a glowing portrait vibe
            nx = (c - (cols - 1) / 2) / (cols / 2)
            ny = (r - (rows - 1) / 2) / (rows / 2)
            dist = math.sqrt(nx * nx + ny * ny)
            if dist > 1.05:
                val = int(val * max(0.32, 1.0 - (dist - 1.05) * 1.4))

            if val < 42:
                lvl = 0
            elif val < 98:
                lvl = 1
            elif val < 150:
                lvl = 2
            elif val < 198:
                lvl = 3
            else:
                lvl = 4

            delay = 0.08 + (r + c) * 0.013
            shimmer_delay = 1.15 + (r * 0.06 + c * 0.09)
            fill = PALETTE["portrait_levels"][lvl]
            cls = "px-live" if lvl >= 2 else "px-soft"
            elems.append(
                f'<rect class="{cls}" x="{x0 + c * step:.1f}" y="{y0 + r * step:.1f}" '
                f'width="{cell}" height="{cell}" rx="1.4" fill="{fill}" '
                f'style="animation-delay:{delay:.3f}s,{shimmer_delay:.2f}s"/>'
            )

    return defs_elems, elems


def build_led_wordmark(text: str, x0: float, y0: float, max_w: float, base_delay: float = 0.28) -> tuple[list[str], float]:
    # Compose matrix columns (7 rows tall)
    matrix_cols: list[list[int]] = []
    for idx, ch in enumerate(text):
        glyph = FONT_7H.get(ch) or FONT_7H.get(ch.upper()) or FONT_7H[" "]
        gw = len(glyph[0])
        for c in range(gw):
            col = [1 if glyph[r][c] == "1" else 0 for r in range(7)]
            matrix_cols.append(col)
        if idx < len(text) - 1:
            matrix_cols.append([0] * 7)

    # Pad 2 quiet columns on each side for authentic LED panel frame
    pad_cols = 2
    full_cols = [[0] * 7 for _ in range(pad_cols)] + matrix_cols + [[0] * 7 for _ in range(pad_cols)]
    n_cols = len(full_cols)

    # Choose largest crisp cell size that fits inside max_w
    gap = 2.0
    cell = min(8.2, max(4.5, (max_w - (n_cols - 1) * gap) / n_cols))
    step = cell + gap
    panel_h = 7 * step - gap

    elems: list[str] = []
    for c, col in enumerate(full_cols):
        px = x0 + c * step
        for r in range(7):
            py = y0 + r * step
            if col[r] == 1:
                # Subtle organic brightness variation across lit dots
                shade_idx = (c + r * 2) % 6
                lvl = 4 if shade_idx in (0, 2, 4) else 3
                delay = base_delay + c * 0.015 + r * 0.008
                glow_delay = 1.35 + c * 0.075
                elems.append(
                    f'<rect class="led-on" x="{px:.1f}" y="{py:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
                    f'rx="1.6" fill="{PALETTE["levels"][lvl]}" style="animation-delay:{delay:.3f}s,{glow_delay:.2f}s"/>'
                )
            else:
                elems.append(
                    f'<rect x="{px:.1f}" y="{py:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
                    f'rx="1.6" fill="{PALETTE["empty_cell"]}"/>'
                )
    return elems, panel_h


def build_waffle_languages(
    top_langs: list[tuple[str, int]],
    total_lang_repos: int,
    x0: float,
    y0: float,
    base_delay: float = 1.65,
) -> list[str]:
    elems: list[str] = []
    if not top_langs:
        return elems

    # Bucket into top 4 + Other (if > 5) so chart stays crisp with 5 colors
    if len(top_langs) > 5:
        buckets = list(top_langs[:4])
        other_cnt = sum(c for _, c in top_langs[4:])
        buckets.append(("Other", other_cnt))
    else:
        buckets = list(top_langs)

    bucket_total = sum(c for _, c in buckets) or 1
    # Largest-remainder method so squares always sum to exactly 100
    raw = [(lang, (cnt / bucket_total) * 100.0) for lang, cnt in buckets]
    floors = [(lang, int(val), val - int(val)) for lang, val in raw]
    rem = 100 - sum(f for _, f, _ in floors)
    order = sorted(range(len(floors)), key=lambda i: floors[i][2], reverse=True)
    counts = [f for _, f, _ in floors]
    for i in range(max(0, rem)):
        counts[order[i % len(counts)]] += 1

    # Map 100 squares in row-major order (top-left to bottom-right)
    cell_colors: list[str] = []
    for i, (lang, _) in enumerate(buckets):
        color = PALETTE["waffle"][i % len(PALETTE["waffle"])]
        cell_colors.extend([color] * counts[i])
    cell_colors = (cell_colors + [PALETTE["empty_cell"]] * 100)[:100]

    cell = 11.5
    gap = 3.0
    step = cell + gap
    for r in range(10):
        for c in range(10):
            idx = r * 10 + c
            fill = cell_colors[idx]
            delay = base_delay + (r + c) * 0.017
            pulse_delay = 2.60 + (r + c) * 0.11
            elems.append(
                f'<rect class="waf-sq" x="{x0 + c * step:.1f}" y="{y0 + r * step:.1f}" '
                f'width="{cell}" height="{cell}" rx="2.4" fill="{fill}" '
                f'style="animation-delay:{delay:.3f}s,{pulse_delay:.2f}s"/>'
            )

    # Legend right side
    lx = x0 + 10 * step + 22
    ly = y0 + 16
    for i, (lang, _) in enumerate(buckets):
        color = PALETTE["waffle"][i % len(PALETTE["waffle"])]
        pct = counts[i]
        raw_label = LANG_LABELS.get(lang, lang)
        label = raw_label if len(raw_label) <= 15 else raw_label[:14] + "…"
        ry = ly + i * 26
        delay = base_delay + 0.14 + i * 0.08
        elems.append(f'<g class="row" style="animation-delay:{delay:.3f}s">')
        elems.append(
            f'<rect class="dot-pulse" x="{lx:.1f}" y="{ry - 9:.1f}" width="10" height="10" rx="2.2" fill="{color}" '
            f'style="animation-delay:{i * 0.35:.2f}s"/>'
        )
        elems.append(
            f'<text x="{lx + 18:.1f}" y="{ry:.1f}" fill="{PALETTE["text"]}" font-size="11.5">{esc(label)}</text>'
        )
        elems.append(
            f'<text x="{lx + 186:.1f}" y="{ry:.1f}" text-anchor="end" fill="{PALETTE["text"]}" font-size="11.5" font-weight="700">{pct}%</text>'
        )
        elems.append("</g>")

    return elems


def build_stats_bars(
    metrics: list[tuple[str, int]],
    x0: float,
    y_base: float,
    card_w: float,
    base_delay: float = 1.50,
) -> list[str]:
    elems: list[str] = []
    n = len(metrics)
    inner_w = card_w - 44
    col_w = inner_w / n
    max_rows = 10
    sq_w, sq_h, gap_x, gap_y = 9.0, 7.0, 2.5, 2.5
    bar_w = 3 * sq_w + 2 * gap_x

    # Dotted pixel baseline
    n_dots = int(inner_w // 7)
    for i in range(n_dots):
        elems.append(
            f'<rect class="base-dot" x="{x0 + i * 7:.1f}" y="{y_base + 5:.1f}" width="4" height="4" rx="0.8" '
            f'fill="{PALETTE["empty_stroke"]}" style="animation-delay:{i * 0.05:.2f}s"/>'
        )

    max_val = max((v for _, v in metrics), default=1) or 1
    max_log = math.log10(max_val + 1)

    for idx, (label, val) in enumerate(metrics):
        cx = x0 + idx * col_w + col_w / 2
        bx = cx - bar_w / 2

        if val <= 0:
            rows = 0
        else:
            rows = max(1, round((math.log10(val + 1) / max_log) * max_rows))
            rows = min(max_rows, rows)

        for r in range(rows):
            ry = y_base - (r + 1) * (sq_h + gap_y) + gap_y
            color_idx = min(len(PALETTE["bar_levels"]) - 1, int((r / max(1, rows - 1)) * (len(PALETTE["bar_levels"]) - 1))) if rows > 1 else 6
            fill = PALETTE["bar_levels"][color_idx]
            delay = base_delay + idx * 0.09 + r * 0.045
            pulse_delay = 2.40 + idx * 0.25 + r * 0.11
            for c in range(3):
                elems.append(
                    f'<rect class="bar-sq" x="{bx + c * (sq_w + gap_x):.1f}" y="{ry:.1f}" '
                    f'width="{sq_w}" height="{sq_h}" rx="1.6" fill="{fill}" '
                    f'style="animation-delay:{delay:.3f}s,{pulse_delay:.2f}s"/>'
                )

        # Floating bold value above bar
        val_y = y_base - rows * (sq_h + gap_y) - 9
        val_delay = base_delay + idx * 0.09 + rows * 0.045
        elems.append(
            f'<text class="fade" x="{cx:.1f}" y="{val_y:.1f}" text-anchor="middle" '
            f'fill="{PALETTE["text"]}" font-size="12.5" font-weight="700" '
            f'style="animation-delay:{val_delay:.3f}s">{val:,}</text>'
        )
        # Metric label below baseline
        elems.append(
            f'<text x="{cx:.1f}" y="{y_base + 26:.1f}" text-anchor="middle" '
            f'fill="{PALETTE["muted"]}" font-size="10.5">{esc(label)}</text>'
        )

    elems.append(
        f'<text x="{x0 + inner_w / 2:.1f}" y="{y_base + 45:.1f}" text-anchor="middle" '
        f'fill="{PALETTE["dim"]}" font-size="9.5">log scale</text>'
    )
    return elems


def build_contribution_grid(
    days: list[tuple[dt.date, int]],
    longest_range: tuple[dt.date, dt.date] | None,
    x0: float,
    y0: float,
    base_delay: float = 2.22,
) -> list[str]:
    elems: list[str] = []
    if not days:
        return elems

    cell = 8.2
    gap = 2.4
    step = cell + gap

    first_date = days[0][0]
    first_sunday = first_date - dt.timedelta(days=(first_date.weekday() + 1) % 7)
    day_map = dict(days)
    last_date = days[-1][0]
    total_weeks = ((last_date - first_sunday).days // 7) + 1
    if total_weeks > 53:
        first_sunday += dt.timedelta(weeks=total_weeks - 53)
        total_weeks = 53

    # Weekday labels
    for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        elems.append(
            f'<text x="{x0 - 8:.1f}" y="{y0 + row * step + 7.2:.1f}" text-anchor="end" '
            f'fill="{PALETTE["dim"]}" font-size="9">{label}</text>'
        )

    # Month labels
    last_month = None
    for w in range(total_weeks):
        col_date = first_sunday + dt.timedelta(days=w * 7)
        if col_date.month != last_month and w < total_weeks - 1:
            if last_month is not None or col_date.day <= 14:
                elems.append(
                    f'<text x="{x0 + w * step:.1f}" y="{y0 - 8:.1f}" fill="{PALETTE["muted"]}" '
                    f'font-size="9">{col_date.strftime("%b")}</text>'
                )
            last_month = col_date.month

    streak_elems: list[str] = []
    for w in range(total_weeks):
        delay = base_delay + w * 0.014
        week_rects: list[str] = []
        for r in range(7):
            cur_date = first_sunday + dt.timedelta(days=w * 7 + r)
            if cur_date > last_date or cur_date < first_date:
                continue
            lvl = day_map.get(cur_date, 0)
            px = x0 + w * step
            py = y0 + r * step
            fill = PALETTE["levels"][lvl]
            in_streak = (
                longest_range is not None
                and longest_range[0] <= cur_date <= longest_range[1]
                and lvl > 0
            )
            if in_streak:
                streak_elems.append(
                    f'<rect class="streak-cell" x="{px:.1f}" y="{py:.1f}" width="{cell}" height="{cell}" '
                    f'rx="2" fill="{fill}" stroke="{PALETTE["streak_outline"]}" stroke-width="1.25" '
                    f'style="animation-delay:{delay + 0.15:.3f}s"/>'
                )
            else:
                week_rects.append(
                    f'<rect x="{px:.1f}" y="{py:.1f}" width="{cell}" height="{cell}" '
                    f'rx="2" fill="{fill}"/>'
                )
        if week_rects:
            sweep_delay = 3.20 + w * 0.075
            elems.append(
                f'<g class="col-live" style="animation-delay:{delay:.3f}s,{sweep_delay:.2f}s">'
                + "".join(week_rects)
                + "</g>"
            )

    # Render streak highlights last so white borders sit cleanly on top
    elems.extend(streak_elems)
    return elems


def fmt_days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def fmt_homepage(url: str) -> str:
    cleaned = re.sub(r"^https?://", "", (url or "").strip()).rstrip("/")
    return cleaned if len(cleaned) <= 42 else cleaned[:41] + "…"


def fmt_date(d: dt.date) -> str:
    return d.strftime("%b %d, %Y")


def fmt_short_range(r: tuple[dt.date, dt.date] | None) -> str:
    if r is None:
        return "no active streak"
    s, e = r
    if s.year == e.year:
        return f"{s.strftime('%b %d')} - {e.strftime('%b %d, %Y')}"
    return f"{s.strftime('%b %d, %Y')} - {e.strftime('%b %d, %Y')}"


def render_svg(
    profile: dict,
    repos: list[dict],
    contrib_html: str,
    avatar_path: pathlib.Path | None = None,
    extra_stats: dict | None = None,
) -> str:
    username = profile.get("login") or "Pickle08"
    display_name = profile.get("name") or username
    bio = (profile.get("bio") or "Informatics Student | Developer").strip()
    location = profile.get("location") or ""
    public_repos = int(profile.get("public_repos", len(repos)))
    extra = extra_stats or {}

    (
        total_contribs,
        days,
        active_days,
        longest_streak,
        longest_range,
        current_streak,
        current_range,
    ) = parse_contributions(contrib_html)

    own_repos = [r for r in repos if not r.get("fork")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in own_repos)
    lang_counts = collections.Counter(r.get("language") for r in own_repos if r.get("language"))
    top_langs = lang_counts.most_common()
    total_lang_repos = sum(c for _, c in lang_counts.items()) or 1

    featured = pick_projects(repos)
    year_str = str(days[-1][0].year if days else dt.date.today().year)
    date_span = f"{fmt_date(days[0][0])} - Present" if days else "last 12 months"

    # Extract concise headline & focus lines from bio
    bio_parts = [p.strip() for p in bio.split("|") if p.strip()]
    role_headline = bio_parts[0] if bio_parts else "Developer"
    focus_line = " & ".join(bio_parts[1:]) if len(bio_parts) > 1 else bio
    if len(focus_line) > 54:
        focus_line = focus_line[:53] + "…"
    bio_short = bio if len(bio) <= 58 else bio[:57] + "…"
    top3_lang_str = ", ".join(lang for lang, _ in top_langs[:3]) or "Code"

    # Layout constants
    W, M = 860, 24
    CW = W - 2 * M  # 812
    H = 1344

    # Card coordinates
    c1_y, c1_h = 24, 236     # Hero
    c2_y, c2_h = 278, 192    # About (git log --graph)
    c3_y, c3_h = 488, 232    # Stats & Languages
    half_gap = 16
    half_w = (CW - half_gap) // 2  # 398
    c4_y, c4_h = 738, 210    # Contributions
    c5h_y, c5h_h = 966, 46   # Projects header bar
    c5_y, p_h, p_gap = 1024, 98, 12
    c6_y, c6_h = 1244, 76    # Footer git push

    portrait_defs, portrait_elems = build_portrait_mosaic(
        avatar_path, x0=M + 26, y0=c1_y + 20, cols=24, rows=24, cell=6.8, gap=1.4
    )

    svg: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="Commit Grid profile card for {esc(username)}">',
        f"<title>{esc(username)} — Commit Grid</title>",
        "<style>",
        """
  text {
    font-family: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace;
  }
  .card {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center top;
    animation: cardIn 0.52s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }
  .px {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center;
    animation: sqPop 0.34s cubic-bezier(0.34, 1.56, 0.64, 1) forwards;
  }
  .px-live {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center;
    animation: sqPop 0.34s cubic-bezier(0.34, 1.56, 0.64, 1) forwards, portraitShimmer 3.6s ease-in-out infinite;
  }
  .px-soft {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center;
    animation: sqPop 0.34s cubic-bezier(0.34, 1.56, 0.64, 1) forwards, softShimmer 4.4s ease-in-out infinite;
  }
  .led-on {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center;
    animation: sqPop 0.30s cubic-bezier(0.34, 1.56, 0.64, 1) forwards, ledScan 3.2s ease-in-out infinite;
  }
  .sq, .waf-sq {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center;
    animation: sqPop 0.28s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }
  .waf-sq {
    animation: sqPop 0.28s cubic-bezier(0.22, 1, 0.36, 1) forwards, waffleWave 3.8s ease-in-out infinite;
  }
  .bar-sq {
    opacity: 0;
    transform-box: fill-box;
    transform-origin: center bottom;
    animation: barRise 0.30s cubic-bezier(0.22, 1, 0.36, 1) forwards, barPulse 2.8s ease-in-out infinite;
  }
  .col {
    opacity: 0;
    animation: fadeIn 0.30s ease-out forwards;
  }
  .col-live {
    opacity: 0;
    animation: fadeIn 0.30s ease-out forwards, gridSweep 4.6s ease-in-out infinite;
  }
  .ico-sq {
    animation: iconWave 2.4s ease-in-out infinite;
  }
  .node-pulse {
    transform-box: fill-box;
    transform-origin: center;
    animation: nodeGlow 2.4s ease-in-out infinite;
  }
  .dot-pulse {
    animation: iconWave 2.8s ease-in-out infinite;
  }
  .base-dot {
    animation: baseRipple 3.2s ease-in-out infinite;
  }
  .div-dot {
    animation: baseRipple 2.8s ease-in-out infinite;
  }
  .star-twinkle {
    animation: starGlow 2.6s ease-in-out infinite;
  }
  .bg-shimmer {
    animation: bgBreath 6.0s ease-in-out infinite;
  }
  .row {
    opacity: 0;
    transform-box: fill-box;
    animation: rowSlide 0.38s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }
  .fade {
    opacity: 0;
    animation: fadeIn 0.35s ease-out forwards;
  }
  .draw-line {
    stroke-dasharray: 120;
    stroke-dashoffset: 120;
    animation: drawDown 0.55s ease-out forwards;
  }
  .streak-cell {
    opacity: 0;
    animation: fadeIn 0.30s ease-out forwards, streakGlow 2.2s ease-in-out 3.0s infinite;
  }
  .wave-sq {
    animation: headerWave 2.0s ease-in-out infinite;
  }
  .push-sq {
    transform-box: fill-box;
    transform-origin: center;
    animation: pushWave 2.1s ease-in-out infinite;
  }
  .cursor {
    animation: cursorBlink 1.1s steps(1, end) infinite;
  }
  @keyframes cardIn {
    0%   { opacity: 0; transform: translateY(10px) scale(0.988); }
    100% { opacity: 1; transform: translateY(0) scale(1); }
  }
  @keyframes sqPop {
    0%   { opacity: 0; transform: scale(0.25); }
    100% { opacity: 1; transform: scale(1); }
  }
  @keyframes portraitShimmer {
    0%, 100% { opacity: 1; }
    50%      { opacity: 0.62; }
  }
  @keyframes softShimmer {
    0%, 100% { opacity: 0.95; }
    50%      { opacity: 0.45; }
  }
  @keyframes ledScan {
    0%, 72%, 100% { opacity: 1; }
    86%           { opacity: 0.50; }
  }
  @keyframes waffleWave {
    0%, 70%, 100% { opacity: 1; }
    85%           { opacity: 0.58; }
  }
  @keyframes barRise {
    0%   { opacity: 0; transform: translateY(6px) scale(0.75); }
    100% { opacity: 1; transform: translateY(0) scale(1); }
  }
  @keyframes barPulse {
    0%, 68%, 100% { opacity: 1; }
    84%           { opacity: 0.62; }
  }
  @keyframes gridSweep {
    0%, 74%, 100% { opacity: 1; }
    87%           { opacity: 0.52; }
  }
  @keyframes iconWave {
    0%, 100% { opacity: 0.50; }
    50%      { opacity: 1; }
  }
  @keyframes nodeGlow {
    0%, 60%, 100% { opacity: 1; transform: scale(1); }
    80%           { opacity: 0.55; transform: scale(1.22); }
  }
  @keyframes baseRipple {
    0%, 70%, 100% { opacity: 0.45; }
    85%           { opacity: 1; }
  }
  @keyframes starGlow {
    0%, 100% { opacity: 0.65; }
    50%      { opacity: 1; }
  }
  @keyframes bgBreath {
    0%, 100% { opacity: 0.55; }
    50%      { opacity: 1; }
  }
  @keyframes rowSlide {
    0%   { opacity: 0; transform: translateX(-8px); }
    100% { opacity: 1; transform: translateX(0); }
  }
  @keyframes fadeIn {
    0%   { opacity: 0; }
    100% { opacity: 1; }
  }
  @keyframes drawDown {
    0%   { stroke-dashoffset: 120; }
    100% { stroke-dashoffset: 0; }
  }
  @keyframes streakGlow {
    0%, 100% { stroke-opacity: 1; }
    50%      { stroke-opacity: 0.35; }
  }
  @keyframes headerWave {
    0%, 100% { opacity: 0.22; }
    50%      { opacity: 1; }
  }
  @keyframes pushWave {
    0%, 100% { transform: scale(0.48); opacity: 0.22; }
    35%      { transform: scale(1.02); opacity: 1; }
    70%      { transform: scale(0.72); opacity: 0.52; }
  }
  @keyframes cursorBlink {
    0%, 49%  { opacity: 1; }
    50%, 100% { opacity: 0; }
  }
  @media (prefers-reduced-motion: reduce) {
    .card, .px, .px-live, .px-soft, .led-on, .sq, .waf-sq, .bar-sq, .col, .col-live, .row, .fade,
    .streak-cell, .ico-sq, .node-pulse, .dot-pulse, .base-dot, .div-dot, .star-twinkle, .bg-shimmer {
      opacity: 1 !important; transform: none !important; animation: none !important;
    }
    .draw-line { stroke-dashoffset: 0 !important; animation: none !important; }
    .wave-sq, .push-sq, .cursor { opacity: 1 !important; transform: none !important; animation: none !important; }
  }
""",
        "</style>",
        "<defs>",
        '  <pattern id="bgDots" width="22" height="22" patternUnits="userSpaceOnUse">',
        f'    <rect x="0" y="0" width="2" height="2" rx="0.5" fill="{PALETTE["dot"]}" opacity="0.7"/>',
        "  </pattern>",
        *portrait_defs,
        "</defs>",
        f'<rect width="{W}" height="{H}" rx="14" fill="{PALETTE["bg"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>',
        f'<rect class="bg-shimmer" width="{W}" height="{H}" rx="14" fill="url(#bgDots)"/>',
    ]

    # ── CARD 1: HERO (PORTRAIT MOSAIC + LED WORDMARK) ────────────────────────
    svg.append('<g class="card" style="animation-delay:0.05s">')
    svg.append(
        f'<rect x="{M}" y="{c1_y}" width="{CW}" height="{c1_h}" rx="12" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.extend(portrait_elems)

    rx_col = M + 252  # right column starts cleanly after 24x24 mosaic (~195px + frame)
    right_max_w = W - M - 26 - rx_col

    svg.append(
        f'<text class="fade" x="{rx_col}" y="{c1_y + 42}" fill="{PALETTE["muted"]}" font-size="11.5" '
        f'style="animation-delay:0.18s">~/{esc(username.lower())} $ whoami</text>'
        f'<rect class="cursor" x="{rx_col + int((len(username) + 12) * 7.0)}" y="{c1_y + 32}" width="6.5" height="11.5" rx="1.2" fill="{PALETTE["accent"]}"/>'
    )
    wm_elems, wm_h = build_led_wordmark(display_name, x0=rx_col, y0=c1_y + 56, max_w=right_max_w, base_delay=0.26)
    svg.extend(wm_elems)
    svg.append(build_less_more(rx_col + right_max_w, c1_y + 56 + wm_h + 10, align_right=True))

    meta_y = c1_y + 158
    svg.append(
        f'<text class="row" x="{rx_col}" y="{meta_y}" fill="{PALETTE["text"]}" font-size="17" font-weight="700" '
        f'style="animation-delay:0.68s">{esc(role_headline)}</text>'
    )
    if location:
        # Clean crisp location pin SVG icon
        py_pin = meta_y + 14
        svg.append(
            f'<g class="row" style="animation-delay:0.74s">'
            f'<path d="M{rx_col + 5} {py_pin}c-2.5 0-4.5 1.9-4.5 4.3 0 3.2 4.5 7.7 4.5 7.7s4.5-4.5 4.5-7.7c0-2.4-2-4.3-4.5-4.3zm0 5.8a1.5 1.5 0 110-3 1.5 1.5 0 010 3z" '
            f'fill="none" stroke="{PALETTE["accent"]}" stroke-width="1.2"/>'
            f'<text x="{rx_col + 16}" y="{py_pin + 8.5}" fill="{PALETTE["muted"]}" font-size="12">{esc(location)}</text>'
            f'</g>'
        )
    svg.append(
        f'<text class="row" x="{rx_col}" y="{meta_y + 42}" fill="{PALETTE["accent"]}" font-size="12" '
        f'style="animation-delay:0.80s">@{esc(username.lower())}</text>'
    )
    svg.append("</g>")

    # ── CARD 2: ABOUT (git log --graph) ──────────────────────────────────────
    svg.append('<g class="card" style="animation-delay:0.90s">')
    svg.append(
        f'<rect x="{M}" y="{c2_y}" width="{CW}" height="{c2_h}" rx="12" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.append(icon_3x3(M + 20, c2_y + 19, size=4.2, gap=1.6))
    svg.append(
        f'<text x="{M + 44}" y="{c2_y + 30}" fill="{PALETTE["text"]}" font-size="14" font-weight="700">About</text>'
    )
    svg.append(
        f'<text x="{M + 98}" y="{c2_y + 30}" fill="{PALETTE["muted"]}" font-size="11.5">git log --graph</text>'
    )

    tx, ty, tw, th = M + 20, c2_y + 46, CW - 40, c2_h - 62
    svg.append(
        f'<rect x="{tx}" y="{ty}" width="{tw}" height="{th}" rx="8" '
        f'fill="{PALETTE["card_inner"]}" stroke="{PALETTE["border_subtle"]}" stroke-width="1"/>'
    )
    svg.append(
        f'<text x="{tx + 16}" y="{ty + 24}" fill="{PALETTE["muted"]}" font-size="11">'
        f'$ git log --graph --oneline --decorate</text>'
        f'<rect class="cursor" x="{tx + 276}" y="{ty + 14}" width="6.5" height="11" rx="1.2" fill="{PALETTE["accent"]}"/>'
    )

    # Vertical branch line drawing downward
    gx = tx + 22
    y_first = ty + 47
    y_last = ty + 47 + 3 * 24
    svg.append(
        f'<line class="draw-line" x1="{gx}" y1="{y_first}" x2="{gx}" y2="{y_last}" '
        f'stroke="{PALETTE["accent"]}" stroke-width="2" style="animation-delay:1.02s"/>'
    )

    commits = [
        (short_hash(f"{username}-head-{bio}"), "(HEAD -> main)  ", bio_short, "now"),
        (short_hash(f"{username}-lang-{top3_lang_str}"), "", f"Writing {top3_lang_str}", year_str),
        (short_hash(f"{username}-focus-{focus_line}"), "", f"Focusing on {focus_line}", "focus"),
        (short_hash(f"{username}-contribs-{total_contribs}"), "", f"{total_contribs:,} contributions in the last year", "last 12 months"),
    ]
    for i, (hsh, ref, msg, tag) in enumerate(commits):
        ry = ty + 47 + i * 24
        delay = 1.02 + i * 0.11
        svg.append(f'<g class="row" style="animation-delay:{delay:.3f}s">')
        svg.append(
            f'<rect class="node-pulse" x="{gx - 4.5:.1f}" y="{ry - 4.5:.1f}" width="9" height="9" rx="2" '
            f'fill="{PALETTE["accent"]}" style="animation-delay:{i * 0.45:.2f}s"/>'
        )
        msg_x = tx + 100
        if ref:
            svg.append(
                f'<text x="{tx + 38}" y="{ry + 4}" fill="{PALETTE["accent"]}" font-size="11">{hsh}</text>'
            )
            svg.append(
                f'<text x="{msg_x}" y="{ry + 4}" font-size="11">'
                f'<tspan fill="{PALETTE["accent"]}" font-weight="600">{esc(ref)}</tspan>'
                f'<tspan fill="{PALETTE["text"]}">{esc(msg)}</tspan></text>'
            )
        else:
            svg.append(
                f'<text x="{tx + 38}" y="{ry + 4}" fill="{PALETTE["accent"]}" font-size="11">{hsh}</text>'
            )
            svg.append(
                f'<text x="{msg_x}" y="{ry + 4}" fill="{PALETTE["text"]}" font-size="11">{esc(msg)}</text>'
            )
        svg.append(
            f'<text x="{tx + tw - 16}" y="{ry + 4}" text-anchor="end" fill="{PALETTE["dim"]}" font-size="10.5">{esc(tag)}</text>'
        )
        svg.append("</g>")
    svg.append("</g>")

    # ── CARD 3 LEFT: STATS (3-wide pixel stacked bars) ───────────────────────
    svg.append('<g class="card" style="animation-delay:1.42s">')
    svg.append(
        f'<rect x="{M}" y="{c3_y}" width="{half_w}" height="{c3_h}" rx="12" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.append(icon_3x3(M + 20, c3_y + 19, size=4.2, gap=1.6))
    svg.append(
        f'<text x="{M + 44}" y="{c3_y + 30}" fill="{PALETTE["text"]}" font-size="14" font-weight="700">Stats</text>'
    )
    svg.append(
        f'<text x="{M + 96}" y="{c3_y + 30}" fill="{PALETTE["muted"]}" font-size="11">last 12 months</text>'
    )
    stats_metrics = [
        ("Commits", total_contribs),
        ("PRs", int(extra.get("prs", 0))),
        ("Issues", int(extra.get("issues", 0))),
        ("Stars", total_stars),
        ("Repos", public_repos),
    ]
    svg.extend(build_stats_bars(stats_metrics, x0=M + 22, y_base=c3_y + 174, card_w=half_w, base_delay=1.52))
    svg.append("</g>")

    # ── CARD 3 RIGHT: LANGUAGES (10x10 waffle chart, 1 sq = 1%) ──────────────
    lx_card = M + half_w + half_gap
    svg.append('<g class="card" style="animation-delay:1.56s">')
    svg.append(
        f'<rect x="{lx_card}" y="{c3_y}" width="{half_w}" height="{c3_h}" rx="12" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.append(icon_3x3(lx_card + 20, c3_y + 19, size=4.2, gap=1.6))
    svg.append(
        f'<text x="{lx_card + 44}" y="{c3_y + 30}" fill="{PALETTE["text"]}" font-size="14" font-weight="700">Languages</text>'
    )
    svg.append(
        f'<text x="{lx_card + 132}" y="{c3_y + 30}" fill="{PALETTE["muted"]}" font-size="11">by repository</text>'
    )
    svg.extend(build_waffle_languages(top_langs, total_lang_repos, x0=lx_card + 22, y0=c3_y + 52, base_delay=1.66))
    svg.append(
        f'<text x="{lx_card + 22}" y="{c3_y + c3_h - 14}" fill="{PALETTE["dim"]}" font-size="9.5">1 square = 1%</text>'
    )
    svg.append("</g>")

    # ── CARD 4: CONTRIBUTIONS (53-week grid + streak sidebar) ────────────────
    svg.append('<g class="card" style="animation-delay:2.10s">')
    svg.append(
        f'<rect x="{M}" y="{c4_y}" width="{CW}" height="{c4_h}" rx="12" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.append(icon_3x3(M + 20, c4_y + 19, size=4.2, gap=1.6))
    svg.append(
        f'<text x="{M + 44}" y="{c4_y + 30}" fill="{PALETTE["text"]}" font-size="14" font-weight="700">Contributions</text>'
    )
    svg.append(
        f'<text x="{M + 162}" y="{c4_y + 30}" fill="{PALETTE["muted"]}" font-size="11">last 12 months</text>'
    )

    grid_x, grid_y = M + 46, c4_y + 62
    svg.extend(build_contribution_grid(days, longest_range, grid_x, grid_y, base_delay=2.20))

    # Legend under contribution graph
    leg_y = c4_y + 150
    svg.append(
        f'<rect x="{grid_x}" y="{leg_y}" width="8.5" height="8.5" rx="2" '
        f'fill="{PALETTE["levels"][3]}" stroke="{PALETTE["streak_outline"]}" stroke-width="1.2"/>'
        f'<text x="{grid_x + 14}" y="{leg_y + 7.5}" fill="{PALETTE["muted"]}" font-size="9.5">longest streak</text>'
    )
    svg.append(build_less_more(grid_x + 53 * 10.6 - 2, leg_y, align_right=True))
    svg.append(
        f'<text x="{grid_x}" y="{c4_y + 182}" fill="{PALETTE["text"]}" font-size="11" font-weight="600">'
        f'{total_contribs:,} contributions in the last year</text>'
    )

    # Vertical dotted divider separating graph from streak stats sidebar
    div_x = M + 626
    for i in range(18):
        svg.append(
            f'<rect class="div-dot" x="{div_x}" y="{c4_y + 42 + i * 8.5:.1f}" width="3" height="3.5" rx="0.6" '
            f'fill="{PALETTE["border"]}" style="animation-delay:{i * 0.12:.2f}s"/>'
        )

    sb_x = div_x + 20
    sidebar = [
        ("Total contributions", f"{total_contribs:,}", date_span, PALETTE["text"], 2.40),
        ("Current streak", fmt_days(current_streak), fmt_short_range(current_range), PALETTE["text"], 2.52),
        ("Longest streak", fmt_days(longest_streak), fmt_short_range(longest_range), PALETTE["accent"], 2.64),
    ]
    for i, (lbl, val, sub, val_color, delay) in enumerate(sidebar):
        sy = c4_y + 52 + i * 52
        svg.append(f'<g class="row" style="animation-delay:{delay:.2f}s">')
        svg.append(f'<text x="{sb_x}" y="{sy}" fill="{PALETTE["muted"]}" font-size="10">{esc(lbl)}</text>')
        svg.append(f'<text x="{sb_x}" y="{sy + 20}" fill="{val_color}" font-size="18" font-weight="700">{esc(val)}</text>')
        svg.append(f'<text x="{sb_x}" y="{sy + 33}" fill="{PALETTE["dim"]}" font-size="9">{esc(sub)}</text>')
        svg.append("</g>")
    svg.append("</g>")

    # ── CARD 5: PROJECTS HEADER BAR + 2x2 REPO CARDS ─────────────────────────
    svg.append('<g class="card" style="animation-delay:2.92s">')
    svg.append(
        f'<rect x="{M}" y="{c5h_y}" width="{CW}" height="{c5h_h}" rx="10" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.append(icon_3x3(M + 20, c5h_y + 15, size=4.2, gap=1.6))
    svg.append(
        f'<text x="{M + 44}" y="{c5h_y + 27}" fill="{PALETTE["text"]}" font-size="14" font-weight="700">Projects</text>'
    )
    svg.append(
        f'<text x="{M + 122}" y="{c5h_y + 27}" fill="{PALETTE["muted"]}" font-size="11">featured repositories</text>'
    )
    # Right-side 22-square green wave bar
    n_wave = 22
    wx0 = W - M - 20 - n_wave * 11
    for i in range(n_wave):
        lvl = 1 if i < 6 else (2 if i < 12 else (3 if i < 17 else 4))
        delay = (i * 0.08)
        svg.append(
            f'<rect class="wave-sq" x="{wx0 + i * 11}" y="{c5h_y + 19}" width="8" height="8" rx="1.8" '
            f'fill="{PALETTE["levels"][lvl]}" style="animation-delay:{delay:.2f}s"/>'
        )
    svg.append("</g>")

    # 2x2 Repo cards
    for idx, repo in enumerate(featured):
        row, col = divmod(idx, 2)
        px = M + col * (half_w + half_gap)
        py = c5_y + row * (p_h + p_gap)
        name = repo["name"]
        disp_repo = name if len(name) <= 27 else name[:26] + "…"
        lang = repo.get("language") or "Code"
        stars = int(repo.get("stargazers_count", 0))
        dot_color = LANG_COLORS.get(lang, PALETTE["accent"])
        delay = 3.04 + idx * 0.11

        svg.append(f'<g class="card" style="animation-delay:{delay:.2f}s">')
        svg.append(
            f'<rect x="{px}" y="{py}" width="{half_w}" height="{p_h}" rx="10" '
            f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
        )
        # Tiny repo/bookmark icon
        svg.append(
            f'<path d="M{px + 20} {py + 21}h9v13l-4.5-2.5L{px + 20} {py + 34}z" '
            f'fill="none" stroke="{PALETTE["accent"]}" stroke-width="1.4" stroke-linejoin="round"/>'
        )
        svg.append(
            f'<text x="{px + 38}" y="{py + 32}" fill="{PALETTE["text"]}" font-size="14" font-weight="700">'
            f'{esc(disp_repo)}</text>'
        )
        sub_url = fmt_homepage(repo.get("homepage") or "") or f"github.com/{username.lower()}/{name}"
        svg.append(
            f'<text x="{px + 38}" y="{py + 49}" fill="{PALETTE["dim"]}" font-size="9.5">'
            f'{esc(sub_url)}</text>'
        )
        # 3x3 commit badge top right
        pattern_variants = [
            (2, 3, 4, 3, 4, 3, 4, 3, 2),
            (3, 2, 4, 4, 3, 2, 2, 4, 3),
            (2, 4, 3, 3, 2, 4, 4, 3, 2),
            (4, 3, 2, 2, 4, 3, 3, 2, 4),
        ]
        svg.append(icon_3x3(px + half_w - 42, py + 20, size=5.5, gap=2.0, bright_pattern=pattern_variants[idx % 4], phase=idx * 0.35))
        # Bottom row: language dot + name | star count
        svg.append(
            f'<rect class="dot-pulse" x="{px + 20}" y="{py + p_h - 24}" width="8" height="8" rx="1.8" fill="{dot_color}" '
            f'style="animation-delay:{idx * 0.3:.2f}s"/>'
        )
        svg.append(
            f'<text x="{px + 34}" y="{py + p_h - 16.5}" fill="{PALETTE["muted"]}" font-size="10.5">{esc(lang)}</text>'
        )
        svg.append(
            f'<text class="star-twinkle" x="{px + half_w - 20}" y="{py + p_h - 16.5}" text-anchor="end" fill="{PALETTE["muted"]}" font-size="10.5" '
            f'style="animation-delay:{idx * 0.4:.2f}s">★ {stars}</text>'
        )
        svg.append("</g>")

    # ── CARD 6: FOOTER ($ git push origin main + infinite wave) ──────────────
    svg.append('<g class="card" style="animation-delay:3.55s">')
    svg.append(
        f'<rect x="{M}" y="{c6_y}" width="{CW}" height="{c6_h}" rx="12" '
        f'fill="{PALETTE["card"]}" stroke="{PALETTE["border"]}" stroke-width="1"/>'
    )
    svg.append(
        f'<text x="{M + 22}" y="{c6_y + 28}" font-size="12.5" font-weight="600">'
        f'<tspan fill="{PALETTE["accent"]}">$</tspan>'
        f'<tspan fill="{PALETTE["text"]}">  git push origin main</tspan></text>'
    )
    svg.append(
        f'<rect class="cursor" x="{M + 204}" y="{c6_y + 17}" width="7.5" height="13" rx="1.5" fill="{PALETTE["accent"]}"/>'
    )
    # 34-square traveling wave bar
    n_push = 34
    for i in range(n_push):
        bx = M + 22 + i * 14
        delay = i * 0.065
        lvl = 2 if i % 3 == 0 else (3 if i % 3 == 1 else 4)
        svg.append(
            f'<rect class="push-sq" x="{bx}" y="{c6_y + 44}" width="10" height="10" rx="2" '
            f'fill="{PALETTE["levels"][lvl]}" style="animation-delay:{delay:.3f}s"/>'
        )
    svg.append(
        f'<text x="{W - M - 22}" y="{c6_y + 53}" text-anchor="end" fill="{PALETTE["dim"]}" font-size="10">'
        f'commit-grid · auto-updated daily</text>'
    )
    svg.append("</g>")

    svg.append("</svg>")
    return "\n".join(svg) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate animated Commit Grid SVG for GitHub profile README.")
    parser.add_argument("--username", default="Pickle08", help="GitHub username")
    parser.add_argument("--cached-dir", type=pathlib.Path, default=None, help="Directory with profile.json, repos.json and contributions.html")
    parser.add_argument("--avatar", type=pathlib.Path, default=None, help="Path to avatar image (auto-detects in assets/ if omitted)")
    parser.add_argument("--output", type=pathlib.Path, default=pathlib.Path("commit-grid.svg"), help="Output SVG path")
    args = parser.parse_args()

    profile, repos, contrib_html, extra_stats = load_data(args.username, args.cached_dir)
    avatar_path = find_avatar_path(args.avatar)
    svg = render_svg(profile, repos, contrib_html, avatar_path=avatar_path, extra_stats=extra_stats)
    args.output.write_text(svg, encoding="utf-8")
    avatar_note = f" with mosaic portrait from {avatar_path.name}" if avatar_path else ""
    print(f"Wrote {args.output} ({len(svg)} bytes){avatar_note}")


if __name__ == "__main__":
    main()
