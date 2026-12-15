#!/usr/bin/env python3
"""Draw the profile: SVG panels into assets/, the page into README.md. Standard library only.

    python3 scripts/build.py                     # images + README pointing at GitHub
    python3 scripts/build.py --base assets       # README pointing at the local images (preview)
    python3 scripts/build.py --offline           # use scripts/repos.json instead of the GitHub API

The memory card's saves are your public repos, fetched from the GitHub API (set GITHUB_TOKEN to
avoid the rate limit), with config.PROJECTS merged on top. The "now" panel is the same repos,
most recently pushed first, with their latest commit message and recent commit activity. Each
fetch is saved to scripts/repos.json, which is used when the API can't be reached.

The look borrows from the PS2 boot screen and memory card browser: towers of light in a dark
blue fog, and saves that float above the card. Every image shares one background colour and is
as wide as the page, so the rows join into one surface. Rows of two panels get a second,
stacked image for phones.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import json
import os
import random
import sys
import textwrap
import urllib.request
from html import escape
from pathlib import Path

import config as C

ROOT = Path(__file__).resolve().parent.parent
ASSETS = Path(__file__).resolve().parent / "assets"
REPOS_CACHE = Path(__file__).resolve().parent / "repos.json"
RAW = f"https://raw.githubusercontent.com/{C.USERNAME}/{C.USERNAME}/main/assets"
PROFILE = f"https://github.com/{C.USERNAME}"

# GitHub's profile column is one wide column at these widths; below them the stacked image is used.
WIDE = "(min-width: 1012px), (min-width: 600px) and (max-width: 767px)"

BG = "#04050f"
TEXT = "#e9eeff"
MUTED = "#9aa7d4"
DIM = "#6d7aa8"
CYAN = "#9fd9ff"
BLUE = "#4f7dff"
EDGE = "#25356f"
CW = 0.6  # JetBrains Mono advance, in em

STACK_ACCENTS = {
    "languages": CYAN,
    "build": "#a98dff",
    "data": "#7fe3a6",
    "system": "#78a6ff",
}


# ---------------------------------------------------------------- primitives

def font_css() -> str:
    def face(weight: int, file: str) -> str:
        data = base64.b64encode((ASSETS / file).read_bytes()).decode()
        return (f"@font-face{{font-family:J;font-weight:{weight};"
                f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")
    return face(400, "jbm-regular.woff2") + face(700, "jbm-bold.woff2")


STYLE = """
text{font-family:J,ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;fill:%s}
.b{font-weight:700}.m{fill:%s}.d{fill:%s}.c{fill:%s}
.pulse{animation:pulse 5s ease-in-out infinite}
@keyframes pulse{0%%,100%%{opacity:.45}50%%{opacity:1}}
.blink{animation:blink 1.1s steps(1) infinite}
@keyframes blink{50%%{opacity:0}}
.bob{animation:bob 4s ease-in-out infinite}
@keyframes bob{0%%,100%%{transform:translateY(0)}50%%{transform:translateY(-4px)}}
.rise{animation:rise 9s linear infinite;opacity:0}
@keyframes rise{0%%{transform:translateY(0);opacity:0}15%%{opacity:.9}100%%{transform:translateY(-90px);opacity:0}}
.drift{animation:drift 7s ease-in-out infinite}
@keyframes drift{0%%,100%%{opacity:.22}50%%{opacity:.52}}
""" % (TEXT, MUTED, DIM, CYAN)

DEFS = f"""<defs>
<linearGradient id="panel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d1642"/><stop offset="1" stop-color="#070a20"/></linearGradient>
<linearGradient id="pill" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#112058" stop-opacity=".85"/><stop offset="1" stop-color="#0a1236" stop-opacity=".65"/></linearGradient>
<linearGradient id="rule" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}" stop-opacity="0"/><stop offset=".5" stop-color="{CYAN}" stop-opacity=".55"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></linearGradient>
<linearGradient id="tower" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#cce5ff" stop-opacity=".82"/><stop offset=".35" stop-color="#4f7dff" stop-opacity=".38"/><stop offset="1" stop-color="#1b2a6b" stop-opacity="0"/></linearGradient>
<linearGradient id="tower2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#89bfff" stop-opacity=".62"/><stop offset=".4" stop-color="#2f56d6" stop-opacity=".28"/><stop offset="1" stop-color="#101b4d" stop-opacity="0"/></linearGradient>
<radialGradient id="fog" cx=".5" cy=".55" r=".5"><stop offset="0" stop-color="#2f56e0" stop-opacity=".42"/><stop offset=".58" stop-color="#16287a" stop-opacity=".16"/><stop offset="1" stop-color="{BG}" stop-opacity="0"/></radialGradient>
<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BG}" stop-opacity="0"/><stop offset="1" stop-color="{BG}"/></linearGradient>
<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="7"/></filter>
</defs>"""


def svg(width: int, height: int, body: str, label: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{escape(label)}">'
            f"<title>{escape(label)}</title><style>{font_css()}{STYLE}</style>{DEFS}"
            f'<rect width="{width}" height="{height}" fill="{BG}"/>{body}</svg>\n')


def t(x: float, y: float, s: str, size: float = 14, cls: str = "", anchor: str = "start", extra: str = "") -> str:
    c = f' class="{cls}"' if cls else ""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}"{c}{a}{extra}>{escape(s)}</text>'


def icon(x: float, y: float, code: int, size: float = 15, fill: str = CYAN) -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" style="fill:{fill}">&#x{code:X};</text>'


def width_of(s: str, size: float) -> float:
    return len(s) * size * CW


def clip(s: str, size: float, room: float) -> str:
    n = int(room / (size * CW))
    return s if len(s) <= n else s[: max(n - 1, 1)].rstrip() + "…"


def wrap(s: str, size: float, room: float) -> list[str]:
    return textwrap.wrap(s, max(int(room / (size * CW)), 8))


def parse_dt(value: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def short_date(dt: datetime.datetime, ref: datetime.datetime) -> str:
    if (ref - dt).days < 300:
        return f"{dt.day} {dt:%b}"
    return f"{dt:%b %Y}"


def cube(cx: float, cy: float, s: float, tint: str, glow: bool = True) -> str:
    """An isometric cube: s is the distance from the centre to the top corner."""
    a = s * 0.866
    top = f"{cx},{cy - s} {cx + a},{cy - s / 2} {cx},{cy} {cx - a},{cy - s / 2}"
    left = f"{cx - a},{cy - s / 2} {cx},{cy} {cx},{cy + s} {cx - a},{cy + s / 2}"
    right = f"{cx},{cy} {cx + a},{cy - s / 2} {cx + a},{cy + s / 2} {cx},{cy + s}"
    halo = f'<circle cx="{cx}" cy="{cy}" r="{s * 1.35:.1f}" fill="{tint}" opacity=".24" filter="url(#soft)"/>' if glow else ""
    edge = f'stroke="{tint}" stroke-opacity=".9" stroke-width="1" stroke-linejoin="round"'
    return (f"{halo}<polygon points='{top}' fill='{tint}' fill-opacity='.58' {edge}/>"
            f"<polygon points='{left}' fill='{tint}' fill-opacity='.28' {edge}/>"
            f"<polygon points='{right}' fill='{tint}' fill-opacity='.12' {edge}/>")


def frame(x: float, y: float, w: float, h: float, title: str, note: str, code: int) -> str:
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="url(#panel)" stroke="{EDGE}"/>'
            f'<rect x="{x + 18}" y="{y}" width="{w - 36}" height="1" fill="url(#rule)"/>'
            + icon(x + 20, y + 31, code)
            + t(x + 44, y + 31, title, 15, "b")
            + t(x + w - 20, y + 31, note, 12.5, "d", "end")
            + f'<rect x="{x + 20}" y="{y + 46}" width="{w - 40}" height="1" fill="url(#rule)" opacity=".6"/>')


# ---------------------------------------------------------------- projects

def github(path: str):
    """GET a GitHub API path as JSON."""
    request = urllib.request.Request(f"https://api.github.com/{path}",
                                     headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def fetch_repos() -> list[dict]:
    """Public repos owned by the user, oldest first, with recent commit dates and latest commit
    message for the ten most recently pushed non-hidden repos."""
    keep = ("name", "html_url", "description", "language", "topics", "fork", "archived",
            "created_at", "pushed_at")
    repos = [{k: r.get(k) for k in keep}
             for r in github(f"users/{C.USERNAME}/repos?type=owner&per_page=100")]
    candidates = [r for r in repos if not r["fork"] and not r["archived"] and r["name"] not in C.HIDDEN_REPOS]
    for repo in sorted(candidates, key=lambda r: r.get("pushed_at") or "", reverse=True)[:10]:
        commits = github(f"repos/{C.USERNAME}/{repo['name']}/commits?per_page=30")
        if commits:
            repo["last_commit"] = commits[0]["commit"]["message"].split("\n")[0].strip()
            repo["commit_dates"] = [
                c["commit"]["author"]["date"]
                for c in commits
                if c.get("commit", {}).get("author", {}).get("date")
            ]
    return sorted(repos, key=lambda r: r["created_at"])


def load_repos(offline: bool) -> list[dict]:
    """Fresh from GitHub when possible (and cached), else the last cached copy."""
    if not offline:
        try:
            repos = fetch_repos()
            REPOS_CACHE.write_text(json.dumps(repos, indent=2) + "\n", encoding="utf-8")
            return repos
        except OSError as error:
            print(f"GitHub API unreachable ({error}); using {REPOS_CACHE.name}", file=sys.stderr)
    return json.loads(REPOS_CACHE.read_text(encoding="utf-8")) if REPOS_CACHE.exists() else []


def configured_names() -> set[str]:
    return {p["name"] for p in C.PROJECTS}


def shown_repos(repos: list[dict]) -> list[dict]:
    """Repos the profile shows: not forks, not archived, not hidden, and either described on
    GitHub or explicitly configured in config.PROJECTS."""
    named = configured_names()
    return [r for r in repos if not r["fork"] and not r["archived"]
            and r["name"] not in C.HIDDEN_REPOS and (r["description"] or r["name"] in named)]


def reference_time(repos: list[dict], offline: bool) -> datetime.datetime:
    pushed = [parse_dt(r["pushed_at"]) for r in shown_repos(repos) if r.get("pushed_at")]
    latest = max(pushed) if pushed else datetime.datetime.now(datetime.timezone.utc)
    if offline:
        return latest
    now = datetime.datetime.now(datetime.timezone.utc)
    return now if (now - latest).days <= C.ACTIVE_DAYS else latest


def recent_commit_count(repo: dict, ref: datetime.datetime, days: int) -> int:
    cutoff = ref - datetime.timedelta(days=days)
    dates = repo.get("commit_dates") or []
    if dates:
        return sum(1 for d in dates if parse_dt(d) >= cutoff)
    if repo.get("pushed_at") and parse_dt(repo["pushed_at"]) >= cutoff:
        return 1
    return 0


def github_save(repo: dict, ref: datetime.datetime) -> dict:
    """A save made from what GitHub knows about a repo."""
    lang = repo["language"] or "Code"
    topics = repo["topics"] or []
    stack = [label for topic, label in C.STACK_TOPICS.items() if topic in topics][:2]
    pushed = parse_dt(repo["pushed_at"]) if repo.get("pushed_at") else None
    active = bool(pushed and (ref - pushed).days <= C.ACTIVE_DAYS)
    return {
        "name": repo["name"],
        "url": repo["html_url"],
        "icon": C.LANGUAGE_ICONS.get(lang, C.DEFAULT_ICON),
        "lang": lang,
        "desc": repo["description"] or "",
        "stack": " · ".join(stack) or lang,
        "pushed_at": repo.get("pushed_at"),
        "pushed_label": short_date(pushed, ref) if pushed else "",
        "active": active,
        "recent_commits": recent_commit_count(repo, ref, C.ACTIVE_DAYS),
    }


def projects(repos: list[dict], ref: datetime.datetime) -> list[dict]:
    """config.PROJECTS in their order, each enriched from GitHub where it has a repo there,
    then public repos config doesn't mention, newest first."""
    from_github = {r["name"]: github_save(r, ref) for r in shown_repos(repos)}
    saves = []
    for p in C.PROJECTS:
        merged = {**from_github.get(p["name"], {}), **p}
        merged.setdefault("active", False)
        merged.setdefault("pushed_label", "")
        merged.setdefault("recent_commits", 0)
        saves.append(merged)
    named = configured_names()
    extras = [save for name, save in from_github.items() if name not in named]
    extras.sort(key=lambda s: s.get("pushed_at") or "", reverse=True)
    for save in extras:
        used = [s["tint"] for s in saves]
        save["tint"] = min(C.TINTS, key=used.count)
        saves.append(save)
    return saves


