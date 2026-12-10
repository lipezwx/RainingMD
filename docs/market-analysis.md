# Open-source Markdown editors: where Raining Md fits

*December 2026. Figures are public numbers at the dates shown; stars change daily.*

## The field

| Editor | Stars | Stack | Platforms | Latest release | Positioning |
|---|---|---|---|---|---|
| MarkText | ~58.8k (Jul 2026) | Electron, TypeScript, MIT | Win, macOS, Linux | 0.19.0, May 2026, after about four years without a release | Typora-style live (WYSIWYG) editing |
| Zettlr | ~13.3k (Jul 2026) | Electron, TypeScript, GPL-3.0 | Win, macOS, Linux | 4.8.0, Sep 2026 | Academic writing: citations, Pandoc, Zettelkasten |
| Yank Note | ~6.6k (May 2026) | Desktop / local web | Win, macOS, Linux | 3.90.0, May 2026 | Power-user workbench: encryption, slides, code |
| ghostwriter (KDE) | ~5.0k | Qt / C++, GPL-3.0 | Win, Linux (macOS unofficial) | ships with KDE Gear (26.04.x) | Distraction-free writing, focus mode, themes |
| MarkFlowy | ~2.3k (May 2026) | Tauri + ProseMirror | Win, macOS, Linux | 0.80.1, May 2026 | AI-first editor |
| Apostrophe (GNOME) | n/a (GNOME GitLab) | GTK, GPL-3.0 | Linux only | 3.5, Oct 2026; ~115k Flathub installs, 36 MiB download, ~160 MiB installed | Distraction-free, dark/light/sepia |
| Typora | closed source | Web engine | Win, macOS, Linux | 1.13.x, 2026 | The reference live editor; $14.99 one-time, 3 devices, 15-day trial |
| **Raining Md** | new | **Native Qt (PySide6), MIT** | **Win, macOS, Linux** | **1.2.0** | **Calm, distraction-free, native, free / pay what you want** |

Sources: Star History (MarkText, Zettlr, and the May 2026 standalone-editor roundup), KDE / GitHub (ghostwriter), apps.gnome.org and Flathub (Apostrophe), Typora store pages via price trackers, Wikipedia (Zettlr 4.8.0).

## What the numbers say

1. **Stars follow reputation, not activity.** MarkText kept gaining stars through four silent years and only shipped again in May 2026. A clear "default recommendation" story compounds; being maintained is not enough by itself.
2. **Fit beats breadth.** Star History frames the choice as the surface you write in (desktop, terminal, academic, workbench, AI). Projects that own one job (Zettlr for academics) keep a durable audience with half the stars.
3. **Weight is now a selling point.** Electron editors start at hundreds of MB of RAM; Joplin users report around 400 MB at rest on macOS against about 80 MB for a native note app. Tauri-based newcomers sell "lightweight" as a feature. Native Qt sits on the light side of that line.
4. **The calm-writing niche is fragmented by platform.** The two apps closest to Raining Md in spirit are ghostwriter (no official macOS build) and Apostrophe (Linux only). MarkText and Typora cover all three systems but are web-engine apps, and Typora is paid.
5. **Release cadence earns trust.** Zettlr's steady releases keep its audience; MarkText's gap became the cautionary tale.

## The opening

> A calm, native Markdown editor that runs the same on Windows, macOS and Linux, free to download, private by default.

Nobody in the table checks all four boxes (calm-first, native, all three systems, free). That is the sentence to repeat everywhere: README, website, posts, store listings.

**Who it is for**

- Writers and students who want Typora's calm without a licence key or a browser engine inside.
- Developers writing READMEs, notes and docs who want something lighter than VS Code for prose.
- Linux and KDE/GNOME users on mixed machines who liked ghostwriter or Apostrophe but also use a Mac or Windows PC.
- Portuguese-speaking writers: a Brazilian-made editor is a story in itself for TabNews, Brazilian dev Twitter/Bluesky and university communities.

## What was changed in 1.2 because of this

| Finding | Change |
|---|---|
| Users judge an app by its icon at 16 to 48 px in docks and lists | New single-shape mark (raindrop with a cat) that survives 16 px; vector mark in the title bar |
| "Lightweight" is a selling point | Render page off the GUI thread (30 to 40% less lag on long files), smaller builds (Qt networking, software OpenGL and stray packages pruned, `--optimize 2`, stripped Linux binaries, LZMA payload) |
| Losing work is the top complaint about simple editors | Crash-safe drafts, reopen last file at the same paragraph, recent files |
| ghostwriter and Typora offer document navigation | Outline (`Ctrl+Shift+O`) |
| Polish signals quality | Toasts, crossfade theme switch, sliding split view and find bar, easing hover states; all switchable off |
| Contributors need a map and a licence | Package split into modules, MIT licence, tests and CI, CONTRIBUTING, issue templates |
| Linux software centres need metadata | AppStream metainfo and a scalable icon in the .deb, the first step to Flathub |

## Next, in order of impact

1. **Flathub listing**: the metainfo is ready; a Flatpak manifest is the next step. Apostrophe's ~115k installs show the audience is there.
2. **winget and Scoop** manifests for Windows, **Homebrew cask** once the macOS build is notarised.
3. **Spell checking** (the most common request for writing apps, and Apostrophe and ghostwriter both have it).
4. **Portuguese (pt-BR) interface**, then Spanish: cheap, and it opens communities the big editors ignore.
5. **A predictable release rhythm** (for example every six weeks), announced in the README.
