<p align="center">
  <img src="assets/logo.png" width="128" alt="Raining Md logo">
</p>

<h1 align="center">Raining Md</h1>

<p align="center"><b>A calm place to write Markdown.</b><br>
One quiet column of text. Live preview when you want it. Nothing else in the way.</p>

<p align="center">
  <b>⬇ Download for</b>
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-windows-x64.exe"><b>Windows</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-arm64.dmg"><b>macOS (Apple Silicon)</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-x64.dmg"><b>macOS (Intel)</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.deb"><b>Linux .deb</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.tar.gz"><b>Linux .tar.gz</b></a>
  <br>Free &nbsp;·&nbsp; Open source &nbsp;·&nbsp; No account &nbsp;·&nbsp; Works offline
</p>

<p align="center">
  <img src="docs/screenshots/split-dark.png" alt="Raining Md in split view, dark theme" width="860">
</p>

## Install

### Windows, in three clicks

1. **[Download `rainingmd-installer-windows-x64.exe`](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-windows-x64.exe)** from the latest release.
2. Double-click it and choose **Install**.
3. Done. Raining Md opens, and you will find it in the Start menu and on your desktop.

No administrator password, no account, no settings to fill in. Setup installs for your user only, adds `.md` file support, and registers itself in *Windows Settings → Apps*, so removing it is just as easy.

Want to choose the folder or skip the desktop shortcut? Choose **Customize…** on the first screen.

<p align="center">
  <img src="docs/screenshots/setup-welcome.png" alt="Setup welcome screen with Install and Customize buttons" width="620">
</p>

### macOS (11 Big Sur or later)

1. Download the disk image for your Mac: **[Apple Silicon (M1 and newer)](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-arm64.dmg)** or **[Intel](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-x64.dmg)**.
2. Open it and drag **Raining Md** onto **Applications**.
3. The first time only: right-click Raining Md in Applications and choose **Open**, then **Open** again.
   The app is not yet notarised by Apple, so macOS asks once. On macOS 15 and later, use
   *System Settings → Privacy & Security → Open Anyway* instead.

Raining Md appears in *Open With* for `.md` files in Finder.

### Linux

**Debian, Ubuntu, Mint, Pop!_OS, elementary:** download **[`rainingmd-installer-linux-x64.deb`](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.deb)** and open it,
or run `sudo apt install ./rainingmd-installer-linux-x64.deb`.

**Any other distribution (Arch, Fedora, openSUSE…):** download **[`rainingmd-installer-linux-x64.tar.gz`](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.tar.gz)**, then

```sh
tar xzf rainingmd-installer-linux-x64.tar.gz
./rainingmd-installer-linux-x64/install.sh            # add --default to open .md files with it
```

It installs for your user only (no `sudo`), adds a menu entry and a `raining-md` command.
Remove it with `~/.local/share/raining-md/uninstall.sh --uninstall`.
Needs the `xcb-cursor` library on X11 (`libxcb-cursor0` on Debian/Ubuntu, `xcb-util-cursor` on Arch and Fedora).
Wayland and X11 both work; rounded corners are anti-aliased when a compositor is running.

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
On macOS or Linux: `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && python main.py`.

## Build the installers yourself

| System | Command | Output in `dist_installer/` |
|---|---|---|
| Windows | `build.bat` | `rainingmd-installer.exe` |
| macOS | `packaging/macos/build.sh` | `rainingmd-installer-macos-<arch>.dmg` |
| Linux | `packaging/linux/build.sh` | `rainingmd-installer-linux-<arch>.deb` and `.tar.gz` |

Each script makes its own virtual environment. `packaging/prune.py` strips the parts of Qt the app never loads
(Qt Quick, QML, PDF, embedded-display backends), which roughly halves the download.

Pushing a tag such as `v1.2.0` builds all of them on GitHub and attaches them to one release
(see `.github/workflows/release.yml`). The file names stay the same from release to release, so the
`releases/latest/download/...` links above and on the website always point to the newest build.

The logo lives in `assets/logo.svg`. After editing it, run `python tools/make_icons.py` to regenerate the PNG and
Windows and macOS icon files, and `python tools/screenshots.py` to refresh the screenshots above.

## Built with

PySide6 (Qt 6) and Python-Markdown. The window, title bar and installer are drawn by the app itself, so everything
shares one look on Windows, macOS and Linux. Palette: ink `#0D1311` and cream `#F8EFCC`. Bundled fonts:
[Barlow Semi Condensed](https://github.com/jpt/barlow) and [Dancing Script](https://github.com/googlefonts/DancingScript),
both under the SIL Open Font License (see `assets/fonts`).

---

<p align="center">Made by the Raining Company. <i>Rain is just the sky taking notes.</i></p>