def clean_commit(repo: dict) -> str:
    line = repo.get("last_commit") or repo.get("description") or "Updated repository"
    prefix = repo["name"].lower() + ":"
    if line.lower().startswith(prefix):
        line = line[len(prefix):].strip()
    return line


def now_entries(repos: list[dict], ref: datetime.datetime) -> list[dict]:
    """Rows for the "now" panel: config.NOW_PINNED, then the most recently pushed repos with
    their date, recent commit count and latest commit message."""
    recent = sorted((r for r in shown_repos(repos) if r.get("pushed_at")),
                    key=lambda r: r["pushed_at"], reverse=True)[:C.NOW_COUNT]
    rows: list[dict] = [
        {"title": title, "tag": tag, "line": line, "commits": 0, "date": tag}
        for title, tag, line in C.NOW_PINNED
    ]
    for repo in recent:
        pushed = parse_dt(repo["pushed_at"])
        date_s = short_date(pushed, ref)
        commits = recent_commit_count(repo, ref, C.ACTIVE_DAYS)
        tag = f"{commits} commits · {date_s}" if commits > 1 else date_s
        rows.append({
            "title": repo["name"],
            "tag": tag,
            "date": date_s,
            "commits": commits,
            "line": clean_commit(repo),
        })
    return rows or [{"title": "nothing yet", "tag": "", "date": "", "commits": 0, "line": "Nothing pushed lately."}]


