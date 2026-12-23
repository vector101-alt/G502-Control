"""KDE session integration for G502 Control."""
import os
from pathlib import Path
from time import monotonic
from PyQt6.QtCore import QObject, QStandardPaths, QTimer, pyqtSlot
from PyQt6.QtDBus import QDBusConnection
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QSystemTrayIcon
from devices import discover, raw_path


def autostart_path():
    root = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.ConfigLocation))
    return root / 'autostart/g502-control.desktop'


def install_autostart(enabled):
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    entry = Path(__file__).with_name('g502-control.desktop').read_text()
    script = str(Path(__file__).resolve().with_name('main.py'))
    lines = [f'Exec=/usr/bin/python "{script}" --tray' if line.startswith('Exec=') else line
             for line in entry.splitlines()]
    tmp = path.with_suffix('.tmp')
    tmp.write_text('\n'.join(lines)+'\n')
    tmp.replace(path)


def socket_path():
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)+'/g502-control.sock'


def activate_existing():
    client = QLocalSocket()
    client.connectToServer(socket_path())
    if client.waitForConnected(1000):
        client.disconnectFromServer()
        return True
    return False


def connected():
    mouse = discover()
    if not mouse or (not mouse.wired and mouse.power('online') == '0'):
        return None
    path = mouse.event
    try:
        # A reinserted receiver can reuse the same event number.
        return (path,os.stat(path).st_ino)
    except OSError:
        return None


class Session(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.window = window
        self.suspended = False
        self.wanted = False
        self.next_try = 0
        self.delay = 1
        self.device = connected()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.server = QLocalServer(self)

    def start(self,tray=False,resume=False):
        QLocalServer.removeServer(socket_path())
        self.server.listen(socket_path())
        self.server.newConnection.connect(self.activate)
        bus = QDBusConnection.systemBus()
        self.sleep_signal = bus.connect('org.freedesktop.login1','/org/freedesktop/login1',
                'org.freedesktop.login1.Manager','PrepareForSleep',self.sleep)
        self.wanted = resume or (tray and self.window.settings.value('resumeMacros',False,bool))
        self.timer.start(900)
        if not tray:
            self.window.show()
        elif not QSystemTrayIcon.isSystemTrayAvailable():
            QTimer.singleShot(10000,self.fallback)
        QTimer.singleShot(350,self.check)

    def activate(self):
        while self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()
            client.close()
            client.deleteLater()
        self.window.restore()

    def fallback(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.window.restore()

    def request(self,on):
        self.wanted = on
        self.window.settings.setValue('resumeMacros',on)
        self.window.settings.sync()
        self.delay = 1
        self.next_try = 0

    @pyqtSlot(bool)
    def sleep(self,preparing):
        self.suspended = preparing
        if preparing:
            self.window.pause_worker()
        else:
            self.device = None
            self.next_try = monotonic()+1
            self.delay = 1

    def check(self):
        w = self.window
        if self.suspended:
            return
        device = connected()
        if self.device != device:
            self.device = device
            self.next_try = monotonic()+.5
            self.delay = 1
            w.pause_worker()
            w.sensor_path = None
            w.refresh()
        if w.worker:
            if not w.worker.detect and w.worker.ready:
                self.delay = 1
            return
        if not self.wanted:
            return
        if not device:
            self.waiting('Ожидание подключения G502 X')
            return
        if monotonic()<self.next_try:
            return
        if not os.access(device[0], os.R_OK) or not os.access('/dev/uinput',os.W_OK):
            self.waiting('Ожидание доступа к устройству ввода')
            return
        if w.special_buttons():
            raw = raw_path()
            if not raw or not os.access(raw,os.R_OK | os.W_OK):
                self.waiting('Ожидание доступа к G502 X через USB или LIGHTSPEED')
                return
        self.next_try = monotonic()+self.delay
        self.delay = min(30,self.delay*2)
        w.begin(False,automatic=True)

    def waiting(self,text):
        self.window.status.setText(text)
        self.window.set_tray_status('G502 Control • '+text)

    def close(self):
        self.timer.stop()
        self.server.close()
        self.window.pause_worker()
        self.window.focus.close()
