# Canvas-TUI

[![CI](https://github.com/kleinpanic/CanvasTui/actions/workflows/ci.yml/badge.svg)](https://github.com/kleinpanic/CanvasTui/actions/workflows/ci.yml)

A terminal UI ([Textual](https://textual.textualize.io/)) for your Canvas LMS to-do list: upcoming
assignments, announcements and syllabi, with attachment downloads, ICS export and a pomodoro timer.
Defaults to Virginia Tech's Canvas (`https://canvas.vt.edu`); point it at any Canvas host.

## Requirements

* Python 3.11+ (uses `tomllib`)
* Python deps from `requirements.txt`: `requests`, `urllib3`, `textual` (installed by `make setup`)
* Optional helpers:

  * `pdftotext` (Poppler) → syllabus PDF text preview
  * `notify-send` → desktop notification when a pomodoro ends
  * `xclip` or `wl-copy` → yank URL to clipboard
  * `xdg-open` → open files after download / native PDF viewer
  * `calcurse` → ICS import (`C` / `Ctrl+C`)

Example packages:

* Debian/Ubuntu: `sudo apt install poppler-utils libnotify-bin xclip xdg-utils calcurse`
* Arch: `sudo pacman -S poppler libnotify xclip xdg-utils calcurse`

## Install

```bash
# from repo root
make install
# venv at ~/.local/venv/canvas-tui, launcher at ~/.local/bin/canvas-tui
```

Run:

```bash
canvas-tui
# or run in-place (dev)
make run
```

Update: `make update` (same as `make install`).

Uninstall:

```bash
make uninstall
# venv is kept: ~/.local/venv/canvas-tui
```

Dev: `make lint` (ruff check + format check), `make fmt`, `make test` (pytest, fully offline).

## Configure

Set your Canvas host + token (the token is required; the app exits without it):

```bash
export CANVAS_BASE_URL="https://<your-canvas-host>"  # default: https://canvas.vt.edu
export CANVAS_TOKEN="...personal access token..."
```

The token is only sent to `CANVAS_BASE_URL` (same scheme, host and port). Links that point
anywhere else, e.g. attachment storage, are fetched without it.

Optional env vars (defaults shown):

```bash
export TZ="America/New_York"
export CANVAS_UA="canvas-tui/0.5 (textual)"
export HTTP_TIMEOUT=20
export HTTP_MAX_RETRIES=5
export HTTP_BACKOFF=0.4

# time window for planner items
export DAYS_AHEAD=7            # future days to fetch
export PAST_HOURS=72           # include recent past (if not submitted)

# announcements window
export ANN_PAST_DAYS=14
export ANN_FUTURE_DAYS=14

# UI/refresh
export REFRESH_COOLDOWN=2.0    # seconds
export AUTO_REFRESH_SEC=300    # 0 disables background refresh

# downloads + calendar
export DOWNLOAD_DIR=           # default: XDG_DOWNLOAD_DIR or ~/Downloads
export DEFAULT_BLOCK_MIN=60    # event duration before due
export EXPORT_DIR=~/.local/share/canvas-tui
export OPEN_AFTER_DL=0         # 1 to xdg-open after download
```

Config file (its values override the env vars above):

* `~/.config/canvas-tui/config.toml` (checked first) or `config.json`
* Keys: `days_ahead`, `past_hours`, `ann_past_days`, `ann_future_days`, `refresh_cooldown`,
  `auto_refresh_sec`, `download_dir`, `default_block_min`

**TOML example:**

```toml
days_ahead = 10
past_hours = 96
refresh_cooldown = 1.5
auto_refresh_sec = 180
download_dir = "/home/you/Downloads/Canvas"
default_block_min = 45
```

> State is saved at `~/.local/share/canvas-tui/state.json` (visibility flags, pomodoro end, cached
> items for a fast start). `~/.config/canvas-tui` and `~/.local/share/canvas-tui` are created
> `0700`; `state.json` and `canvas.ics` are written `0600`.

## What it does

* Fetches **Planner items** for `[now - PAST_HOURS, end of day now + DAYS_AHEAD]`; drops
  announcements, calendar events and planner notes, submitted items already past due, and missing
  items whose lock date has passed.
* Normalizes into rows: due, relative time, type, course, title, points, status.
* Quick/Full details, incl. assignment description, discussion body and attachments.
* **Announcements** for your active courses, `ANN_PAST_DAYS` back to `ANN_FUTURE_DAYS` ahead,
  newest first.
* **Syllabi**: course list → `syllabus_body` HTML; if absent, search course files for
  `syllab`/`syllabus`/`outline` (prefers PDF) → preview via `pdftotext` or open/download.
* **Downloads**: assignment attachments (or `/files/…download` links scraped from the item page);
  asks for the target dir, and asks you to type `YES` for 6+ files.
* **ICS export**: one event per item ending at the due time, starting `DEFAULT_BLOCK_MIN` earlier;
  optional import into `calcurse`.

## Keybindings (main view)

* `↑/↓` move  `Enter` open details  `d` quick preview
* `o` open in browser  `w` download attachments  `y` copy URL
* `c` export ICS  `C` / `Ctrl+C` export ICS and import via `calcurse -i`
* `g` open course page  `/` filter (press `/` again to clear)
* `x` cycle item: normal → dimmed → hidden  `H` toggle show hidden
* `r` refresh  `q` quit
* Pomodoro: `1` 30m, `2` 60m, `3` 120m, `P` custom minutes, `0` stop
* Views: `A` announcements, `S` syllabi

**Details screen**

* `Enter` open selected link in browser  `w` download links  `Backspace`/`Esc` back

**Announcements screen**

* `Enter` open details  `o` open in browser  `w` download  `Backspace`/`Esc` back

**Syllabi screen**

* `Enter` preview PDF/text or load syllabus HTML
* `w` save  `b` open in browser  `v` open PDF in native viewer  `Backspace`/`Esc` back

## Paths

* Launcher: `~/.local/bin/canvas-tui`
* App: `~/.local/share/canvas-tui/canvas-tui.py`
* Venv: `~/.local/venv/canvas-tui`
* State/ICS: `~/.local/share/canvas-tui/{state.json, canvas.ics}` (or `EXPORT_DIR`)
* Downloads: `<download dir>/Canvas/<course>/<item>/`

## Notes / Behavior

* Color coding: submitted=green, overdue=red, due within 8h orange, 12h yellow, 24h green,
  48h cyan, else white.
* Points cell shows `score/points (pct%)` for graded items once the submission is fetched.
* Clipboard copy requires `xclip` (X11) or `wl-copy` (Wayland).

## Troubleshooting

* **Blank / freeze feeling**: network calls are threaded; requests retry with backoff on 429/5xx.
  Increase `HTTP_TIMEOUT`, raise `AUTO_REFRESH_SEC`, or raise `REFRESH_COOLDOWN` if your Canvas is
  rate-limiting.
* **401 Unauthorized**: set `CANVAS_TOKEN` and correct `CANVAS_BASE_URL`.
* **Syllabus preview empty**: ensure `pdftotext` is installed, or press `b` to open in browser.
* **Clipboard copy fails**: install `xclip` or `wl-copy`.
* **Calcurse import issues**: check `calcurse -i ~/.local/share/canvas-tui/canvas.ics` output;
  adjust `DEFAULT_BLOCK_MIN`.

## Tokens

Create a **Canvas access token** in your Canvas profile settings. Export it via shell env
(`CANVAS_TOKEN`) before launching. The app only reads it from the environment, never from the
config file, so keep it out of the repo and out of `config.toml`.

## License

GPL-3.0. See [LICENSE](LICENSE).
