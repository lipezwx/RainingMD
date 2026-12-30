<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/brand/banner-light.png">
    <img src="docs/brand/banner-dark.png" alt="Raining Md: a calm place to write Markdown" width="860">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/lipezwx/RainingMD/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/lipezwx/RainingMD?color=0D1311&labelColor=F8EFCC&style=flat-square"></a>
  <a href="https://github.com/lipezwx/RainingMD/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/lipezwx/RainingMD/total?color=0D1311&labelColor=F8EFCC&style=flat-square"></a>
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-0D1311?labelColor=F8EFCC&style=flat-square"></a>
  <img alt="Windows, macOS, Linux" src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-0D1311?labelColor=F8EFCC&style=flat-square">
</p>

<p align="center"><b>One quiet column of text. A live preview when you want it. Nothing else in the way.</b><br>
A native, lightweight Markdown editor: no browser engine inside, no account, no subscription.</p>

<p align="center">
  <b>Download for</b>
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-windows-x64.exe"><b>Windows</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-arm64.dmg"><b>macOS (Apple Silicon)</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-x64.dmg"><b>macOS (Intel)</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.deb"><b>Linux .deb</b></a> ·
  <a href="https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.tar.gz"><b>Linux .tar.gz</b></a>
  <br><sub>Free to download. Pay what you want if it helps you write.</sub>
</p>

<p align="center">
  <img src="docs/screenshots/split-dark.png" alt="Raining Md in split view, dark theme" width="860">
</p>

## Why Raining Md

Most Markdown editors either ship a whole web browser (Electron), live on one operating system, or ask for a licence key.
Raining Md is a small native Qt app that runs the same on Windows, macOS and Linux and gets out of your way.

