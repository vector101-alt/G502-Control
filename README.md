# G502 Control

[По-русски](#русский) · [Installation notes](packaging/README.md) · [GPL-3.0-only](LICENSE)

Configure a Logitech G502 X LIGHTSPEED on Linux over USB or the wireless receiver.
Built for KDE Plasma 6 on Wayland, with a Russian interface. This is an independent project.

![G502 Control showing the button map, battery level, DPI presets and macro editor](docs/g502-control.png)

- Select G4–G8 on the mouse diagram, record actions and edit their timing.
- Switch profiles by active window in KWin or choose a profile manually.
- Adjust five DPI levels and the polling rate. Monitor charge and connection status in the window and system tray.
- Plug in the cable to use USB while the receiver stays connected.

## Build and install

On Arch Linux or EndeavourOS (x86_64), install the build and runtime dependencies.
From the project directory, run the build as a regular user.

```sh
sudo pacman -S --needed base-devel python python-pyqt6 python-evdev python-dbus qt6-svg acl polkit desktop-file-utils
bash packaging/build.sh
cd dist
sha256sum -c SHA256SUMS
./install.sh
g502-control
```

The installer uses sudo for pacman. Run the application as your desktop user.
Reconnect the mouse or receiver after installation if needed. Macro playback requires write access to
`/dev/uinput`. Press Esc in the window or select «Остановить» in the tray to stop playback.

**Onboard memory.** G6–G8 assignments and polling rate settings can persist on the mouse.
Restore original assignments in the app before uninstalling. Backups are stored under
`~/.local/share/G502Control/backups/`.

## Русский

G502 Control позволяет настроить Logitech G502 X LIGHTSPEED в KDE Plasma 6 на Wayland.
При подключении кабеля приложение переключается на USB, при отключении возвращается к приёмнику.

Выберите кнопку G4–G8 на схеме мыши, запишите макрос и настройте задержки.
Для разных игр можно создать профили со своими назначениями, DPI и частотой опроса.
Заряд мыши виден в окне и в трее.

Для сборки на Arch Linux или EndeavourOS выполните команды выше из каталога проекта.
[Установка, права доступа и удаление](packaging/README.md).

**Встроенная память.** Назначения G6–G8 и частота опроса могут сохраняться в мыши.
До удаления приложения верните исходные назначения через интерфейс.
Чтобы остановить макросы, нажмите Esc в окне или выберите «Остановить» в трее.

## Tests

```sh
XDG_CONFIG_HOME="$(mktemp -d)" QT_QPA_PLATFORM=offscreen python -B -m unittest
```

## License

Copyright © 2026 vector101-alt. Distributed under the [GNU GPL version 3 only](LICENSE).
