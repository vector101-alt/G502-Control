from i18n import tr
import os
import unittest
import tempfile
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
from main import Panel, QApplication,QSettings
from editor import Recorder


class Editing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['QT_QPA_PLATFORM']='offscreen'
        cls.tmp=tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.Format.NativeFormat,QSettings.Scope.UserScope,cls.tmp.name)
        cls.app=QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_language_selection(self):
        from unittest.mock import patch
        from PyQt6.QtWidgets import QMessageBox
        from i18n import LANGUAGE, LANGUAGES, preference, language

        settings = QSettings('G502Control', 'Mouse')
        settings.clear()
        self.addCleanup(settings.clear)
        with patch('main.discover', return_value=None), patch('session.connected', return_value=None):
            w = Panel()
            self.addCleanup(w.close)
            box = w.language_box
            self.assertEqual(box.currentData(), LANGUAGE)
            self.assertEqual(box.count(), 4)
            self.assertEqual({box.itemData(i) for i in range(box.count())}, set(LANGUAGES))
            target = 'en' if LANGUAGE != 'en' else 'ru'
            with patch('main.QMessageBox.question') as ask, patch('main.QApplication.quit') as quit_app:
                ask.return_value = QMessageBox.StandardButton.No
                box.setCurrentIndex(box.findData(target))
                box.activated.emit(box.currentIndex())
                self.assertEqual(box.currentData(), LANGUAGE)
                self.assertEqual(preference(settings), 'system')
                quit_app.assert_not_called()
                ask.return_value = QMessageBox.StandardButton.Yes
                box.setCurrentIndex(box.findData(target))
                box.activated.emit(box.currentIndex())
                self.assertTrue(w.restart_requested)
                quit_app.assert_called_once()
                saved = preference(QSettings('G502Control', 'Mouse'))
                self.assertEqual(language({'LANG': LANGUAGE}, saved), target)

    def test_battery_in_tray(self):
        from unittest.mock import patch, Mock
        mouse = Mock(event='/dev/mock', raw=None, wired=True)
        mouse.power.side_effect = {'capacity': '55', 'status': 'Charging'}.get
        with patch('main.discover', return_value=mouse):
            w = Panel()
            self.addCleanup(w.close)
            w.display(w.profiles.selected)
            self.assertFalse(w.battery.pixmap().isNull())
            self.assertIn('55%  ·  ' + tr('Заряжается'), w.tray.toolTip())
            self.assertEqual(w.tray_power.text(), w.power.text())
            w.update_battery(None)
            self.assertTrue(w.battery.isHidden())
            self.assertNotIn('55%', w.tray.toolTip())
            self.assertEqual(w.displayed, w.profile_box.currentData())
            self.assertIn(w.profile_box.currentText(), w.tray.toolTip())

    def test_save(self):
        QSettings("G502Control","Mouse").clear()
        s=QSettings('G502Control','Mouse')
        s.setValue('index',4)
        w=Panel()
        self.assertTrue(w.bindings[279]['enabled'])
        w.tabs[275].click()
        w.editor.action.setCurrentIndex(3)
        w.editor.add()
        w.editor.table.cellWidget(0,2).setValue(120)
        w.tabs[279].click()
        w2=Panel()
        self.assertEqual(w2.bindings[275]['steps'][0],[[[29,46],25,120]])
        self.assertEqual(w2.bindings[279]['steps'][0],[[[272],25,25]])
        w.close()
        w2.close()

    def test_record(self):
        r=Recorder(None)
        r.show()
        QTest.keyClick(r,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(r,Qt.Key.Key_Space)
        QTest.mouseClick(r.pad,Qt.MouseButton.LeftButton)
        self.assertEqual([x[0] for x in r.steps],[[29,46],[57],[272]])
        r.close()

    def test_interactive_diagram(self):
        QSettings("G502Control","Mouse").clear()
        w = Panel()
        w.show()
        view = w.diagram
        self.assertTrue(view.art.isValid())
        for size in [(1080,670),(1440,820)]:
            w.resize(*size)
            self.app.processEvents()
            for code, shape in view.shapes.items():
                for point in (shape.boundingRect().center(),view.card(code).center()):
                    w.select(276 if code != 276 else 275)
                    pos = (view.origin()+point*view.scale()).toPoint()
                    QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=pos)
                    self.assertEqual(w.code,code)
                    self.assertEqual(w.key.currentData(),code)
                    self.assertIs(w.editor.spec,w.bindings[code])
                    self.assertTrue(w.tabs[code].isChecked())
        w.close()

    def test_sensor_bar(self):
        from unittest.mock import patch, Mock
        from contextlib import nullcontext
        from sensor import SensorBar, Sensor, Limits, SensorDialog
        p = Mock(folder='test',data=bytes(255),sector=b'\0\1')
        device = Mock(p=p, settings=Sensor((800,1200,1600,2400,3200),1,2,0,1),
                      limits=Limits(100,25600,50,(1,2,4,8)))
        def commit(snapshot,updated):
            self.assertEqual(snapshot,(p.folder,p.data))
            device.settings=updated
        device.apply.side_effect=commit
        device.live.side_effect=lambda:(device.settings.levels[device.settings.active],device.settings.interval)
        with patch('sensor.profile',return_value=nullcontext(p)), patch('sensor.DeviceSensor',return_value=device):
            bar=SensorBar(None)
            bar.reload()
            self.assertEqual([a.text() for a in bar.menu.actions()],[tr('{0} Гц', hz) for hz in (1000, 500, 250, 125)])
            for i,interval in enumerate((1,2,4,8)):
                bar.menu.actions()[i].trigger()
                self.assertEqual(device.settings.interval,interval)
                self.assertEqual(device.settings.active,1)
                self.assertTrue(bar.menu.actions()[i].isChecked())
            for i in range(5):
                bar.slots[i].click()
                self.assertEqual(device.settings.active,i)
                self.assertTrue(bar.slots[i].isChecked())
                self.assertEqual(device.settings.interval,8)
            dlg=SensorDialog(bar)
            dlg.boxes[1].setValue(1350)
            dlg.apply()
            self.assertEqual(device.settings.levels[1],1350)
            self.assertEqual(device.settings.interval,8)
            self.assertFalse(hasattr(dlg,'rate'))

    def test_virtual_keyboard(self):
        r=Recorder(None, [], False)
        r.show()
        self.app.processEvents()
        self.assertEqual(len(r.keyboard.keys),104)
        for k in [29,42,46,47,82]:
            QTest.mouseClick(r.keyboard.keys[k],Qt.MouseButton.LeftButton)
        self.assertEqual([x[0] for x in r.steps],[[29,42,46],[47],[82]])
        r.ru.click()
        self.assertEqual(r.keyboard.keys[30].text(),'Ф')
        r.table.selectRow(0)
        r.keyboard.keys[30].click()
        r.gap.setValue(120)
        r.hold.setValue(40)
        r.up.click()
        self.assertEqual(r.steps[0],[[30],40,120])
        r.delete()
        self.assertEqual(r.steps[0][0],[29,42,46])
        r.keyboard.keys[29].click()
        r.single.click()
        self.assertEqual(r.steps[1][0],[29])
        r.close()

    def test_record_pause_and_mix(self):
        r=Recorder(None)
        r.show()
        r.timing.setChecked(False)
        QTest.keyClick(r,Qt.Key.Key_Tab)
        r.keyboard.keys[42].click()
        QTest.keyClick(r,Qt.Key.Key_A)
        QTest.mouseClick(r.pad,Qt.MouseButton.RightButton)
        r.rec.click()
        QTest.keyClick(r,Qt.Key.Key_S)
        r.keyboard.keys[1].click()
        self.assertEqual(r.steps,[[[15],25,25],[[42,30],25,25],[[273],25,25],[[1],25,25]])
        r.close()

    def test_editor_cancel_apply(self):
        from editor import Editor
        from macros import binding
        from PyQt6.QtCore import QTimer
        e=Editor(lambda:None)
        spec=binding()
        e.load(spec)
        def cancel():
            r=self.app.activeModalWidget()
            r.keyboard.keys[30].click()
            r.reject()
        QTimer.singleShot(0,cancel)
        e.keyboard()
        self.assertEqual(spec,binding())
        def commit():
            r=self.app.activeModalWidget()
            r.keyboard.keys[17].click()
            r.finish.click()
        QTimer.singleShot(0,commit)
        e.keyboard()
        self.assertEqual(spec['steps'][0],[[[272],25,25],[[17],25,25]])
        e.close()

    def test_record_key_timing(self):
        from unittest.mock import patch
        r=Recorder(None)
        with patch('recorder.monotonic',side_effect=[1,1.04,1.16,1.21]):
            QTest.keyClick(r,Qt.Key.Key_A)
            QTest.keyClick(r,Qt.Key.Key_B)
        self.assertEqual(r.steps,[[[30],40,120],[[48],50,25]])
        r.close()

    def test_profile_application_scope(self):
        from unittest.mock import patch
        from profiles import ProfileDialog, BASE
        from PyQt6.QtWidgets import QPushButton
        QSettings('G502Control', 'Mouse').clear()
        w = Panel()
        self.addCleanup(w.close)
        with patch.object(w.focus, 'load') as load:
            dlg = ProfileDialog(w, False)
            dlg.name.setText('Игра')
            controls = [dlg.apps, dlg.rules, *dlg.app_controls.findChildren(QPushButton)]
            self.assertFalse(dlg.app_only.isChecked())
            self.assertFalse(any(c.isEnabled() for c in controls))
            load.assert_not_called()
            dlg.app_only.click()
            load.assert_called_once_with('windows')
            self.assertTrue(all(c.isEnabled() for c in controls))
            dlg.rules.setText(' , ')
            dlg.submit()
            self.assertTrue(dlg.error.text())
            self.assertNotIn('Игра', w.profiles.data)
            w.focus.windows.emit(['Game.exe'])
            dlg.add()
            dlg.submit()
            w.pick(w.profiles.selected)
            self.assertTrue(w.auto.isChecked())
            self.assertFalse(w.auto.isEnabled())
            self.assertEqual(w.profiles.match('game.exe'), 'Игра')
            self.assertEqual(w.profiles.match('browser'), BASE)
            edit = ProfileDialog(w, True)
            self.assertTrue(edit.app_only.isChecked())
            self.assertEqual(edit.rules.text(), 'game.exe')
            w.profiles.update('Другая игра', 'game2.exe')
            w.pick('Игра')
            edit.app_only.click()
            self.assertFalse(edit.rules.isEnabled())
            edit.submit()
            w.pick(w.profiles.selected)
            self.assertEqual(w.profiles.data['Игра']['apps'], [])
            self.assertFalse(w.auto.isChecked())
            self.assertEqual(list(w.profiles.active(w.auto.isChecked())), ['Игра'])
            w.pick('Другая игра')
            self.assertTrue(w.auto.isChecked())
            w.pick('Игра')
            self.assertFalse(w.auto.isChecked())
            self.assertFalse(ProfileDialog(w, True).app_only.isChecked())

    def test_memory_dialog(self):
        from unittest.mock import patch, Mock
        from contextlib import nullcontext
        from mouse_memory import MemoryDialog, SLOTS, DIRECTORY, enabled_slots
        from test_mouse_memory import FakeMouse
        from sensor import Limits, decode
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            p = FakeMouse(Path(folder))
            device = Mock(limits=Limits(100,25600,50,(1,2,4,8)))
            device.live.return_value = (1600, 1)
            with patch('mouse_memory.profile', return_value=nullcontext(p)), \
                 patch('mouse_memory.DeviceSensor', return_value=device):
                dlg = MemoryDialog(None)
                check, radio, boxes, default, shift = dlg.rows[SLOTS[4]]
                self.assertFalse(radio.isEnabled())
                check.click()
                self.assertTrue(radio.isEnabled())
                self.assertTrue(boxes[2].isHidden())
                main, aim = dlg.simple[SLOTS[4]]
                self.assertEqual((main.value(), aim.value()), (1600, 800))
                main.setValue(1700)
                dlg.advanced.click()
                self.assertFalse(boxes[2].isHidden())
                self.assertEqual(boxes[2].value(), 1700)
                boxes[2].setValue(1750)
                default.setCurrentIndex(2)
                self.assertIn('1750', default.currentText())
                dlg.advanced.click()
                self.assertTrue(boxes[2].isHidden())
                self.assertEqual(main.value(), 1750)
                self.assertFalse(p.writes)
                dlg.apply()
                self.assertIn(SLOTS[4], enabled_slots(p.read(DIRECTORY)))
                self.assertEqual(decode(p.read(SLOTS[4]),0).levels[2], 1750)
                self.assertTrue(dlg.save.isEnabled())
                dlg.observe(SLOTS[1], 1)
                self.assertIn(tr('Сейчас №{0}', 2), dlg.current.text())
                self.assertFalse(dlg.save.isEnabled())
                dlg.close()
