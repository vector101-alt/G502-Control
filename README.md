# G502 Control

[Русский](#русский) · [Español](#español) · [简体中文](#简体中文) · [Installation notes](packaging/README.md) · [GPL-3.0-only](LICENSE)

G502 Control is an independent Linux desktop app for the Logitech G502 X LIGHTSPEED.
Record macros, adjust DPI and polling rates, and switch profiles by active window
on KDE Plasma 6 Wayland. Both USB and the LIGHTSPEED receiver are supported.

![G502 Control showing the button map, battery level, DPI presets and macro editor](docs/g502-control.png)

- Select G4–G8 on the mouse diagram, record actions and edit their timing.
- Switch profiles by active window in KWin or choose a profile manually.
- Adjust five DPI levels and the polling rate. Monitor charge and connection status in the window and system tray.
- Plug in the cable to use USB while the receiver stays connected.

## Language

The installer and app follow your desktop language preferences. English, Russian,
Spanish and Simplified Chinese are available. Other locales fall back to English.
Use **Language** at the bottom of the main window to select a language or return
to **System language**. Confirm the restart to apply a change. The app remembers your choice.
Saved profile and macro names are preserved.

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
`/dev/uinput`. Press Esc in the window or select **Stop** in the tray to stop playback.

**Onboard memory.** G6–G8 assignments and polling rate settings can persist on the mouse.
Restore original assignments in the app before uninstalling. Backups are stored under
`~/.local/share/G502Control/backups/`.

## Русский

G502 Control позволяет настроить Logitech G502 X LIGHTSPEED в KDE Plasma 6 на Wayland.
При подключении кабеля приложение переключается на USB, при отключении возвращается к приёмнику.

Установщик и приложение выбирают язык системы. Доступны русский, английский, испанский и упрощённый китайский. Если подходящего перевода нет, используется английский.

Внизу окна рядом с автозапуском выберите **Язык** и подтвердите перезапуск. Выбор сохраняется. Чтобы вернуть автоматический выбор, укажите **Язык системы**.

Выберите кнопку G4–G8 на схеме мыши, запишите макрос и настройте задержки.
Для разных игр можно создать профили со своими назначениями, DPI и частотой опроса.
Заряд мыши виден в окне и в трее.

Для сборки на Arch Linux или EndeavourOS выполните команды выше из каталога проекта.
[Установка, права доступа и удаление](packaging/README.md).

**Встроенная память.** Назначения G6–G8 и частота опроса могут сохраняться в мыши.
До удаления приложения верните исходные назначения через интерфейс.
Чтобы остановить макросы, нажмите Esc в окне или выберите «Остановить» в трее.

## Español

G502 Control permite configurar el Logitech G502 X LIGHTSPEED por USB o mediante el
receptor inalámbrico en KDE Plasma 6 con Wayland. Grabe macros para G4–G8, ajuste
los DPI y la frecuencia de sondeo y cambie de perfil según la ventana activa.

En Arch Linux o EndeavourOS, siga los [pasos de instalación](#build-and-install).
El instalador y la aplicación usan el idioma del sistema o el inglés si no hay traducción.
Para cambiarlo, elija **Idioma** al pie de la ventana y confirme el reinicio.
Pulse Esc en la ventana o elija **Detener** en la bandeja para detener las macros.
Las asignaciones de G6–G8 y la frecuencia pueden permanecer en la memoria del ratón.
Restaure las asignaciones originales antes de desinstalar.

## 简体中文

G502 Control 可在 KDE Plasma 6 Wayland 下通过 USB 或无线接收器配置 Logitech G502 X LIGHTSPEED。
您可以为 G4–G8 录制宏，调整 DPI 和回报率，并根据活动窗口自动切换配置。

在 Arch Linux 或 EndeavourOS 上，请参阅[安装步骤](#build-and-install)。
安装程序和应用会使用系统语言。若无对应翻译，则使用英语。
在窗口底部的“语言”菜单中选择语言并确认重启。
在窗口中按 Esc 或从系统托盘选择“停止”即可停止宏。
G6–G8 的按键分配和回报率可能保留在鼠标板载内存中。卸载前请恢复原始按键分配。

## Tests

```sh
XDG_CONFIG_HOME="$(mktemp -d)" QT_QPA_PLATFORM=offscreen python -B -m unittest
```

## License

Copyright © 2026 vector101-alt. Distributed under the [GNU GPL version 3 only](LICENSE).
