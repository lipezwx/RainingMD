# Changelog

## 1.3.1

- Windows: Setup and the uninstaller can run unattended (`--silent`), so winget and IT scripts can use them.
- Windows: uninstalling now deletes the program folder too. It used to stay behind.
- Setup: the app's name in the side panel is no longer cut off at the bottom.
- macOS (Intel): the disk image is up to date again. The one attached to 1.3.0 was still version 1.1.0.
- Linux: the Flatpak is back on the release page.
- Every release now also builds a Microsoft Store package and a snap. How to publish them: `docs/stores.md`.

## 1.3.0

**A calmer, clearer look**
- New type: you write in iA Writer Quattro, the preview reads in Literata, and the interface uses Inter. All bundled.
- New icons (Lucide) and softer buttons: a gentle wash on hover instead of a solid block.
- A simpler title bar: files on the left, the app mark and document name centred, view, theme and menu on the right. "Edited" appears next to the name when there are unsaved changes.
- The bottom bar is grouped (text style, blocks, highlight and focus) and shows just words and reading time; characters and cursor position are in its tooltip.
- Rounder window corners, and rounded corners now also work inside the Flatpak and other sandboxes.
- The raindrop is centred in the app icon and in the title bar.

**New**
- **Floating bar**: when the window is maximised, the writing tools float as a pill at the bottom of the page.
- **Highlight**: `==text==` (or `Ctrl+Shift+H`) marks text in a honey colour, in the editor, preview, HTML and PDF.
- Selected text gets a soft wash instead of inverting colours.

## 1.2.1
- Linux: packaged as a Flatpak, and a PKGBUILD for Arch.
- Linux: the desktop entry and icon are now named `io.github.lipezwx.RainingMD`, so docks and software centres match the window to its icon. The .tar.gz installer cleans up the old names on update.

## 1.2.0

**A new look**
- New icon: a raindrop with a cat inside. Simpler, and it stays readable at 16 px.
- The title bar draws the mark as a vector in the theme colour; the welcome screen lets it fall into place.
- Brand kit in `assets/brand` and `docs/brand`: mark, wordmark, README banners, social preview image.

**Calmer to use**
- Toasts confirm saves, exports, view and theme changes.
- The light/dark switch dissolves instead of flashing; split view slides in; the find bar slides up.
- Buttons ease their highlight in and out.
- *Animations* can be turned off in the menu (or with `RAINING_MD_REDUCED_MOTION=1`).

**New features**
- **Outline** (`Ctrl+Shift+O`): jump to any heading.
- **Open recent** in the menu, and the last file reopens where you left off.
- **Crash-safe drafts**: unsaved writing is copied to disk 1.5 s after you stop typing and recovered on the next start.
- Dropping an image inserts a Markdown image link (relative to your document).
- Images with relative paths now show in the preview.

**Faster and smaller**
- The preview page is built on the render thread, and old pages are torn down there too: 30 to 40% less input lag in split view on long documents.
- Builds strip unused Qt networking, software OpenGL and stray Python packages, compile with `--optimize 2`, strip Linux binaries, and pack the Windows payload with LZMA.

**Project**
- Code split from one 2,200-line file into the `rainingmd` package.
- MIT licence, tests, CI checks, contributing guide, issue templates, AppStream metadata for Linux software centres.

## 1.1.0
- Installers for Windows, macOS (Apple Silicon and Intel) and Linux (.deb, .tar.gz), built by GitHub Actions.
