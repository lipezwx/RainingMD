# Changelog

## 1.4.0

**Music to write to**
- Two new buttons in the dock. **Lofi** picks a long lofi mix from YouTube; **VGM** picks a random mix from the [sloppyboy radio](https://www.youtube.com/@sloppyboyradio) channel. Each press picks something new and skips the last dozen played.
- It plays inside the app. While a station plays, its button shows a small level meter; press it again for the player: pause, another track, volume (it follows the ear, not the amplitude) and *Open on YouTube*.
- `Ctrl+Shift+M` and the keyboard's media keys pause and resume; the menu has a *Music* section too.
- In-app playback needs Deno or Node.js on the computer (YouTube's streams need a JavaScript engine). Without one, or if a stream won't play, the picked track opens on YouTube in the browser instead.
- Nothing about music loads at start-up: yt-dlp and Qt Multimedia are imported on the first press, and station lists are kept for six hours so later presses start faster.

**The dock, everywhere**
- The writing tools now float as a pill at the bottom of the page in every window size, not only when maximised. (*Preferences → Floating toolbar* docks them as a strip again.)
- In narrow windows the dock drops the least-used tools first (reading time, then code and link, then strike and quote) instead of being cut off. Every tool keeps its shortcut and stays in the menu.
- While you type, the dock fades back to the edge of your attention; move the mouse and it returns (*Preferences → Fade toolbar while typing*).

**More consistent**
- Small interface text (word count, *Edited*, hints) now meets WCAG AA contrast (4.5:1) in both themes; it measured 3.0:1 on the light dock before.
- One corner system: windows, menus and dialogs share a radius, and rows inside them stay concentric. Buttons in the dock are pill-shaped, matching the pill they sit in.
- The menu is grouped: files, *Music*, *View* and *Preferences* submenus, then support and about. *About* now has a *Support Raining Md* button (pay what you want).
- Long toasts (track titles) end in an ellipsis instead of overflowing.

**Faster**
Measured with the new `tools/bench.py` on a 230 kB document, against 1.3.0 on the same machine (medians):
- Split view: the render thread's work after an edit is 63% shorter, because Markdown is now converted section by section and unchanged sections are reused (after a one-section edit, conversion takes about 5 ms instead of 290 to 360 ms).
- Bold, italic and the other wrap commands no longer copy the whole document to look at the characters around a selection (74% faster).
- Word count: 21% faster.
- Start-up, typing and theme switches are unchanged.

**Under the hood**
- Painted widgets read one active theme instead of having it pushed into each of them.
- Writing commands come from one table, so dock buttons, shortcuts and tooltips cannot disagree.
- Frameless-window resizing (all systems) and the Windows hit test share one edge table.
- Exports moved to `render.py`; preferences have typed helpers; dead preview code removed.
- Builds keep exactly the Qt libraries the audio plugin links (Qt Quick, QML core, Network, OpenGL) and still prune the rest. The Linux app bundle grows by about 56 MB unpacked (about 29 MB in the download), almost all of it FFmpeg, Qt Quick and QML.
- The Flatpak gains network and PulseAudio permissions, used only by the radio.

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
- Linux: available as a Flatpak (Flathub) and on the AUR (`raining-md`).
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
