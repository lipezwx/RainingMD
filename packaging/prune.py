"""Remove the parts of Qt that PyInstaller collects but Raining Md never loads.

The virtual-keyboard input plugin drags in Qt Quick and QML, the PDF image
plugin drags in Qt PDF, and the EGLFS/linuxfb/VNC backends are for embedded
devices. Dropping them roughly halves the download and the files the system
has to map at start-up. Works on the Windows, Linux and macOS layouts.

Usage: python packaging/prune.py <bundle folder or .app>
"""
import re
import shutil
import sys
from pathlib import Path

DROP = re.compile(
    r"(virtualkeyboard|Qt6?Quick|Qt6?Qml|Qt6?Pdf|^(lib)?qpdf\.|Qt6?EglFs|egldeviceintegrations"
    r"|^(lib)?q(eglfs|linuxfb|vnc|minimalegl|vkkhrdisplay)\.|Qt6?VirtualKeyboard|Qt6?Lottie|Qt6?ShaderTools"
    # software OpenGL and the shader compiler are only for Qt Quick / OpenGL widgets
    r"|^opengl32sw\.dll$|^d3dcompiler_\d+\.dll$"
    # networking: the editor never opens a socket
    r"|Qt6?Network|^QtNetwork\.|^(lib)?q(openssl|schannel|cert|securetransport)backend|networkinformation"
    r"|^(lib)?q(networklistmanager|glib|netlink|android)\w*\.)",
    re.IGNORECASE,
)
KEEP_TRANSLATIONS = re.compile(r"^qtbase_", re.IGNORECASE)
JUNK_MODULES = ("PIL", "chardet", "charset_normalizer", "numpy", "numpy.libs", "pillow.libs", "yaml", "tkinter", "cryptography")


def size(p: Path) -> int:
    if p.is_symlink() or p.is_file():
        return p.lstat().st_size
    return sum(f.lstat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())


def remove(p: Path) -> int:
    n = size(p)
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    else:
        p.unlink()
    return n


def main(root: Path):
    freed = 0
    for p in sorted(root.rglob("*"), key=lambda x: len(x.parts), reverse=True):
        if not (p.exists() or p.is_symlink()):
            continue
        name = p.name
        if DROP.search(name):
            freed += remove(p)
        elif p.parent.name == "translations" and p.suffix == ".qm" and not KEEP_TRANSLATIONS.match(name):
            freed += remove(p)
        elif p.is_dir() and name in JUNK_MODULES and p.parent.name in ("_internal", "Frameworks", "Resources"):
            freed += remove(p)
    print(f"pruned {freed / 1024 ** 2:.0f} MB from {root}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
