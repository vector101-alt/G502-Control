#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
project=$PWD
out="$project/dist"
work=$(mktemp -d)
release=g502-control-1.0.0
mkdir -p "$out" "$work/$release"
install -m644 *.py *.js mouse.svg 70-g502-control.rules packaging/{README.md,71-g502-control-input.rules,g502-control.desktop} "$work/$release/"
install -m755 packaging/g502-control "$work/$release/"
cd "$work"
tar --sort=name --owner=0 --group=0 --numeric-owner --mtime='2026-01-01 UTC' -cf - "$release" | gzip -n > "$release.tar.gz"
hash=$(sha256sum "$release.tar.gz" | cut -d' ' -f1)
sed "s/@SHA256@/$hash/" "$project/packaging/PKGBUILD.in" > PKGBUILD
export PACKAGER='G502 Control local build'
makepkg --noconfirm --cleanbuild --nosign
makepkg --source --nosign
install -m644 ./*.pkg.tar.zst ./*.src.tar.gz "$out/"
install -m755 "$project/packaging/install.sh" "$out/"
install -m644 "$project/packaging/README.md" "$out/"
cd "$out"
sha256sum g502-control-1.0.0-1-x86_64.pkg.tar.zst g502-control-1.0.0-1.src.tar.gz install.sh README.md > SHA256SUMS
sha256sum -c SHA256SUMS