| | |
|---|---|
| **Focus mode** | Only the paragraph you are writing stays lit; the page keeps your line in the middle of the screen. |
| **Live preview** | Editor, split view or full page (`Ctrl+Shift+P`). The page is built on a background thread, so typing never waits for it. |
| **The Nexus** | Type `[[` to link notes, then press `Ctrl+Shift+G` to see how they all connect, in 3D. [More below](#the-nexus). |
| **Only the buttons you use** | Right-click a button at the top to choose which ones stay, or press `Ctrl+Shift+B` to hide them all. |
| **Highlight** | Wrap words in `==` (or press `Ctrl+Shift+H`) to mark them in a warm honey colour, in the editor, preview and exports. |
| **Room to write** | Maximise the window and the writing tools float as a small bar at the bottom, out of the way of your text. |
| **Outline** | `Ctrl+Shift+O` lists your headings. Pick one to jump there. |
| **Never lose a sentence** | Unsaved writing is copied to disk a moment after you stop typing and comes back after a crash or power cut. |
| **Picks up where you left off** | Reopens your last file at the paragraph you were on. Recent files are one click away. |
| **Smart writing** | Lists, numbers, tasks and quotes continue when you press Enter. Drop an image to insert it. |
| **Share-ready** | Export a styled **HTML** page or a clean **PDF** on white paper. |
| **Dark and light** | A warm cream-on-ink palette that dissolves between themes (`Ctrl+Shift+T`). |
| **Set in good type** | You write in iA Writer Quattro and read the preview in Literata; the interface uses Inter. All bundled, so it looks the same everywhere. |
| **Plain files** | Notes and links are ordinary Markdown in your own folder. `[[links]]` read the same in Obsidian. |
| **Private** | Works offline. No account, no telemetry, nothing uploaded. Ever. |

<p align="center"><img src="docs/screenshots/focus-mode.png" alt="Focus mode dims every paragraph except the current one" width="760"></p>

<p align="center"><img src="docs/screenshots/floating-bar.png" alt="Maximised window with the writing tools floating at the bottom" width="860"></p>

## The Nexus

<p align="center"><img src="docs/screenshots/nexus.webp" alt="The Nexus: the open note drops into the middle with a cat in it, linked notes stand on rings around it, and clicking one brings it to the middle" width="800"></p>

Most graph views shake your notes into a web and leave you to untangle it. In the Nexus, **distance means something**: the note you are in has just landed, and every ring is one link further away. The same notes always land in the same places, so you learn where things are.

| You see | It means |
|---|---|
| The drop with the cat | The note you are looking at |
| A ring | One more link away from it |
| A line | A link. Point at a note and it tells you which way: *links to this note*, *linked from this note*, *linked both ways* |
| Dots | A note that says another one's name without linking it. **Link mentions** joins them in one step |
| A hollow drop | A name you linked but have not written yet. Open it to start |
| Drops up in the rain | Notes no link reaches from here. They are still falling |

**Link as you write.** Type `[[` and pick a note. `[[Note|other words]]`, `[[Note#Heading]]` and plain `[links](note.md)` count too. `Ctrl+click` follows one.

**Look around without leaving.** Click a drop to bring it to the middle, `Backspace` to go back, `Enter` to open it, or just type to find a note. Drag to turn the water, scroll to come closer, press `0` to straighten it again. The side page lists what links here, with the sentence that does it. And yes, you can stroke the cat.

**Three steps to learn it.** The first time you start Raining Md, a short guide shows how it works with real drops you can play with. See it again from the **?** in the Nexus or *Help* in the menu.

<p align="center"><img src="docs/screenshots/guide.png" alt="The three steps of the guide: link your notes as you write, see how they connect, click a drop to go there" width="860"></p>

It reads the folder of the open file. To use one folder for everything, choose *Settings → Notes folder…* in the menu. Nothing is added to your files or your folder. The scene is drawn by your graphics card; on a computer without one, the same picture is drawn flat.

<p align="center"><img src="docs/screenshots/note-picker.png" alt="Typing two square brackets opens a list of notes to link to" width="760"></p>

<p align="center"><img src="docs/screenshots/nexus-light.png" alt="The Nexus in the light theme with one note's connections lit" width="760"></p>

## A quieter top bar

Raining Md starts with four buttons and the menu. Right-click any of them, or open *Top bar buttons* in the menu, and tick the ones you want: New, Open, Save, Nexus, Outline, Preview, Light or dark. `Ctrl+Shift+B` hides them all and brings them back. Whatever you hide stays in the menu and on its shortcut.

<p align="center"><img src="docs/screenshots/top-bar.png" alt="Choosing which buttons the top bar shows" width="700"></p>

## How it compares

| | Raining Md | MarkText | Typora | ghostwriter | Apostrophe |
|---|---|---|---|---|---|
| Windows · macOS · Linux | ✓ ✓ ✓ | ✓ ✓ ✓ | ✓ ✓ ✓ | Windows and Linux (macOS unofficial) | Linux only |
| Engine | Native Qt | Electron | Web engine (Electron on Windows/Linux) | Native Qt | GTK + WebKit |
| Price | Free / pay what you want | Free | $14.99 licence | Free | Free |
| Focus mode | ✓ | ✓ | ✓ | ✓ | ✓ |
| Licence | MIT | MIT | Proprietary | GPL-3.0 | GPL-3.0 |

Details and sources: [docs/market-analysis.md](docs/market-analysis.md).

## Install

### Windows, in three clicks

1. **[Download `rainingmd-installer-windows-x64.exe`](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-windows-x64.exe)**.
2. Double-click it and choose **Install**.
3. Done. Raining Md opens, and you will find it in the Start menu and on your desktop.

No administrator password and no settings to fill in. Setup installs for your user only, adds `.md` file support and registers itself in *Windows Settings → Apps*, so removing it is just as easy. Choose **Customize…** to pick the folder or skip the desktop shortcut.

### macOS (11 Big Sur or later)

1. Download the disk image for your Mac: **[Apple Silicon](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-arm64.dmg)** or **[Intel](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-macos-x64.dmg)**.
2. Open it and drag **Raining Md** onto **Applications**.
3. The first time only: right-click Raining Md in Applications and choose **Open**, then **Open** again (on macOS 15 and later: *System Settings → Privacy & Security → Open Anyway*). The app is not yet notarised by Apple, so macOS asks once.

### Linux

**Flatpak (any distribution):** download **[the .flatpak](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.flatpak)** and run `flatpak install --user rainingmd-installer-linux-x64.flatpak`. Flathub listing coming soon.

**Arch, Manjaro, EndeavourOS:** `yay -S raining-md` (AUR).

**Debian, Ubuntu, Mint, Pop!_OS, elementary:** download **[the .deb](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.deb)** and open it, or run `sudo apt install ./rainingmd-installer-linux-x64.deb`.

**Any other distribution:** download **[the .tar.gz](https://github.com/lipezwx/RainingMD/releases/latest/download/rainingmd-installer-linux-x64.tar.gz)**, then

```sh
tar xzf rainingmd-installer-linux-x64.tar.gz
./rainingmd-installer-linux-x64/install.sh            # add --default to open .md files with it
```

It installs for your user only (no `sudo`), adds a menu entry and a `raining-md` command. Remove it with `~/.local/share/raining-md/uninstall.sh --uninstall`. On X11 it needs `libxcb-cursor0` (Debian/Ubuntu) or `xcb-util-cursor` (Arch, Fedora).

## Keyboard shortcuts

| Action | Keys |
|---|---|
| New / Open / Save / Save as | `Ctrl+N` / `O` / `S` / `Shift+S` |
| Export HTML / PDF | `Ctrl+Shift+E` / `Ctrl+Shift+D` |
| Bold / Italic / Strikethrough | `Ctrl+B` / `I` / `Shift+X` |
| Heading (H1 → H3 → none) | `Ctrl+H` |
| Quote / List / Code / Link | `Ctrl+Shift+Q` / `L` / `C`, `Ctrl+K` |
| Link to a note | `[[` or `Ctrl+Shift+K` |
| Follow a link | `Ctrl+click` or `Ctrl+Enter` |
| The Nexus | `Ctrl+Shift+G` |
| Highlight | `Ctrl+Shift+H` |
| Find | `Ctrl+F` |
| Outline | `Ctrl+Shift+O` |
| Cycle preview (editor, split, page) | `Ctrl+Shift+P` |
| Focus mode | `Ctrl+Shift+F` |
| Light / dark | `Ctrl+Shift+T` |
| Hide or show the top bar buttons | `Ctrl+Shift+B` |
| Text size | `Ctrl+=`, `Ctrl+-`, `Ctrl+0`, `Ctrl+wheel` |
| Distraction-free window | `F11` (`Esc` to leave) |

On macOS, `Ctrl` is `⌘`.

## Light theme

<p align="center"><img src="docs/screenshots/split-light.png" alt="Split view in the light theme" width="760"></p>

## Run from source

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python main.py
```

On Windows, `run.bat` does all of this. Needs Python 3.11 or newer (3.13 for the release builds).

## Build the installers

| System | Command | Output in `dist_installer/` |
|---|---|---|
| Windows | `build.bat` | `rainingmd-installer.exe` |
| macOS | `packaging/macos/build.sh` | `rainingmd-installer-macos-<arch>.dmg` |
| Linux | `packaging/linux/build.sh` | `rainingmd-installer-linux-<arch>.deb` and `.tar.gz` |

`packaging/prune.py` strips the parts of Qt the app never loads (Qt Quick, QML, PDF, networking, software OpenGL). Pushing a tag such as `v1.4.0` builds everything on GitHub and attaches it to one release; the `releases/latest/download/...` links above always point to the newest build.

## Contributing

Bug reports, ideas and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md): it maps the code in two minutes and lists the checks to run.

## Brand

The mark is a raindrop with a cat inside: rain and cat, the two halves of the Raining Company. Source files, rules and the brief are in [`assets/brand`](assets/brand). Palette: ink `#0D1311` and cream `#F8EFCC`.

## Built with

PySide6 (Qt 6) and Python-Markdown. The window, title bar and installer are drawn by the app itself, so they look the same everywhere. Bundled fonts, all under the SIL Open Font License (see `assets/fonts`): [Inter](https://github.com/rsms/inter), [Literata](https://github.com/googlefonts/literata), [iA Writer Quattro and Mono](https://github.com/iaolo/iA-Fonts) and [Dancing Script](https://github.com/googlefonts/DancingScript). Icons: [Lucide](https://lucide.dev) (ISC licence, `assets/icons`), plus our own for the Nexus. Raining Md is released under the [MIT licence](LICENSE).

---

<p align="center"><img src="assets/logo.png" width="40" alt=""><br>Made by the Raining Company. <i>Rain is just the sky taking notes.</i></p>
