#!/bin/sh
# Install the latest halo-cli into ~/.local/share/halo-cli and link it from
# ~/.local/bin (override the link location with HALO_BIN_DIR).
set -eu

repo=MIt9/halo-cli
asset="halo-cli-$(uname -s)-$(uname -m).tar.gz"
bin="${HALO_BIN_DIR:-$HOME/.local/bin}"
lib="$HOME/.local/share/halo-cli"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo "Downloading $asset..."
if ! curl -fL --progress-bar -o "$tmp/$asset" "https://github.com/$repo/releases/latest/download/$asset"; then
  echo "Could not download $asset. See https://github.com/$repo/releases" >&2
  exit 1
fi
echo "Unpacking..."
tar -xzf "$tmp/$asset" -C "$tmp"

mkdir -p "$bin" "$(dirname "$lib")"
rm -rf "$lib"
mv "$tmp/halo-cli" "$lib"
ln -sf "$lib/halo-cli" "$bin/halo-cli"
echo "First start, macOS checks the new files, this can take a while..."
version=$("$bin/halo-cli" version)
echo "Installed $version at $bin/halo-cli"

case ":$PATH:" in
  *":$bin:"*) ;;
  *) echo "Add $bin to your PATH." ;;
esac
