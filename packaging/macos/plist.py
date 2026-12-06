"""Finish the PyInstaller Info.plist: version, Retina, dark mode, and .md file types.

Usage: python plist.py "dist/Raining Md.app/Contents/Info.plist" 1.2.0
"""
import plistlib
import sys
from pathlib import Path

path, version = Path(sys.argv[1]), sys.argv[2]
info = plistlib.loads(path.read_bytes())
info.update(
    CFBundleName="Raining Md",
    CFBundleDisplayName="Raining Md",
    CFBundleShortVersionString=version,
    CFBundleVersion=version,
    LSApplicationCategoryType="public.app-category.productivity",
    LSMinimumSystemVersion="11.0",
    NSHighResolutionCapable=True,
    NSRequiresAquaSystemAppearance=False,
    NSHumanReadableCopyright="Raining Company",
    CFBundleDocumentTypes=[
        {
            "CFBundleTypeName": "Markdown document",
            "CFBundleTypeRole": "Editor",
            "LSHandlerRank": "Alternate",
            "LSItemContentTypes": ["net.daringfireball.markdown", "public.plain-text"],
            "CFBundleTypeExtensions": ["md", "markdown", "mdown", "txt"],
        }
    ],
    UTImportedTypeDeclarations=[
        {
            "UTTypeIdentifier": "net.daringfireball.markdown",
            "UTTypeDescription": "Markdown document",
            "UTTypeConformsTo": ["public.plain-text"],
            "UTTypeTagSpecification": {"public.filename-extension": ["md", "markdown", "mdown"]},
        }
    ],
)
path.write_bytes(plistlib.dumps(info))
print(f"Info.plist updated ({version})")
