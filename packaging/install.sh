#!/usr/bin/env bash
# Run as the desktop user. Only pacman needs elevated privileges.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
pkg=g502-control-1.0.0-1-x86_64.pkg.tar.zst
if (( EUID == 0 )); then
    echo 'Запустите ./install.sh от обычного пользователя.' >&2
    exit 1
fi
grep -F "  $pkg" SHA256SUMS | sha256sum --check -
sudo pacman -U -- "./$pkg"

config=${XDG_CONFIG_HOME:-$HOME/.config}
data=${XDG_DATA_HOME:-$HOME/.local/share}
backup="$data/G502Control/launcher-backups/$(date +%Y%m%d-%H%M%S)"
migrate() {
    local file=$1 kind=$2
    [[ -f $file && ! -L $file ]] || return 0
    grep -Fxq 'Name=G502 Control' "$file" || return 0
    grep -Eq '^Exec=/usr/bin/python "?/.*/logitech_g/main\.py"?( --tray)?$' "$file" || return 0
    mkdir -p "$backup"
    cp -p "$file" "$backup/$kind.desktop"
    if [[ $kind == autostart ]]; then
        sed 's|^Exec=.*|Exec=/usr/bin/g502-control --tray|' /usr/share/applications/g502-control.desktop > "$file.tmp"
        mv "$file.tmp" "$file"
    else
        # Let KDE find the packaged launcher instead of the old local override.
        mv "$file" "$backup/old-menu.desktop"
    fi
}
migrate "$data/applications/g502-control.desktop" menu
migrate "$config/autostart/g502-control.desktop" autostart
echo 'Установка завершена. Закройте старую версию через «Выход» в трее и запустите g502-control.'
