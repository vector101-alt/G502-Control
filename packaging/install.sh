#!/usr/bin/env bash
# Run as the desktop user. Only pacman needs elevated privileges.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
pkg=g502-control-1.0.0-1-x86_64.pkg.tar.zst
locale_name=${LC_ALL:-${LC_MESSAGES:-${LANG:-C}}}
IFS=: read -ra preferences <<< "${LANGUAGE:-$locale_name}"
as_user='Run ./install.sh as a regular user.'
done_message='Installation complete. Quit any previous version from the tray, then run g502-control.'
for tag in "${preferences[@]}"; do
    code=${tag%%[_.@-]*}
    case ${code,,} in
        en) break ;;
        ru)
            as_user='Запустите ./install.sh от обычного пользователя.'
            done_message='Установка завершена. Закройте старую версию через «Выход» в трее и запустите g502-control.'
            break ;;
        es)
            as_user='Ejecute ./install.sh como usuario normal.'
            done_message='Instalación finalizada. Cierre la versión anterior desde la bandeja y ejecute g502-control.'
            break ;;
        zh)
            as_user='请以普通用户身份运行 ./install.sh。'
            done_message='安装完成。请从系统托盘退出旧版本，然后运行 g502-control。'
            break ;;
    esac
done
if (( EUID == 0 )); then
    echo "$as_user" >&2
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
echo "$done_message"
