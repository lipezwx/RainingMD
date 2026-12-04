<p align="center">
  <img src="assets/logo.png" width="128" alt="Raining Md logo">
</p>

<h1 align="center">Raining Md</h1>

<p align="center"><b>A calm place to write Markdown.</b><br>
One quiet column of text. Live preview when you want it. Nothing else in the way.</p>

<p align="center">
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/installer.exe"><b>⬇ Download for Windows</b></a>
  &nbsp;·&nbsp; Free &nbsp;·&nbsp; Open source &nbsp;·&nbsp; No account &nbsp;·&nbsp; Works offline
</p>

<p align="center">
  <img src="docs/screenshots/split-dark.png" alt="Raining Md in split view, dark theme" width="860">
</p>

## Install in three clicks

1. **[Download `installer.exe`](https://github.com/lipezwx/RainingMD/releases/latest/download/installer.exe)** from the latest release.
2. Double-click it and choose **Install**.
3. Done. Raining Md opens, and you will find it in the Start menu and on your desktop.

No administrator password, no account, no settings to fill in. Setup installs for your user only, adds `.md` file support, and registers itself in *Windows Settings → Apps*, so removing it is just as easy.

Want to choose the folder or skip the desktop shortcut? Choose **Customize…** on the first screen.

<p align="center">
  <img src="docs/screenshots/setup-welcome.png" alt="Setup welcome screen with Install and Customize buttons" width="620">
</p>

## Why you will like it

| | |
|---|---|
| **Distraction-free** | One centred column, no toolbars piled on top of your words. `F11` hides everything but the page. |
| **Focus mode** | Only the paragraph you are writing stays lit. Everything else fades. |
| **Live preview** | Editor, split view or full page. Cycle with `Ctrl+Shift+P`. |
| **Dark and light** | A warm cream-on-ink palette. Switch with `Ctrl+Shift+T`; your choice is remembered. |
| **Share-ready** | Export a styled **HTML** page or a clean **PDF** on white paper. |
| **Smart writing** | Lists and quotes continue when you press Enter. Find, zoom, word count and reading time built in. |
| **Private** | Your files stay on your computer. Nothing is uploaded, ever. |
| **A warm welcome** | The name writes itself out by hand when the app opens. Click or press any key to skip; turn it off in the menu. |
| **Light and fast** | Opens instantly and stays smooth on long documents: the preview and word count wait for a pause in your typing. Drop a file on the window to open it. |

### Focus mode

<p align="center"><img src="docs/screenshots/focus-mode.png" alt="Focus mode dims every paragraph except the current one" width="760"></p>

### Light theme

<p align="center"><img src="docs/screenshots/split-light.png" alt="Split view in the light theme" width="760"></p>

## Keyboard shortcuts

| Action | Keys |
|---|---|
| New / Open / Save / Save as | `Ctrl+N` / `O` / `S` / `Shift+S` |
| Export HTML / PDF | `Ctrl+Shift+E` / `Ctrl+Shift+D` |
| Bold / Italic / Strikethrough | `Ctrl+B` / `I` / `Shift+X` |
| Heading (H1 → H3 → none) | `Ctrl+H` |
| Quote / List / Code / Link | `Ctrl+Shift+Q` / `L` / `C`, `Ctrl+K` |
| Find | `Ctrl+F` |
| Cycle preview (editor, split, page) | `Ctrl+Shift+P` |
| Focus mode | `Ctrl+Shift+F` |
| Light / dark | `Ctrl+Shift+T` |
| Text size | `Ctrl+=`, `Ctrl+-`, `Ctrl+0`, `Ctrl+wheel` |
| Distraction-free window | `F11` (`Esc` to leave) |

## Run from source

```bat
run.bat
```

Creates a virtual environment, installs the dependencies and starts the app. Needs 64-bit Python 3.13.
On macOS or Linux: `pip install -r requirements.txt && python main.py`.

## Build the installer yourself

```bat
build.bat
```

Produces `dist_installer\rainingmd-installer.exe`. Pushing a tag such as `v1.1.0` also builds it on GitHub
and attaches `installer.exe` to the release (see `.github/workflows/release.yml`).

The logo lives in `assets/logo.svg`. After editing it, run `python tools/make_icons.py` to regenerate the PNG and
Windows icon files, and `python tools/screenshots.py` to refresh the screenshots above.

## Built with

PySide6 (Qt 6) and Python-Markdown. The window, title bar and installer are drawn by the app itself, so everything
shares one look. Palette: ink `#0D1311` and cream `#F8EFCC`.

---

<p align="center">Made by the Raining Company. <i>Rain is just the sky taking notes.</i></p>
