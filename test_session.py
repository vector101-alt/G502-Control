from unittest import TestCase
from unittest.mock import Mock,patch
from pathlib import Path
from tempfile import TemporaryDirectory
from session import Session, install_autostart


class SessionTests(TestCase):
    def setUp(self):
        self.window=Mock(worker=None)
        self.window.special_buttons.return_value=[]
        self.session=Session(None)
        self.session.window=self.window
        self.session.device=('event',1)

    def test_macros_start_in_window_and_tray(self):
        with patch('session.QLocalServer'), patch('session.socket_path', return_value='test'), \
             patch('session.QDBusConnection'), patch('session.QTimer'), \
             patch('session.QSystemTrayIcon'), patch('session.os.access', return_value=True), \
             patch('session.connected', return_value=('event', 1)):
            for tray in (False, True):
                with self.subTest(tray=tray):
                    session = Session(None)
                    session.window = self.window
                    self.window.settings.value.return_value = False
                    session.start(tray)
                    session.check()
                    self.window.begin.assert_called_once_with(False, automatic=True)
                    session.request(False)
                    session.check()
                    self.window.begin.assert_called_once()
                    self.window.reset_mock()

    def test_autostart(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'autostart/test.desktop'
            with patch('session.autostart_path',return_value=path):
                install_autostart(True)
                self.assertIn('main.py" --tray', path.read_text())
                install_autostart(False)
                self.assertFalse(path.exists())

    @patch('session.os.access',return_value=True)
    @patch('session.connected',return_value=('event',1))
    def test_sleep(self,device,access):
        self.session.request(True)
        self.session.sleep(True)
        self.window.pause_worker.assert_called_once()
        self.session.check()
        self.window.begin.assert_not_called()
        self.session.sleep(False)
        self.session.check()
        self.session.next_try=0
        self.session.check()
        self.window.begin.assert_called_once_with(False,automatic=True)

    @patch('session.os.access',return_value=True)
    @patch('session.connected')
    def test_reconnect(self,device,access):
        self.session.request(True)
        device.return_value=None
        self.session.check()
        self.window.begin.assert_not_called()
        device.return_value=('event',2)
        self.session.check()
        self.session.next_try=0
        self.session.check()
        self.window.begin.assert_called_once()
        self.session.request(False)
        device.return_value=('event',3)
        self.session.check()
        self.session.next_try=0
        self.session.check()
        self.window.begin.assert_called_once()

    @patch('session.os.access',return_value=False)
    @patch('session.connected',return_value=('event',1))
    def test_missing_access(self,device,access):
        self.session.request(True)
        self.session.check()
        self.window.begin.assert_not_called()
        self.window.status.setText.assert_called_once()
