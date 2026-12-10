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
if ! curl -fsSL -o "$tmp/$asset" "https://github.com/$repo/releases/latest/download/$asset"; then
  echo "Could not download $asset. See https://github.com/$repo/releases" >&2
  exit 1
fi
tar -xzf "$tmp/$asset" -C "$tmp"

mkdir -p "$bin" "$(dirname "$lib")"
rm -rf "$lib"
mv "$tmp/halo-cli" "$lib"
ln -sf "$lib/halo-cli" "$bin/halo-cli"
echo "Installed $("$bin/halo-cli" version) at $bin/halo-cli"

case ":$PATH:" in
  *":$bin:"*) ;;
  *) echo "Add $bin to your PATH." ;;
esac