def recent_activity(repos: list[dict], saves: list[dict], ref: datetime.datetime) -> list[dict]:
    """Commit counts per active repo over the recent window, ordered by commits desc."""
    tints = {s["name"]: s["tint"] for s in saves}
    items = []
    for repo in shown_repos(repos):
        count = recent_commit_count(repo, ref, C.ACTIVE_DAYS)
        if count > 0:
            items.append({
                "name": repo["name"],
                "commits": count,
                "tint": tints.get(repo["name"], CYAN),
                "pushed_at": repo.get("pushed_at") or "",
            })
    items.sort(key=lambda i: (i["commits"], i["pushed_at"]), reverse=True)
    return items


# ---------------------------------------------------------------- hero

def iso_grid(ox: float, oy: float, n: int, unit: float) -> str:
    """Subtle PS2-style isometric floor grid beneath the light towers."""
    dx, dy = unit * 0.866, unit * 0.5
    lines = []
    for i in range(n + 1):
        x1, y1 = ox + i * dx, oy + i * dy
        x2, y2 = ox + (i - n) * dx, oy + (i + n) * dy
        lines.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>')
        x3, y3 = ox - i * dx, oy + i * dy
        x4, y4 = ox + (n - i) * dx, oy + (n + i) * dy
        lines.append(f'<line x1="{x3:.1f}" y1="{y3:.1f}" x2="{x4:.1f}" y2="{y4:.1f}"/>')
    return f'<g stroke="{BLUE}" stroke-opacity=".13" stroke-width="1">{"".join(lines)}</g>'


