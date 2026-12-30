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
| `rainingmd/theme.py` | The two-colour palette, fonts, stylesheets, the brand mark as a vector path |
| `rainingmd/motion.py` | Fades, toasts and crossfades. Every effect is under 320 ms and can be switched off |
| `rainingmd/chrome.py` | Frameless rounded window, title bar, icon buttons, dialogs |
| `rainingmd/editor.py` | Syntax colouring, smart lists, focus mode, find bar |
| `rainingmd/links.py` | Reads a folder of notes and works out what connects. No Qt, so it is easy to test |
| `rainingmd/nexus.py` | The Nexus: lays those connections out as rings, names them, and draws them flat where there is no 3D |
| `rainingmd/scene.py` | The same picture in 3D: the camera, the cat, the drops, the water. Off-screen OpenGL, handed over as an image |
| `rainingmd/guide.py` | The three steps shown at the first start |
| `rainingmd/render.py` | Markdown to a laid-out page, built on a background thread |
| `rainingmd/session.py` | Recent files, reading positions, crash-safe drafts |
| `rainingmd/welcome.py` | The start-up animation |
| `rainingmd/window.py` | The main window that ties it all together |
| `installer.py` | The Windows installer, drawn in the same style |
| `packaging/` | Linux and macOS build scripts, Qt pruning, AppStream metadata |

## Before you open a pull request

```sh
pip install pytest ruff
ruff check .
QT_QPA_PLATFORM=offscreen pytest -q
```

Two switches help with the Nexus: `RAINING_MD_FLAT=1` draws it flat, and `RAINING_MD_3D=1` keeps it moving on a machine without a graphics card. `python tools/screenshots.py` retakes the pictures in the README.

Design rules that keep the app feeling like itself:

- **Two colours only.** Every colour is a mix of ink `#0D1311` and cream `#F8EFCC` (see `Theme`).
- **Nothing on the GUI thread that grows with the document**, unless it is debounced.
- **Motion is quiet.** Ease out, under a third of a second, and respect `motion.REDUCED`. The Nexus is the one place that keeps moving; it rests when you look at another window, and when there is no graphics card.
- **The top bar stays short.** A new button starts hidden (`TitleBar.BUTTONS`) and is always in the menu too.
- **No accounts, no network.** Files stay on the writer's computer.

If you change the logo, edit `assets/logo.svg` and run `python tools/make_icons.py` and `python tools/make_brand.py`.

## Good first issues

Look for the `good first issue` label. Spell checking, more export themes and translations are all welcome.
