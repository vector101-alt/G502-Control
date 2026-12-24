"""Session-only connection to the KWin scripting API."""
from i18n import tr
import json
from pathlib import Path
import dbus
from PyQt6.QtCore import QObject, pyqtClassInfo, pyqtSlot, pyqtSignal
from PyQt6.QtDBus import QDBusConnection


class Focus(QObject):
    pyqtClassInfo("D-Bus Interface", "org.g502.Focus")
    changed = pyqtSignal(str)
    windows = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.registered = False
        self.scripts = set()

    @pyqtSlot(str)
    def Changed(self, app):
        self.changed.emit(app)

    @pyqtSlot(str)
    def Windows(self, data):
        try:
            ids = json.loads(data)
            if isinstance(ids,list):
                self.windows.emit(sorted({i for i in ids if isinstance(i,str) and i},key=str.casefold))
        except ValueError:
            pass

    def load(self, name):
        if not self.registered:
            self.qt = QDBusConnection.sessionBus()
            if not self.qt.registerService('org.g502.Control'):
                raise RuntimeError(tr('Не удалось подключить службу профилей.'))
            if not self.qt.registerObject('/Focus','org.g502.Focus',self,QDBusConnection.RegisterOption.ExportAllSlots):
                self.qt.unregisterService('org.g502.Control')
                raise RuntimeError(tr('Не удалось создать приёмник событий KDE.'))
            self.registered = True
        self.bus = dbus.SessionBus()
        self.api = dbus.Interface(self.bus.get_object('org.kde.KWin','/Scripting'),'org.kde.kwin.Scripting')
        plugin = 'g502control-'+name
        if self.api.isScriptLoaded(plugin):
            self.api.unloadScript(plugin)
        number = self.api.loadScript(str(Path(__file__).with_name(name+'.js').resolve()),plugin,signature='ss')
        if number < 0:
            raise RuntimeError(tr('KWin не загрузил сценарий ')+name)
        self.scripts.add(name)
        obj = self.bus.get_object('org.kde.KWin',f'/Scripting/Script{number}')
        dbus.Interface(obj,'org.kde.kwin.Script').run()

    def unload(self, name):
        if name in self.scripts:
            try:
                self.api.unloadScript('g502control-'+name)
            except dbus.DBusException:
                pass
            self.scripts.discard(name)

    def close(self):
        for name in tuple(self.scripts):
            self.unload(name)
        if self.registered:
            self.qt.unregisterObject('/Focus')
            self.qt.unregisterService('org.g502.Control')
            self.registered = False