def boot_orbs(cx: float, cy: float, rx: float, ry: float) -> str:
    """Delicate PS2 boot light-arcs and orbiting glow points behind the towers."""
    return (
        f'<g class="drift">'
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
        f'fill="none" stroke="{CYAN}" stroke-opacity=".22" stroke-width="1" '
        f'transform="rotate(-14 {cx:.1f} {cy:.1f})"/>'
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx * .72:.1f}" ry="{ry * .72:.1f}" '
        f'fill="none" stroke="{BLUE}" stroke-opacity=".26" stroke-width="1" '
        f'transform="rotate(16 {cx:.1f} {cy:.1f})"/>'
        f'<circle cx="{cx - rx * .62:.1f}" cy="{cy - ry * .52:.1f}" r="2.6" fill="{CYAN}" filter="url(#glow)"/>'
        f'<circle cx="{cx + rx * .56:.1f}" cy="{cy + ry * .38:.1f}" r="2.2" fill="#89bfff" filter="url(#glow)"/>'
        f'</g>'
    )


def towers(ox: float, oy: float, n: int, unit: float, seed: int, ceiling: float) -> str:
    rnd = random.Random(seed)
    a, b = unit * 0.27, unit * 0.16
    cells = sorted(((i, j) for i in range(n) for j in range(n)), key=lambda c: c[0] + c[1])
    out = []
    for i, j in cells:
        if rnd.random() < 0.40:
            continue
        bx, by = ox + (i - j) * unit * 0.866, oy + (i + j) * unit * 0.5
        middle = 1 - abs(i - j) / n
        h = min(by - ceiling, 12 + rnd.random() ** 2 * 92 + middle * 38)
        if h < 12:
            continue
        lx, rx, fy, ty = bx - a, bx + a, by + b, by - h
        grad = "tower" if rnd.random() < 0.5 else "tower2"
        delay = f"animation-delay:-{rnd.random() * 5:.2f}s"
        out.append(
            f'<g class="pulse" style="{delay}">'
            f"<polygon points='{lx},{by} {bx},{fy} {bx},{fy - h} {lx},{by - h}' fill='url(#{grad})'/>"
            f"<polygon points='{bx},{fy} {rx},{by} {rx},{by - h} {bx},{fy - h}' fill='url(#{grad})' opacity='.6'/>"
            f"<polygon points='{lx},{ty} {bx},{ty + b} {rx},{ty} {bx},{ty - b}' fill='#dff0ff' opacity='.88'/>"
            "</g>")
    return "".join(out)


