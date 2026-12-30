# Publishing Raining Md in app stores

Everything starts from a release. Publish one on GitHub with a plain number as the tag (`1.3.1`), and the
*Build installers* and *Flatpak* workflows attach the installers. The same run keeps the store packages as
artifacts (Actions → the run → *Artifacts*, at the bottom of the page).

| Store | Reaches | Cost | What you send |
|---|---|---|---|
| **Microsoft Store** | Windows 10 and 11 | Free for individuals | `microsoft-store` artifact (`.msix`) |
| **winget** | Windows, from the terminal and tools built on it | Free | `winget-manifests` artifact |
| **Snap Store** | Ubuntu's App Center, any distro with snapd | Free | Uploaded by the workflow, see below |
| **AUR** | Arch, Manjaro, EndeavourOS | Free | `packaging/aur/PKGBUILD` |
| **Flathub** | GNOME Software, KDE Discover, Steam Deck | Free | A manifest written by hand, see below |

App ID everywhere on Linux: `io.github.lipezwx.RainingMD`.

## Before each release

1. Bump `APP_VERSION` in `rainingmd/__init__.py`, `version` in `pyproject.toml` and `pkgver` in the PKGBUILD.
2. Add the version at the top of `CHANGELOG.md` (it becomes the release notes) and a `<release>` entry in
   `packaging/linux/io.github.lipezwx.RainingMD.metainfo.xml` (software centres show it).

## Microsoft Store

Once:

1. Open an **individual** developer account from <https://storedeveloper.microsoft.com> with a personal Microsoft
   account. It is free; Microsoft checks an ID document and a selfie.
2. In Partner Center choose *New product → MSIX or PWA app* and reserve the name **Raining Md**.
3. *Product identity* shows three values. Save them on GitHub under *Settings → Secrets and variables → Actions →
   Variables* as `MSSTORE_IDENTITY_NAME`, `MSSTORE_PUBLISHER` and `MSSTORE_PUBLISHER_NAME`.

For each version: take the `.msix` from the `microsoft-store` artifact and upload it in *Packages*. Microsoft signs it,
hosts it and updates people. When it asks why the app needs `runFullTrust`: *it is a desktop editor that opens and
saves the Markdown files the user chooses*. The app handles no personal information; if a form still wants a privacy
address, give <https://github.com/lipezwx/RainingMD/blob/main/PRIVACY.md>.

## winget

Setup installs without questions from 1.3.1 on (`--silent`), which winget requires. On Windows, with the
`winget-manifests` artifact unzipped:

```powershell
winget install wingetcreate
winget validate --manifest .\winget-manifests
wingetcreate submit --prtitle "New package: RainingCompany.RainingMd version 1.3.1" .\winget-manifests
```

It signs in to GitHub and opens the pull request for you. Microsoft's bot then asks you to accept their contributor
agreement, once. Later versions: `wingetcreate update RainingCompany.RainingMd --version <v> --urls <installer url> --submit`.

## Snap Store

Once: create an account on <https://snapcraft.io>, then

```sh
snapcraft login
snapcraft register raining-md      # a person at Canonical reviews new names; say what the app is
snapcraft export-login --snaps=raining-md --channels=edge \
  --acls=package_access,package_push,package_update,package_release creds.txt
```

Save the contents of `creds.txt` as the repository secret `SNAPCRAFT_STORE_CREDENTIALS` and delete the file. Every
release then lands in `edge`; try it (`sudo snap install raining-md --edge`) and promote it to `stable` on
<https://snapcraft.io/raining-md/releases>.

## AUR

Once: an account on <https://aur.archlinux.org> with your SSH public key. For each version:

```sh
git clone ssh://aur@aur.archlinux.org/raining-md.git aur-raining-md && cd aur-raining-md
cp ../RainingMD/packaging/aur/PKGBUILD .
updpkgsums                         # fills in the checksum
makepkg -si                        # builds and installs it, to check
makepkg --printsrcinfo > .SRCINFO
git add PKGBUILD .SRCINFO && git commit -m "raining-md 1.3.1" && git push
```

## Flathub

Read [Flathub's generative AI policy](https://docs.flathub.org/docs/for-app-authors/requirements#generative-ai-policy)
first. In short: the manifest has to be written by a person, a person opens and answers the pull request, and any
AI-made code, text or packaging in the app is declared. Repeated violations can mean a permanent ban.

So **don't send the manifest in `packaging/flatpak/`**. It only builds the `.flatpak` on the release page. Write
Flathub's own, starting from their [submission guide](https://docs.flathub.org/docs/for-app-authors/submission) and the
[PySide BaseApp](https://github.com/flathub/io.qt.PySide.BaseApp).
