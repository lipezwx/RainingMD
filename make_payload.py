"""Zip dist/RainingMd into payload/payload.zip (embedded into rainingmd-installer.exe).

LZMA packs the Qt libraries about a quarter smaller than deflate, and Python's
zipfile reads it natively, so the installer needs nothing extra to unpack it."""
import zipfile
from pathlib import Path

src = Path("dist/RainingMd")
out = Path("payload/payload.zip")
out.parent.mkdir(exist_ok=True)
files = [f for f in sorted(src.rglob("*")) if f.is_file()]
with zipfile.ZipFile(out, "w", zipfile.ZIP_LZMA) as z:
    for f in files:
        z.write(f, f.relative_to(src).as_posix())
print(f"payload: {len(files)} files, {out.stat().st_size / 1024 ** 2:.0f} MB")