def motes(x0: float, x1: float, y: float, count: int, seed: int) -> str:
    rnd = random.Random(seed)
    out = []
    for _ in range(count):
        x = x0 + rnd.random() * (x1 - x0)
        yy = y + rnd.random() * 40
        delay = rnd.random() * 9
        out.append(f'<g class="rise" style="animation-delay:-{delay:.2f}s">{cube(x, yy, 3.2 + rnd.random() * 2, CYAN, glow=False)}</g>')
    return "".join(out)


def status_pill(x: float, y: float, max_w: float, row: dict, tint: str, phone: bool) -> str:
    """Compact PS2 HUD pill showing the latest live repo push."""
    size = 12 if phone else 12.5
    h = 30 if phone else 32
    label = "ACTIVE"
    repo = row["title"]
    meta = f" · {row['date']}" if row.get("date") else ""
    prefix_w = 16 + 12 + width_of(label, 10.5) + 12 + width_of(repo, size) + 6 + width_of(meta, size)
    commit_room = max_w - prefix_w - 40
    commit_txt = (" — " + clip(row["line"], size, commit_room)) if commit_room > 80 and row.get("line") else ""
    pill_w = min(max_w, prefix_w + width_of(commit_txt, size) + 22)

    cx = x + 16
    cy = y + h / 2
    out = [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{pill_w:.1f}" height="{h}" rx="9" fill="url(#pill)" stroke="{tint}" stroke-opacity=".35"/>',
        f'<rect x="{x + 12:.1f}" y="{y:.1f}" width="{pill_w - 24:.1f}" height="1" fill="{tint}" opacity=".45"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{tint}" class="pulse" filter="url(#glow)"/>',
    ]
    tx = cx + 12
    out.append(t(tx, cy + 3.5, label, 10.5, "b", extra=f' style="fill:{tint}"'))
    tx += width_of(label, 10.5) + 12
    out.append(t(tx, cy + 4, repo, size, "b"))
    tx += width_of(repo, size) + 6
    if meta:
        out.append(t(tx, cy + 4, meta, size, "d"))
        tx += width_of(meta, size)
    if commit_txt:
        out.append(t(tx, cy + 4, commit_txt, size, "m"))
    return "".join(out)


def hero(rows: list[dict], tint_map: dict[str, str], width: int, phone: bool) -> str:
    h = 272 if phone else 252
    if phone:
        scene_x, unit, n = width - 74, 17, 6
        grid = iso_grid(scene_x, 96, n, unit)
        orbs = boot_orbs(scene_x, 140, 110, 48)
        field = towers(scene_x, 96, n, unit, 11, 34)
        name_size, x0 = 42, 22
    else:
        scene_x, unit, n = 805, 31, 8
        grid = iso_grid(scene_x, 54, n, unit)
        orbs = boot_orbs(scene_x, 124, 170, 62)
        field = towers(scene_x, 54, n, unit, 11, 14)
        name_size, x0 = 56, 40
    fog = f'<ellipse cx="{scene_x}" cy="{h * 0.58}" rx="{unit * n * 1.35}" ry="{h * 0.65}" fill="url(#fog)"/>'
    scene = f'<g opacity="{.42 if phone else 1}">{fog}{grid}{orbs}{field}{motes(scene_x - unit * n * .8, scene_x + unit * n * .8, h - 72, 10, 3)}</g>'

    logo_y = 64 if phone else 72
    name_y = logo_y + name_size * 0.35
    text_x = x0 + 52
    lines = [
        f'<g class="bob">{cube(x0 + 20, logo_y, 19, CYAN)}</g>',
        t(text_x, name_y, C.NAME, name_size, "b", extra=' filter="url(#glow)"'),
        t(text_x + width_of(C.NAME, name_size) + 14, name_y, "@" + C.USERNAME, 15, "d"),
    ]
    y = name_y + (42 if phone else 46)
    lines.append(t(x0, y, C.TAGLINE, 14.5 if phone else 15.5, "m"))
    y += 30 if phone else 32
    focus_size = 13.2 if phone else 15.5
    prompt = "› " + C.FOCUS
    lines.append(t(x0, y, prompt, focus_size, "c"))
    cursor_x = x0 + width_of(prompt, focus_size) + 4
    lines.append(f'<rect class="blink" x="{cursor_x:.1f}" y="{y - focus_size * 0.85:.1f}" width="8" height="{focus_size * 1.05:.1f}" fill="{CYAN}"/>')

    latest = rows[0]
    pill_max = (width - 2 * x0) if phone else 610
    lines.append(status_pill(x0, y + 20, pill_max, latest, tint_map.get(latest["title"], CYAN), phone))

    fade = f'<rect y="{h - 36}" width="{width}" height="36" fill="url(#fade)"/>'
    return svg(width, h, scene + fade + "".join(lines),
               f"{C.NAME} ({C.USERNAME}): {C.TAGLINE}. {C.FOCUS}. Latest: {latest['title']}.")


# ---------------------------------------------------------------- memory card

TILE_H, GAP = 222, 14


def save(x: float, y: float, p: dict, tile_w: float, phone: bool = False) -> str:
    tint = p["tint"]
    title_size = 13.2 if phone else 14
    out = [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{tile_w:.1f}" height="{TILE_H}" rx="12" fill="{tint}" fill-opacity=".055" stroke="{tint}" stroke-opacity=".32"/>',
        f'<rect x="{x + 16:.1f}" y="{y:.1f}" width="{tile_w - 32:.1f}" height="1" fill="{tint}" opacity=".55"/>',
        f'<g class="bob" style="animation-delay:-{(x % 4):.1f}s">{cube(x + 34, y + 40, 17, tint)}</g>',
        icon(x + 30, y + 46, p["icon"], 13, "#ffffff"),
        t(x + 64, y + 36, clip(p["name"], title_size, tile_w - 72), title_size, "b"),
        t(x + 64, y + 55, p["lang"], 12, extra=f' style="fill:{tint}"'),
    ]
    badge = p.get("pushed_label") or p.get("meta") or ""
    if badge:
        if p.get("active"):
            dot_x = x + tile_w - 14 - width_of(badge, 11) - 8
            out.append(f'<circle cx="{dot_x:.1f}" cy="{y + 51.5:.1f}" r="2.7" fill="{tint}" class="pulse" filter="url(#glow)"/>')
            out.append(t(x + tile_w - 14, y + 55, badge, 11, extra=' style="fill:#c8d6ff"', anchor="end"))
        else:
            out.append(t(x + tile_w - 14, y + 55, badge, 11, "d", "end"))

    yy = y + 88
    for line in wrap(p["desc"], 12.5, tile_w - 32)[:5]:
        out.append(t(x + 16, yy, line, 12.5, "m"))
        yy += 18
    out.append(f'<rect x="{x + 16:.1f}" y="{y + TILE_H - 38:.1f}" width="{tile_w - 32:.1f}" height="1" fill="{tint}" opacity=".25"/>')
    out.append(t(x + 16, y + TILE_H - 16, clip(p["stack"], 11.5, tile_w - 32), 11.5, "d"))
    return "".join(out)


def memory_card(saves: list[dict], phone: bool) -> str:
    cols, width = (2, 520) if phone else (4, 1000)
    rows = -(-len(saves) // cols)
    pw = width - 32
    tile_w = (pw - 40 - (cols - 1) * GAP) / cols
    ph = 62 + rows * TILE_H + (rows - 1) * GAP + 22
    active_n = sum(1 for s in saves if s.get("active"))
    note = f"slot 1 · {len(saves)} saves · {active_n} active" if active_n else f"slot 1 · {len(saves)} saves"
    body = [frame(16, 0, pw, ph, "memory card", note, C.ICON_CARD)]
    for k, p in enumerate(saves):
        r, c = divmod(k, cols)
        # A last row that isn't full is centred under the others.
        in_row = min(cols, len(saves) - r * cols)
        offset = (cols - in_row) * (tile_w + GAP) / 2
        body.append(save(36 + offset + c * (tile_w + GAP), 62 + r * (TILE_H + GAP), p, tile_w, phone))
    return svg(width, ph + 16, "".join(body), "Projects: " + ", ".join(p["name"] for p in saves))


# ---------------------------------------------------------------- now + stack

def activity_meter(x: float, y: float, w: float, items: list[dict]) -> tuple[str, float]:
    """PS2 memory-block bar showing commit share across recently active repos."""
    total = sum(i["commits"] for i in items)
    if total == 0:
        return "", y
    out = [
        f'<rect x="{x + 20:.1f}" y="{y:.1f}" width="{w - 40:.1f}" height="1" fill="url(#rule)" opacity=".55"/>',
        t(x + 20, y + 24, f"last {C.ACTIVE_DAYS} days", 11.5, "d"),
        t(x + w - 20, y + 24, f"{total} commits · {len(items)} repos", 11.5, "m", "end"),
    ]
    bar_x, bar_y, bar_w, bar_h, gap = x + 20, y + 34, w - 40, 10, 4
    avail = bar_w - gap * (len(items) - 1)
    # Give each active repo at least 10px so 1-commit repos stay visible.
    raw = [max(10.0, avail * i["commits"] / total) for i in items]
    scale = avail / sum(raw)
    widths = [r * scale for r in raw]
    cx = bar_x
    for item, seg_w in zip(items, widths):
        tint = item["tint"]
        out.append(f'<rect x="{cx:.1f}" y="{bar_y:.1f}" width="{seg_w:.1f}" height="{bar_h}" rx="3.5" fill="{tint}" fill-opacity=".82"/>')
        out.append(f'<rect x="{cx + 2:.1f}" y="{bar_y + 1:.1f}" width="{max(seg_w - 4, 2):.1f}" height="2" rx="1" fill="#ffffff" opacity=".32"/>')
        cx += seg_w + gap

    # Wrapping legend under the bar
    lx, ly = x + 20, bar_y + 27
    for item in items:
        label = f"{item['name']} {item['commits']}"
        item_w = 12 + width_of(label, 11.5) + 14
        if lx > x + 20 and lx + item_w > x + w - 16:
            lx = x + 20
            ly += 19
        out.append(f'<circle cx="{lx + 3.5:.1f}" cy="{ly - 3.5:.1f}" r="3.2" fill="{item["tint"]}"/>')
        out.append(t(lx + 11, ly, item["name"], 11.5, "m"))
        out.append(t(lx + 11 + width_of(item["name"] + " ", 11.5), ly, str(item["commits"]), 11.5, "d"))
        lx += item_w
    return "".join(out), ly + 8


def now_body(rows: list[dict], activity: list[dict], tint_map: dict[str, str],
             x: float, y: float, w: float) -> tuple[str, float]:
    out, yy, rail = [], y + 76, x + 30
    first = last = yy
    for k, row in enumerate(rows):
        tint = tint_map.get(row["title"], CYAN)
        if k == 0:
            dot = (f'<circle cx="{rail}" cy="{yy - 5}" r="8" fill="{tint}" opacity=".22" class="pulse"/>'
                   f'<circle cx="{rail}" cy="{yy - 5}" r="4.8" fill="{tint}" class="pulse" filter="url(#glow)"/>')
        else:
            dot = f'<circle cx="{rail}" cy="{yy - 5}" r="4" fill="{BG}" stroke="{tint}" stroke-width="1.6"/>'
        tag_w = width_of(row["tag"], 11.5) + 14
        title = clip(row["title"], 14, w - 68 - tag_w)
        out += [dot, t(x + 48, yy, title, 14, "b"), t(x + w - 20, yy, row["tag"], 11.5, "d", "end")]
        last = yy
        for part in wrap(row["line"], 12.5, w - 70)[:2]:
            yy += 18
            out.append(t(x + 48, yy, part, 12.5, "m"))
        yy += 32
    rail_line = f'<rect x="{rail - .5}" y="{first - 5}" width="1" height="{max(last - first, 0):.0f}" fill="{EDGE}"/>'
    body = rail_line + "".join(out)
    bottom = yy - 18
    if activity:
        meter, bottom = activity_meter(x, bottom + 2, w, activity)
        body += meter
    return body, bottom


def chips(x: float, y: float, w: float, items: list[tuple[str, int]], accent: str) -> tuple[str, float]:
    out, cx, cy = [], x, y
    for label, code in items:
        cwid = 36 + width_of(label, 12.5)
        if cx + cwid > x + w:
            cx, cy = x, cy + 34
        out.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cwid:.1f}" height="26" rx="7" fill="{BLUE}" fill-opacity=".1" stroke="{accent}" stroke-opacity=".35"/>')
        out.append(icon(cx + 10, cy + 18, code, 13, accent))
        out.append(t(cx + 28, cy + 17.5, label, 12.5))
        cx += cwid + 8
    return "".join(out), cy + 26


def stack_body(x: float, y: float, w: float) -> tuple[str, float]:
    out, yy = [], y + 72
    for group, items in C.STACK.items():
        accent = STACK_ACCENTS.get(group, CYAN)
        out.append(t(x + 20, yy, group, 12, "d"))
        markup, bottom = chips(x + 20, yy + 10, w - 40, items, accent)
        out.append(markup)
        yy = bottom + 26
    return "".join(out), yy - 26


NOW_HEAD = ("now", "recent activity", C.ICON_NOW)
STACK_HEAD = ("stack", "what I build with", C.ICON_STACK)
LABEL = "What I'm working on now, and the tools I use"


def desk_row(rows: list[dict], activity: list[dict], tint_map: dict[str, str], phone: bool) -> str:
    if phone:
        w = 488
        now, b1 = now_body(rows, activity, tint_map, 16, 0, w)
        h1 = b1 + 20
        stack, b2 = stack_body(16, h1 + 16, w)
        h2 = b2 + 22 - (h1 + 16)
        body = frame(16, 0, w, h1, *NOW_HEAD) + now + frame(16, h1 + 16, w, h2, *STACK_HEAD) + stack
        return svg(520, int(h1 + h2 + 32), body, LABEL)
    w = 476
    now, b1 = now_body(rows, activity, tint_map, 16, 0, w)
    stack, b2 = stack_body(16 + w + 16, 0, w)
    h = max(b1 + 20, b2 + 22)
    body = frame(16, 0, w, h, *NOW_HEAD) + now + frame(16 + w + 16, 0, w, h, *STACK_HEAD) + stack
    return svg(1000, int(h + 16), body, LABEL)


# ---------------------------------------------------------------- README

def readme(saves: list[dict], rows: list[dict], base: str) -> str:
    def pair(name: str, alt: str, href: str) -> str:
        return (f'<a href="{href}"><picture><source media="{WIDE}" srcset="{base}/{name}.svg" />'
                f'<img src="{base}/{name}-phone.svg" width="100%" align="top" alt="{alt}" /></picture></a>')

    def tech(p: dict) -> str:
        return p["stack"] if p["lang"] in p["stack"] else f"{p['lang']} · {p['stack']}"

    quick_links = " · ".join(f'<a href="{p["url"]}">{escape(p["name"])}</a>' for p in saves)
    projects_md = "\n".join(f"- [{p['name']}]({p['url']}): {p['desc']} ({tech(p)})" for p in saves)
    now_md = "\n".join(f"- **{r['title']}** ({r['tag']}): {r['line']}" for r in rows)
    stack_md = "\n".join(f"- {g.capitalize()}: {', '.join(n for n, _ in items)}" for g, items in C.STACK.items())
    return f"""<!-- Generated by scripts/build.py. Edit scripts/config.py, then run it. -->

<div align="center">
<p>
  {pair("hero", f"{C.NAME}: {C.TAGLINE}. {C.FOCUS}", PROFILE)}
  {pair("memory", "Projects on the memory card", f"{PROFILE}?tab=repositories")}
  {pair("desk", "What I'm working on now, and my stack", PROFILE)}
</p>
<p>
  <sub>{quick_links}</sub>
</p>
</div>

<details>
<summary>Text version, with links</summary>

**Projects**

{projects_md}

**Now**

{now_md}

**Stack**

{stack_md}

</details>

<div align="center">
  <sub>Drawn by <a href="{PROFILE}/{C.USERNAME}/tree/main/scripts">scripts/build.py</a></sub>
</div>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=RAW, help="URL or path the README loads the images from")
    parser.add_argument("--readme", type=Path, default=ROOT / "README.md")
    parser.add_argument("--offline", action="store_true", help="use scripts/repos.json, don't call GitHub")
    args = parser.parse_args()

    repos = load_repos(args.offline)
    ref = reference_time(repos, args.offline)
    saves = projects(repos, ref)
    rows = now_entries(repos, ref)
    activity = recent_activity(repos, saves, ref)
    tint_map = {s["name"]: s["tint"] for s in saves}

    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    files = {
        "hero.svg": hero(rows, tint_map, 1000, False),
        "hero-phone.svg": hero(rows, tint_map, 520, True),
        "memory.svg": memory_card(saves, False),
        "memory-phone.svg": memory_card(saves, True),
        "desk.svg": desk_row(rows, activity, tint_map, False),
        "desk-phone.svg": desk_row(rows, activity, tint_map, True),
    }
    for name, content in files.items():
        (out / name).write_text(content, encoding="utf-8", newline="\n")
    args.readme.write_text(readme(saves, rows, args.base), encoding="utf-8", newline="\n")
    print(f"wrote {len(files)} images to {out} and {args.readme} ({len(saves)} saves: "
          + ", ".join(p["name"] for p in saves) + ")")


if __name__ == "__main__":
    main()
