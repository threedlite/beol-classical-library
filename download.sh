#!/bin/sh
# Download the library zip from the latest GitHub release.
# Usage: ./download.sh          (re-run to resume an interrupted download)
set -eu

REPO="threedlite/beol-classical-library"
API="https://api.github.com/repos/$REPO/releases/latest"

cd "$(dirname "$0")"

url=$(curl -fsSL "$API" \
  | grep '"browser_download_url"' \
  | grep '\.zip"' \
  | head -n 1 \
  | cut -d '"' -f 4) || true

if [ -z "$url" ]; then
  echo "Could not find a zip in the latest release." >&2
  echo "See https://github.com/$REPO/releases" >&2
  exit 1
fi

file=$(basename "$url")
echo "Downloading $file ..."
curl -fL -C - -o "$file" "$url"
echo "Done: $file"
echo "Unpack with: unzip $file"
