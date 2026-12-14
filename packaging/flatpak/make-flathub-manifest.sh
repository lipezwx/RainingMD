#!/usr/bin/env bash
# Writes the manifest for the Flathub repo: same as the one here, but it builds
# from a pushed git tag instead of the local folder (Flathub needs a public source).
#   packaging/flatpak/make-flathub-manifest.sh v1.2.1 > io.github.lipezwx.RainingMD.yml
set -euo pipefail
TAG="${1:?usage: $0 <tag, e.g. v1.2.1>}"
HERE="$(cd "$(dirname "$0")" && pwd)"
COMMIT="$(git -C "$HERE" rev-list -n 1 "$TAG")"
python3 - "$HERE/io.github.lipezwx.RainingMD.yml" "$TAG" "$COMMIT" <<'PY'
import sys
path, tag, commit = sys.argv[1:]
text = open(path).read()
local = "      - type: dir\n        path: ../..\n"
assert local in text, "local source block not found"
print(text.replace(local, (
    "      - type: git\n"
    "        url: https://github.com/lipezwx/RainingMD.git\n"
    f"        tag: {tag}\n"
    f"        commit: {commit}\n"
    "        x-checker-data:\n"
    "          type: git\n"
    "          tag-pattern: ^v([\\d.]+)$\n")), end="")
PY
