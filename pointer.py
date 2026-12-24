"""Use the physical pointer's KWin settings for macro playback."""
from i18n import tr
from pathlib import Path

NAME = 'G502 Control Mouse'
INTERFACE = 'org.kde.KWin.InputDevice'
SPEED = 'pointerAcceleration'
FLAT = SPEED + 'ProfileFlat'
ADAPTIVE = SPEED + 'ProfileAdaptive'


def mirror(physical, virtual):
    src = physical.GetAll(INTERFACE)
    dst = virtual.GetAll(INTERFACE)
    if dst['name'] != NAME or 'G502 X' not in src['name']:
        raise RuntimeError(tr('Устройства ввода изменились. Включите макросы заново.'))
    profile = FLAT if src[FLAT] else ADAPTIVE
    if not dst[profile]:
        virtual.Set(INTERFACE, profile, True, signature='ssv')
    if src[SPEED] != dst[SPEED]:
        virtual.Set(INTERFACE, SPEED, src[SPEED], signature='ssv')
    after = virtual.GetAll(INTERFACE)
    if after[SPEED] != src[SPEED] or not after[profile]:
        raise RuntimeError(tr('Не удалось синхронизировать скорость мыши в KDE.'))
    return float(after[SPEED]), bool(after[FLAT])


def sync_pointer(physical_path):
    import dbus
    bus = dbus.SessionBus(private=True)
    try:
        if not bus.name_has_owner('org.kde.KWin'):
            return

        def properties(event):
            obj = bus.get_object('org.kde.KWin', '/org/kde/KWin/InputDevice/' + event,
                                 introspect=False)
            return dbus.Interface(obj, 'org.freedesktop.DBus.Properties')

        for path in Path('/sys/class/input').glob('event*'):
            try:
                if (path/'device/name').read_text().strip() != NAME:
                    continue
            except OSError:
                continue
            return mirror(properties(Path(physical_path).name), properties(path.name))
        raise RuntimeError(tr('Виртуальная мышь не найдена.'))
    finally:
        bus.close()
