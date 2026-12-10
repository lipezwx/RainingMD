# Launch kit for Raining Md 1.2

Everything needed to put Raining Md in front of the people it is for. Post in this order, a day or two apart, and answer every comment in the first hours.

## 0. Before posting (15 minutes)

- [ ] Merge 1.2, then publish release `v1.2.0` so the download links resolve.
- [ ] **Settings → General → Social preview**: upload `docs/brand/social-preview.png`.
- [ ] Repo description: *A calm, native Markdown editor for Windows, macOS and Linux. Focus mode, live preview, no account.*
- [ ] Website field: `https://raining-comp.vercel.app`
- [ ] Topics: `markdown` `markdown-editor` `writing` `distraction-free` `focus-mode` `pyside6` `qt` `desktop-app` `cross-platform` `note-taking` `windows` `macos` `linux` `open-source`
- [ ] Pin the repo on your GitHub profile and add it to the portfolio.
- [ ] Update the website with the new mark (`assets/brand/wordmark.svg`, `assets/brand/mark.svg` follows `currentColor`).
- [ ] Open 3 to 5 issues labelled `good first issue` (spell check, pt-BR translation, sepia theme, word goal, more export styles).

## 1. Listings (permanent traffic)

| Where | What to submit |
|---|---|
| [AlternativeTo](https://alternativeto.net) | New app; mark it an alternative to Typora, MarkText, ghostwriter, Apostrophe, iA Writer |
| [awesome-markdown-editors](https://github.com/mundimark/awesome-markdown-editors) | PR to the "What's New in 2026" page (their 2026 rule) |
| awesome-qt / awesome-pyside lists | One-line PR: *Raining Md: calm Markdown editor built with PySide6* |
| Flathub | Flatpak manifest + the AppStream file in `packaging/linux` |
| winget-pkgs, Scoop extras | Manifests pointing at the release `.exe` |
| Star History | Suggest it for a future editor roundup (@StarHistoryHQ) |

## 2. Show HN

**Title:** Show HN: Raining Md – a calm, native Markdown editor for Windows, macOS and Linux

**Text:**
I wanted Typora's quiet without a licence key or a browser engine, and something that runs the same on my Windows laptop and Linux desktop. Raining Md is a small Qt (PySide6) app: one centred column, focus mode, live preview built on a background thread, outline, crash-safe drafts, HTML/PDF export. No account, nothing uploaded. MIT licensed.

Things I would love feedback on: how it feels on long documents, and what would make you switch from your current editor.

## 3. Reddit

Read each sub's self-promotion rules first; post as the developer and stay in the thread.

- **r/opensource**: *I built a calm, native Markdown editor (Windows/macOS/Linux, MIT)*: short story + screenshot + what you want feedback on.
- **r/Markdown**: lead with focus mode and the outline; include `focus-mode.png`.
- **r/linux** or **r/kde**: lead with the .deb/.tar.gz, Wayland support, AppStream metadata; mention it as a cross-platform cousin of ghostwriter.
- **r/Python** (Showcase flair): how the preview is built off the GUI thread in PySide6, with the numbers from the changelog.
- **r/writing** / **r/nanowrimo** (November): only where tools posts are allowed; lead with "never lose a sentence".

## 4. Articles

- **dev.to / Hashnode**: *Making a Markdown editor feel calm: motion, focus mode and a background-rendered preview in PySide6.* Show the before/after lag numbers and the crossfade trick.
- **TabNews (pt-BR)**: *Fiz um editor de Markdown nativo, leve e gratuito para Windows, macOS e Linux.* Conte a história do Raining Company, peça feedback e convide para traduções.

## 5. Short posts (Bluesky, Mastodon, X, LinkedIn)

> Raining Md 1.2 is out: a calm, native Markdown editor for Windows, macOS and Linux. New raindrop-cat icon, outline, crash-safe drafts and a smoother preview on long files. Free, no account. github.com/lipezwx/RainingMD

> Raining Md 1.2 saiu: um editor de Markdown calmo e nativo para Windows, macOS e Linux. Novo ícone, sumário de títulos, rascunhos à prova de falhas e prévia mais fluida. Grátis e sem conta. github.com/lipezwx/RainingMD

Attach `docs/screenshots/split-dark.png` or a 10-second screen recording of the welcome animation and the theme crossfade.

## 6. Product Hunt (after the first 50 stars)

- **Tagline:** A calm place to write Markdown
- **Gallery:** welcome, split-dark, focus-mode, split-light, toast
- **First comment:** why you built it, what is next (spell check, translations), and that it is pay-what-you-want.

## Measure

Check every week: stars, release downloads (`gh api repos/lipezwx/RainingMD/releases`), referrers (Insights → Traffic), and which post brought them. Double down on the channel that works.
