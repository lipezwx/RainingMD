"""Write the winget manifests for one release of Raining Md.

    python packaging/winget/make_manifests.py path/to/rainingmd-installer-windows-x64.exe out/ [tag]

The release workflow runs this and keeps the result as the "winget-manifests" artifact. To submit it, on Windows:

    winget install wingetcreate
    wingetcreate submit --prtitle "New package: RainingCompany.RainingMd version <version>" <folder>

winget needs an installer that asks nothing, which Setup does from 1.3.1 on (--silent).
"""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "1.28.0"
ID = "RainingCompany.RainingMd"
REPO = "https://github.com/lipezwx/RainingMD"


def manifests(version: str, tag: str, sha256: str) -> dict[str, str]:
    head = "# yaml-language-server: $schema=https://aka.ms/winget-manifest.{}.%s.schema.json\n\n" % SCHEMA
    ids = f"PackageIdentifier: {ID}\nPackageVersion: {version}\n"
    tail = f"ManifestVersion: {SCHEMA}\n"
    return {
        f"{ID}.yaml": head.format("version") + ids + "DefaultLocale: en-US\nManifestType: version\n" + tail,
        f"{ID}.installer.yaml": head.format("installer") + ids + f"""\
InstallerLocale: en-US
Platform:
- Windows.Desktop
MinimumOSVersion: 10.0.17763.0
InstallerType: exe
Scope: user
InstallModes:
- interactive
- silent
InstallerSwitches:
  Silent: --silent
  SilentWithProgress: --silent
UpgradeBehavior: install
FileExtensions:
- markdown
- md
ProductCode: RainingMd
Installers:
- Architecture: x64
  InstallerUrl: {REPO}/releases/download/{tag}/rainingmd-installer-windows-x64.exe
  InstallerSha256: {sha256}
ManifestType: installer
""" + tail,
        f"{ID}.locale.en-US.yaml": head.format("defaultLocale") + ids + f"""\
PackageLocale: en-US
Publisher: Raining Company
PublisherUrl: https://github.com/lipezwx
PublisherSupportUrl: {REPO}/issues
PackageName: Raining Md
PackageUrl: {REPO}
License: MIT
LicenseUrl: {REPO}/blob/main/LICENSE
ShortDescription: A calm Markdown editor with live preview, focus mode and export to HTML and PDF
Description: |-
  Raining Md is a quiet Markdown editor: one centred column of text, a live preview when you want it, and nothing
  else in the way. Focus mode keeps only the paragraph you are writing lit, unsaved writing comes back after a crash,
  and pages export to HTML or PDF. It works offline, with no account.
Moniker: raining-md
Tags:
- editor
- focus
- markdown
- markdown-editor
- notes
- writing
ReleaseNotesUrl: {REPO}/releases/tag/{tag}
ManifestType: defaultLocale
""" + tail,
        f"{ID}.locale.pt-BR.yaml": head.format("locale") + ids + """\
PackageLocale: pt-BR
ShortDescription: Um editor de Markdown calmo, com prévia ao vivo, modo foco e exportação para HTML e PDF
Description: |-
  O Raining Md é um editor de Markdown tranquilo: uma coluna de texto centralizada, a prévia quando você quiser e nada
  mais no caminho. O modo foco destaca só o parágrafo que você está escrevendo, o texto não salvo volta depois de uma
  queda, e as páginas são exportadas em HTML ou PDF. Funciona offline e sem conta.
ManifestType: locale
""" + tail,
    }


def main(installer: Path, out: Path, tag: str = ""):
    version = re.search(r'APP_VERSION = "(.+?)"', (ROOT / "rainingmd" / "__init__.py").read_text(encoding="utf-8"))[1]
    sha256 = hashlib.sha256(installer.read_bytes()).hexdigest().upper()
    out.mkdir(parents=True, exist_ok=True)
    for name, text in manifests(version, tag or version, sha256).items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"{ID} {version}: manifests in {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:4])
