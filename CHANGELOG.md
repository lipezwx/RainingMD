# Changelog

## 1.4.0

**The Nexus: your notes, connected**
- Link notes by typing `[[`: a list of your notes appears, pick one and keep writing. `[[Note|other words]]`, `[[Note#Heading]]` and ordinary links to `.md` files work too.
- **The Nexus** (`Ctrl+Shift+G`) shows every note in your folder as a drop, in 3D. The open note lands in the middle with the cat in it, and each ring around it is one link further away. Notes nothing links to yet are still falling as rain.
- Click a drop to look at it, press Enter to open it, Backspace to go back. Drag to turn the water, scroll to come closer. Start typing to find a note.
- Point at a note and it says how it is connected: links to this note, linked from it, both ways, or how many links away.
- Beside the water: which notes link here and what they say, what this note links to, and where its name is mentioned without a link.
- **Link mentions** turns the names a note already says into links, in one step you can undo.
- Linked names that do not exist yet are hollow drops. Open one to start writing it; nothing is saved until you save.
- A guide in three short steps plays at the first start, with drops you can try. It is also under **?** in the Nexus and *Help* in the menu.
- The cat follows your pointer, likes being stroked and falls asleep when you leave it alone. *Animations* off keeps it all still, and computers without a graphics card get the same picture drawn flat.
- `Ctrl+click` or `Ctrl+Enter` follows a link in the editor; links in the preview open the note.
- *Settings → Notes folder…* in the menu picks where your notes live. Until you choose, the Nexus shows the folder of the open file.

**A quieter top bar**
- The bar starts with Open, Save, Nexus and Preview. New, Outline and the light/dark switch are now hidden until you ask for them.
- Right-click a button, or open *Top bar buttons* in the menu, to choose which ones show. `Ctrl+Shift+B` hides them all.
- The menu is shorter: export, text size, settings and help each have a place of their own.

**Safer links**
- Links in a document only open notes and web pages. A link to any other file does nothing, so a downloaded note cannot start a program.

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
