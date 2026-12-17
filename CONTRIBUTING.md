# Contributing to Raining Md

Thanks for helping. Raining Md stays small on purpose, so the best contributions make writing calmer, faster or more reliable.

## Run it

```sh
python -m venv .venv && . .venv/bin/activate     # Windows: run.bat does all of this
pip install -r requirements.txt
python main.py
```

## Where things live

| Module | What it does |
|---|---|
| `rainingmd/theme.py` | The two-colour palette, contrast-checked text colours, shape tokens, fonts, stylesheets, the brand mark |
| `rainingmd/motion.py` | Fades, toasts and crossfades. Every effect is under 320 ms and can be switched off |
| `rainingmd/chrome.py` | Frameless rounded window, title bar, icon buttons, dialogs, the floating dock |
| `rainingmd/editor.py` | Syntax colouring, smart lists, focus mode, outline, find bar |
| `rainingmd/render.py` | Markdown to a page on a background thread (converted section by section), HTML and PDF export |
| `rainingmd/radio.py` | Lofi and video game music: picking with yt-dlp, playing with Qt Multimedia, the dock buttons and player card |
| `rainingmd/session.py` | Preferences, recent files, reading positions, crash-safe drafts |
| `rainingmd/welcome.py` | The start-up animation |
| `rainingmd/window.py` | The main window that ties it all together |
| `installer.py` | The Windows installer, drawn in the same style |
| `packaging/` | Linux and macOS build scripts, Qt pruning, AppStream metadata |
| `tools/bench.py` | Times start-up, typing, word count and split view, to compare a branch with `main` |

## Before you open a pull request

```sh
pip install pytest ruff
ruff check .
QT_QPA_PLATFORM=offscreen pytest -q
QT_QPA_PLATFORM=offscreen python tools/bench.py   # if you touched the editor, the window or rendering
```

Design rules that keep the app feeling like itself:

- **Two colours only.** Every colour is a mix of ink `#0D1311` and cream `#F8EFCC` (see `Theme`). Small text uses `subtle`, which is mixed to pass WCAG AA (4.5:1) on both the page and the dock.
- **Paint from the active theme.** Widgets read `active()` when they paint; switching themes is `use_theme()` plus a repaint.
- **One source per command.** Writing tools live in `FORMATS` (window.py): the dock button, shortcut and tooltip all come from that row.
- **Nothing on the GUI thread that grows with the document**, unless it is debounced.
- **Nothing heavy at start-up.** Markdown, yt-dlp and Qt Multimedia load on first use; a test keeps it that way.
- **Motion is quiet.** Ease out, under a third of a second, and respect `motion.REDUCED`.
- **No accounts. Online only on request.** Files stay on the writer's computer; the radio is the only code that touches the network, and only after a press.

If you change the logo, edit `assets/logo.svg` and run `python tools/make_icons.py` and `python tools/make_brand.py`.

## Good first issues

Look for the `good first issue` label. Spell checking, more export themes and translations are all welcome.
