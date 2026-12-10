#!/bin/sh
# Install the latest halo-cli binary into ~/.local/bin (override with HALO_BIN_DIR).
set -eu

repo=MIt9/halo-cli
asset="halo-cli-$(uname -s)-$(uname -m)"
dir="${HALO_BIN_DIR:-$HOME/.local/bin}"

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
if ! curl -fsSL -o "$tmp" "https://github.com/$repo/releases/latest/download/$asset"; then
  echo "Could not download $asset. See https://github.com/$repo/releases" >&2
  exit 1
fi

mkdir -p "$dir"
chmod 755 "$tmp"
mv "$tmp" "$dir/halo-cli"
echo "Installed $dir/halo-cli"

case ":$PATH:" in
  *":$dir:"*) ;;
  *) echo "Add $dir to your PATH." ;;
esac
