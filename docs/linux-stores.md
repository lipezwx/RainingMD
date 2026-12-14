# Publishing Raining Md on Linux app stores

| Store | Reaches | Package here |
|---|---|---|
| **Flathub** | GNOME Software, KDE Discover, Linux Mint, Pop!_OS, Fedora, Steam Deck, flathub.org | `packaging/flatpak/` |
| **AUR** | Arch, Manjaro, EndeavourOS, Archcraft (`yay -S raining-md`) | `packaging/aur/PKGBUILD` |
| .deb / .tar.gz | Direct downloads (already on every release) | `packaging/linux/` |

App ID everywhere: `io.github.lipezwx.RainingMD`. The desktop file, icon and
AppStream metadata in `packaging/linux/` carry that name; Flathub rejects
apps where they differ.

## 1. Release a tag

Flathub and the AUR build from a public tag, not from `main`.

```sh
git tag v1.2.1 && git push origin v1.2.1
```

The *Build installers* workflow attaches the usual installers. The *Flatpak*
workflow builds the Flatpak the same way Flathub does, runs Flathub's linter
and attaches `rainingmd-installer-linux-x64.flatpak` to the release.

Before each new version, add a `<release>` entry at the top of
`packaging/linux/io.github.lipezwx.RainingMD.metainfo.xml`. Flathub shows it as
the release notes, and the linter fails without it.

## 2. Flathub (first submission)

Read <https://docs.flathub.org/docs/for-app-authors/submission> once; the
short version:

1. Fork <https://github.com/flathub/flathub> on GitHub. **Untick "Copy the
   master branch only"**: you need the `new-pr` branch.
2. Make the submission branch and the manifest:
   ```sh
   git clone --branch=new-pr git@github.com:lipezwx/flathub.git && cd flathub
   git checkout -b add-raining-md new-pr
   ../RainingMD/packaging/flatpak/make-flathub-manifest.sh v1.2.1 > io.github.lipezwx.RainingMD.yml
   git add io.github.lipezwx.RainingMD.yml
   git commit -m "Add io.github.lipezwx.RainingMD"
   git push -u origin add-raining-md
   ```
3. Open a pull request **into `new-pr`** (not `master`), titled
   `Add io.github.lipezwx.RainingMD`. Tick the checklist in the template.
4. Comment `bot, build` on the PR to start a test build. A reviewer reads it,
   usually within days to a few weeks, and may ask for changes. Likely
   questions and the answers:
   - *Why `--filesystem=home`?* Markdown links images by relative path
     (`![](img/a.png)`), and the app reopens recent files by path. The file
     chooser portal only grants the one file you picked, so the preview could
     not show the images next to it.
   - *Why a pure-Python wheel for Markdown?* It is `py3-none-any`: no compiled
     code. Swap it for the sdist if they ask.
5. Once merged, Flathub makes `github.com/flathub/io.github.lipezwx.RainingMD`
   and invites you. Accept within a week. From then on, an update is a PR to
   *that* repo with the new tag and commit (the `x-checker-data` block lets
   Flathub's bot open those PRs for you when you push a tag).
6. **Verify the app** so it gets the blue check: log in at flathub.org with
   GitHub, open *Developer portal → Raining Md → Verification*. For
   `io.github.lipezwx.*`, logging in as `lipezwx` is the proof.

### Test locally first (optional, on your Arch machine)

```sh
sudo pacman -S flatpak
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub org.flatpak.Builder
flatpak run org.flatpak.Builder --force-clean --user --install \
  --install-deps-from=flathub --ccache --repo=repo builddir \
  packaging/flatpak/io.github.lipezwx.RainingMD.yml
flatpak run io.github.lipezwx.RainingMD
ostree commit --repo=repo --canonical-permissions --branch=screenshots/x86_64 builddir/files/share/app-info/media
flatpak run --command=flatpak-builder-lint org.flatpak.Builder manifest packaging/flatpak/io.github.lipezwx.RainingMD.yml
flatpak run --command=flatpak-builder-lint org.flatpak.Builder repo repo
```

## 3. AUR

Needs an account at <https://aur.archlinux.org> with your SSH public key.

```sh
git clone ssh://aur@aur.archlinux.org/raining-md.git aur-raining-md && cd aur-raining-md
cp ../RainingMD/packaging/aur/PKGBUILD .
updpkgsums                         # fills in sha256sums from the v1.2.1 tarball
makepkg -si                        # build and install it to check
makepkg --printsrcinfo > .SRCINFO
git add PKGBUILD .SRCINFO && git commit -m "raining-md 1.2.1" && git push
```

For each new version: bump `pkgver`, set `pkgrel=1`, then repeat
`updpkgsums`, `makepkg --printsrcinfo > .SRCINFO`, commit, push.

## Getting noticed once you're on Flathub

- Add the Flathub badge to the README and the website:
  `https://flathub.org/api/badge?locale=en` linking to
  `https://flathub.org/apps/io.github.lipezwx.RainingMD`.
- Flathub only features apps that meet its quality guidelines
  (<https://docs.flathub.org/docs/for-app-authors/metainfo-guidelines/quality-guidelines>):
  screenshots with no shadows or desktop around the window, a short summary,
  an icon that fits the grid. Fix whatever the developer portal flags.
- Post in r/linux, r/flatpak, r/opensource, r/archlinux (for the AUR), and
  "This Week in GNOME" / KDE's "This Week in Plasma" accept app news.
