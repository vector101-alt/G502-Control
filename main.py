from i18n import LANGUAGE, LANGUAGES, language, preference, tr, install_qt_translations
import json
import signal
from focus import Focus
from profiles import Profiles, ProfileDialog, BASE, profile_label
from library import Library, LibraryBar
from editor import button
from PyQt6.QtWidgets import QCheckBox, QMessageBox
from diagram import Diagram
from editor import Editor
from sensor import SensorBar
from mouse_memory import MemoryDialog
from macros import binding
import os
import sys
from pathlib import Path
from PyQt6.QtCore import QSettings, QTimer, QProcess, QLockFile, QStandardPaths
from PyQt6.QtGui import QIcon, QShortcut, QKeySequence
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QComboBox,
                             QSpinBox, QVBoxLayout, QHBoxLayout, QSystemTrayIcon, QMenu)
from devices import discover
from battery import battery_info, battery_icon
from engine import Worker, E
from onboard import LABELS, profile, mapping, SLOTS
from game_sensor import GameSensor
from session import Session, activate_existing, autostart_path, install_autostart


class Panel(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.game_sensor = None
        self.sensor_error = ''
        self.sensor_timer = QTimer(self)
        self.sensor_timer.setSingleShot(True)
        self.sensor_timer.timeout.connect(self.apply_game_sensor)
        self.settings = QSettings('G502Control', 'Mouse')
        self.setWindowTitle('G502 Control')
        self.setWindowIcon(QIcon.fromTheme('input-mouse'))
        self.resize(1180, 826)
        self.setStyleSheet("""
            QWidget { background:#11151c; color:#e7eef6; font: 15px sans-serif }
            QLabel#title { font-size:29px; font-weight:700 }
            QLabel#accent { color:#54dbff; font-weight:600 }
            QLabel#active { color:#5ef6ac }
            QLabel#hint { color:#aab8ca; font-size:13px }
            QPushButton, QSpinBox, QComboBox { background:#222d3c; padding:7px;
                border:1px solid #354256; border-radius:7px }
            QPushButton:hover { border-color:#54dbff }
            QPushButton#start { background:#50d5ff; color:#081827; font-weight:bold; padding:14px }
            QPushButton#start:checked { background:#ffb680 }
            QLineEdit, QTableWidget, QLabel#pad { background:#19222f; border:1px solid #354256; border-radius:6px; padding:6px; gridline-color:#2b3848 }
            QHeaderView::section { color:#bcd3ec; background:#202c3b; padding:5px; border:none }
            QTableWidget::item:selected { background:#224865 }
            QPushButton:checked { color:#54dbff; border:1px solid #54dbff }
            QTableWidget QSpinBox { padding:3px }
            QWidget:disabled { color:#8191a4 }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26,24,26,24)
        layout.setSpacing(9)

        def row(*items):
            line = QHBoxLayout()
            for item in items:
                if item is None:
                    line.addStretch()
                else:
                    line.addWidget(item)
            layout.addLayout(line)

        self.sensor = SensorBar(self)
        self.sensor_path = None
        self.battery = QLabel()
        self.power = QLabel()
        self.power.setStyleSheet('font-weight:600;')
        self.memory = button(tr('Память мыши'), self.open_memory)
        row(QLabel('G502 X', objectName='title'), self.memory, None, self.battery, self.power, self.sensor)
        self.sensor.profile_changed.connect(self.show_slot)
        header = layout
        columns = QHBoxLayout()
        columns.setSpacing(22)
        header.addLayout(columns,1)
        self.diagram = Diagram()
        self.diagram.chosen.connect(self.select)
        columns.addWidget(self.diagram, 4)
        layout = QVBoxLayout()
        layout.setSpacing(10)
        columns.addLayout(layout, 7)
        self.names = {275:tr('G4  ·  Назад'), 276:tr('G5  ·  Вперёд'), **LABELS}
        self.code = 275 + self.settings.value('index',1,int)
        saved = self.settings.value('bindings')
        if saved:
            self.bindings = {int(k):v for k,v in json.loads(saved).items()}
        else:
            self.bindings = {k:dict(binding(), steps=[[],[],[]], mode=0) for k in range(275,288)}
            self.bindings[self.code] = binding(272+self.settings.value('target',0,int),
                                               self.settings.value('delay',50,int),True)
        self.profiles = Profiles(self.settings, self.bindings)
        self.library = Library(self.profiles)
        self.focus = Focus()
        self.focus.changed.connect(self.focus_changed)
        self.profile_box = QComboBox()
        self.profile_box.setMinimumContentsLength(12)
        self.profile_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile_box.activated.connect(lambda: self.pick(self.profile_box.currentData()))
        self.add_profile = button(tr('+ Профиль'), lambda:self.edit_profile(False))
        self.edit_btn = button(tr('Изменить'),lambda:self.edit_profile(True))
        self.remove_btn = button(tr('Удалить'), self.remove_profile)
        self.auto = QCheckBox(tr('Автовыбор'))
        self.auto.setChecked(self.settings.value('autoSelect',False,bool))
        self.auto.toggled.connect(self.toggle_auto)
        self.auto.setToolTip(tr('Для пользовательских профилей задаётся галочкой «Работа только в приложении». При автовыборе для остальных окон используется «Основной».'))
        self.profile_controls = [self.profile_box,self.add_profile,self.edit_btn,self.remove_btn,self.auto]
        row(QLabel(tr('Профиль'),objectName='accent'),*self.profile_controls)
        self.tabs = {}
        for code in self.names:
            tab = QPushButton()
            tab.setCheckable(True)
            tab.clicked.connect(lambda _, k=code:self.select(k))
            self.tabs[code] = tab
        self.learn = QPushButton(tr('Определить'))
        self.learn.clicked.connect(lambda: self.begin(True))
        row(QLabel(tr('Назначения'),objectName='accent'),None,*self.tabs.values(),self.learn)
        self.key = QComboBox()
        for code in range(275,288):
            self.key.addItem(self.names.get(code,tr('Кнопка {0}', code)),code)
        self.key.currentIndexChanged.connect(lambda: self.select(self.key.currentData()))
        self.undo = QPushButton(tr('Вернуть действие мыши'))
        self.undo.clicked.connect(self.undo_mapping)
        self.scope = QLabel(objectName='hint')
        row(self.key,None,self.scope,self.undo)
        self.library_bar = LibraryBar(self.library,self.assign_macro,lambda:self.select(self.code))
        layout.addWidget(self.library_bar)
        self.editor = Editor(self.edit_macro)
        self.editor.name.hide()
        self.editor.record_menu.addSeparator()
        self.editor.record_menu.addAction(tr('Записать новый макрос…'),self.record_new)
        layout.addWidget(self.editor,1)
        self.note = QLabel(objectName='hint')
        self.note.setWordWrap(True)
        row(self.note)
        self.status = QLabel(tr('Макросы выключены'))
        self.status.setWordWrap(True)
        self.counter = QLabel()
        row(self.status, self.counter)
        self.access = QPushButton(tr('Разрешить доступ к G502 X'))
        self.access.clicked.connect(self.grant)
        row(self.access)
        self.start = QPushButton(tr('Включить макросы'), objectName='start')
        self.start.setCheckable(True)
        self.start.clicked.connect(self.toggle)
        row(self.start)
        layout = header
        self.hide_button = QPushButton(tr('Свернуть в трей'))
        self.hide_button.clicked.connect(self.hide)
        self.startup = QCheckBox(tr('Автозапуск в трее'))
        self.startup.setChecked(autostart_path().exists())
        self.startup.toggled.connect(self.set_startup)
        self.startup.setToolTip(tr('При входе в KDE запустить приложение в трее и включить макросы'))
        self.restart_requested = False
        self.language_box = QComboBox()
        self.language_box.addItem(tr('Язык системы'), 'system')
        for code, name in LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(self.language_box.findData(preference(self.settings)))
        self.language_box.activated.connect(self.change_language)
        language_label = QLabel(tr('Язык'))
        language_label.setBuddy(self.language_box)
        row(self.startup, language_label, self.language_box, None, QLabel(tr('●  Назначено'),objectName='accent'), QLabel(tr('●  Выполняется'), objectName='active'),None,QLabel(tr('Esc в окне — остановка'), objectName='hint'), self.hide_button)
        self.escape = QShortcut(QKeySequence('Esc'), self)
        self.escape.activated.connect(self.stop)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu(self)
        self.tray_power = self.menu.addAction('')
        self.tray_power.setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction(tr('Открыть G502 Control'), self.restore)
        self.tray_start = self.menu.addAction(tr('Включить макросы'),lambda:self.begin(False))
        self.menu.addAction(tr('Остановить'), self.stop)
        self.menu.addSeparator()
        self.menu.addAction(tr('Выход'), QApplication.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda reason: self.restore() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.set_tray_status('G502 Control')
        self.tray.show()
        self.session = Session(self)
        self.auth = QProcess(self)
        self.auth.finished.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)
        self.device_timer = QTimer(self)
        self.device_timer.timeout.connect(lambda: self.refresh(poll_slot=True))
        self.device_timer.start(2500)
        self.pick(self.profiles.selected)

    def change_language(self, index):
        previous = preference(self.settings)
        choice = self.language_box.itemData(index)
        if choice == previous:
            return
        restart = language(os.environ, choice) != LANGUAGE
        if restart:
            answer = QMessageBox.question(
                self, tr('Язык'),
                tr('Перезапустить приложение для смены языка? Работающие макросы прервутся.'))
            if answer != QMessageBox.StandardButton.Yes:
                self.language_box.setCurrentIndex(self.language_box.findData(previous))
                return
        self.settings.setValue('language', choice)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            self.settings.setValue('language', previous)
            self.language_box.setCurrentIndex(self.language_box.findData(previous))
            QMessageBox.warning(self, tr('Язык'), tr('Не удалось сохранить язык.'))
            return
        if restart:
            self.restart_requested = True
            QApplication.quit()

    def set_startup(self,enabled):
        try:
            install_autostart(enabled)
        except OSError as exc:
            self.startup.blockSignals(True)
            self.startup.setChecked(autostart_path().exists())
            self.startup.blockSignals(False)
            self.status.setText(str(exc))

    def closeEvent(self,event):
        if self.session.timer.isActive() and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
            event.ignore()
        else:
            super().closeEvent(event)

    def toggle_auto(self, enabled):
        self.settings.setValue('autoSelect',enabled)
        self.save()
        self.refresh()

    def special_buttons(self):
        return sorted({key for buttons in self.profiles.active(self.auto.isChecked()).values()
                       for key in buttons if key in LABELS})

    def pick(self, name):
        self.profiles.selected = name
        has_rules = any(spec['apps'] for spec in self.profiles.data.values())
        self.auto.setEnabled(name == BASE and has_rules)
        if name != BASE or not has_rules:
            self.auto.setChecked(bool(self.profiles.data[name]['apps']))
        self.profile_box.clear()
        for key in self.profiles.data:
            self.profile_box.addItem(profile_label(key), key)
        self.display(name)
        self.edit_btn.setEnabled(name != BASE)
        self.remove_btn.setEnabled(name != BASE)

    def display(self, name):
        self.displayed = name
        self.profile_box.setCurrentIndex(self.profile_box.findData(name))
        spec = self.profiles.data[name]
        detail = ', '.join(spec['apps']) or (tr('По умолчанию') if name==BASE else tr('Все приложения'))
        if spec.get('dpi'):
            detail += f" · {spec['dpi']} DPI"
        if spec.get('interval'):
            detail += tr(' · {0} Гц', 1000 // spec['interval'])
        self.profile_box.setToolTip(detail)
        self.bindings = spec['bindings']
        self.set_tray_status('G502 Control • '+profile_label(name))
        self.select(self.code)

    def edit_profile(self, editing):
        dlg = ProfileDialog(self,editing)
        try:
            if dlg.exec():
                self.pick(self.profiles.selected)
                if self.profiles.data[self.displayed]['apps']:
                    self.status.setText(tr('Профиль работает только в указанных приложениях.'))
                else:
                    self.status.setText(tr('Профиль работает во всех окнах.'))
        finally:
            self.focus.unload('windows')
            self.focus.windows.disconnect(dlg.populate)
            dlg.deleteLater()

    def remove_profile(self):
        name = self.profiles.selected
        if name != BASE and QMessageBox.question(self,tr('Удаление профиля'),
                tr('Удалить «{0}» со всеми его назначениями?', name)) == QMessageBox.StandardButton.Yes:
            del self.profiles.data[name]
            self.pick(BASE)

    def focus_changed(self, app):
        if not self.worker or self.worker.detect or not self.auto.isChecked():
            return
        name = self.profiles.match(app)
        if name != self.displayed:
            self.worker.changes.put(self.variants[name])
            self.display(name)
            if self.game_sensor:
                self.sensor_timer.start(100)

    def confirm_slots(self,slots):
        details = ', '.join(tr('№{0} для {1} Гц', n, rate) for n,rate in slots)
        return QMessageBox.question(self,tr('Частота игровых профилей'),
            tr('Занять свободные заводские ячейки {0}? В них будут сохранены копии текущего профиля с другой частотой. Они останутся в памяти мыши и появятся при переключении встроенных профилей. Исходные данные будут сохранены на компьютере.', details),
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

    def apply_game_sensor(self):
        if not self.game_sensor or not self.worker or not self.worker.is_alive():
            return
        try:
            dpi,interval = self.game_sensor.switch(self.displayed)
            self.sensor_error = ''
            self.show_slot(int.from_bytes(self.game_sensor.current))
            self.set_tray_status(tr('G502 Control • {0} • {1} DPI • {2} Гц', profile_label(self.displayed), dpi, 1000 // interval))
            for item in self.sensor.slots:
                item.setChecked(item.text()==str(dpi))
            self.sensor.rate.setText(tr('Частота · {0} Гц', 1000 // interval))
        except Exception as exc:
            self.sensor_error = str(exc)

    def show_slot(self, number):
        self.memory.setText(tr('Память мыши · №{0}', number) if number else tr('Память мыши'))

    def open_memory(self):
        try:
            dialog = MemoryDialog(self)
            dialog.exec()
            dialog.deleteLater()
        except Exception as exc:
            QMessageBox.warning(self, tr('Память мыши'), str(exc))
        self.sensor.reload()

    def showEvent(self, event):
        super().showEvent(event)
        if self.sensor.isEnabled():
            self.sensor.reload()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def record_new(self):
        from recorder import Recorder
        dialog = Recorder(self)
        dialog.setWindowTitle(tr('Запись нового макроса'))
        dialog.finish.setText(tr('Далее · Название и режим'))
        if dialog.exec() and dialog.steps:
            self.library_bar.new(dialog.steps)
        dialog.deleteLater()

    def assign_macro(self,uid):
        self.library.assign(self.bindings[self.code],uid)
        self.select(self.code)

    def update_library_bar(self):
        spec = self.bindings[self.code]
        self.library_bar.load(spec,self.key.currentText().split('  ·')[0])
        if len(self.library.users(spec.get('macro_id')))>1:
            self.scope.setText(tr('Правки создадут отдельную копию'))
        else:
            self.scope.setText(tr('Правки сохраняются автоматически'))

    def edit_macro(self):
        spec = self.bindings[self.code]
        self.library.sync(spec)
        self.editor.name.setText(spec['name'])
        self.update_library_bar()
        self.save()

    def select(self, code):
        self.code = code
        self.key.blockSignals(True)
        self.key.setCurrentIndex(self.key.findData(code))
        self.key.blockSignals(False)
        self.editor.load(self.bindings[code])
        self.update_library_bar()
        self.save()
        self.refresh()

    def save(self):
        self.diagram.specs = self.bindings
        self.diagram.selected = self.code
        self.diagram.update()
        for code, tab in self.tabs.items():
            spec = self.bindings[code]
            tab.setText(f'G{code-271}' + ('  ●' if spec['enabled'] else ''))
            tab.setChecked(self.code==code)
            tab.setToolTip(spec['name'] or self.names[code])
        self.settings.setValue('index',self.code-275)
        if not self.worker:
            self.profiles.save()
        special = self.special_buttons()
        self.note.setVisible(bool(special))
        if special:
            buttons = ', '.join(f'G{k-271}' for k in special)
            scope = tr('всех связанных профилей') if self.auto.isChecked() else tr('выбранного профиля')
            self.note.setText(tr('При запуске в памяти мыши настраиваются кнопки {0} ({1}). Их прежние действия можно вернуть отдельно.', scope, buttons))

    def undo_mapping(self):
        try:
            with profile() as p:
                p.update(self.code,True)
            self.editor.enabled.setChecked(False)
            self.sensor.reload()
            self.status.setText(tr('Прежнее действие восстановлено'))
        except Exception as exc:
            self.status.setText(str(exc))

    def refresh(self, *, poll_slot=False):
        self.hide_button.setVisible(QSystemTrayIcon.isSystemTrayAvailable())
        self.tray_start.setEnabled(not self.worker)
        mouse = discover()
        path = mouse.event if mouse else None
        raw = mouse.raw if mouse else None
        special = self.key.currentData() in LABELS
        self.undo.setVisible(special)
        missing = bool((path and not os.access(path, os.R_OK)) or
                       (raw and not os.access(raw, os.R_OK | os.W_OK)))
        sensor_path = raw if raw and os.access(raw,os.R_OK | os.W_OK) else None
        self.sensor.setEnabled(bool(sensor_path and not self.game_sensor and not (self.worker and self.worker.detect)))
        self.memory.setEnabled(bool(sensor_path and not self.worker))
        self.memory.setToolTip(tr('Остановите макросы для настройки памяти.') if self.worker else
                               tr('Встроенные профили мыши, переключение G9 и настройка DPI'))
        if sensor_path != self.sensor_path:
            self.sensor_path = sensor_path
            if sensor_path and self.isVisible() and self.sensor.isEnabled():
                self.sensor.reload()
            elif not sensor_path:
                self.sensor.render(None)
        elif (poll_slot and sensor_path and self.isVisible() and self.sensor.isEnabled()
              and not self.sensor.menu.isVisible() and (mouse.wired or mouse.power('online') != '0')):
            dialog = QApplication.activeModalWidget()
            if dialog is None or isinstance(dialog, MemoryDialog):
                selection = self.sensor.check_slot(sensor_path)
                if dialog and selection:
                    dialog.observe(*selection)
        self.undo.setEnabled(bool(raw and not missing and not self.worker))
        self.access.setVisible(missing)
        self.access.setEnabled(self.auth.state() == QProcess.ProcessState.NotRunning)
        self.start.setEnabled(bool(self.worker or (path and os.access(path, os.R_OK) and not (missing and self.special_buttons()))))
        self.learn.setEnabled(bool(path and not missing and not self.worker))
        self.update_battery(mouse)

    def set_tray_status(self, text):
        self.tray_status = text
        self.tray.setToolTip((text + '\n' + self.power.text()).rstrip())

    def update_battery(self, mouse):
        text, level, charging = battery_info(mouse)
        self.power.setText(text)
        self.battery.setVisible(level is not None or charging)
        if level is not None or charging:
            self.battery.setPixmap(battery_icon(level, charging, self.devicePixelRatioF()))
        self.tray_power.setText(text)
        self.set_tray_status(self.tray_status)

    def grant(self):
        mouse = discover()
        if not mouse:
            return
        path, raw = mouse.event, mouse.raw
        args = []
        if path and not os.access(path, os.R_OK):
            args = ['-m',f'u:{os.getuid()}:r',path]
        elif raw and not os.access(raw, os.R_OK | os.W_OK):
            args = ['-m',f'u:{os.getuid()}:rw',raw]
        if args:
            self.auth.start('/usr/bin/pkexec', ['/usr/bin/setfacl', *args])
            self.access.setEnabled(False)

    def toggle(self):
        if self.worker:
            self.stop()
        else:
            self.begin(False)

    def begin(self, detect,automatic=False):
        if self.worker:
            return
        if detect and self.session.wanted:
            self.session.request(False)
        auto = self.auto.isChecked() and not detect
        self.variants = self.profiles.active(auto)
        active = self.variants[BASE if auto else self.profiles.selected]
        if not detect:
            try:
                if auto and len(self.variants)==1:
                    raise ValueError(tr('Добавьте приложение в профиль или снимите «Автовыбор».'))
                options = self.profiles.sensors(self.variants)
                personalized = any(dpi or rate for dpi,rate in options.values())
                if not any(self.variants.values()) and not personalized:
                    raise ValueError(tr('Выберите кнопку и включите «Использовать».'))
                special = set()
                for name, buttons in self.variants.items():
                    for k,v in buttons.items():
                        if not any(v['steps'][:3 if v['mode']==3 else 1]):
                            raise ValueError(tr('{0} • {1} — добавьте действие', profile_label(name), self.key.itemText(k - 275)))
                    special.update(buttons.keys() & LABELS.keys())
                if auto:
                    self.focus.load('focus')
                if special or personalized:
                    with profile() as p:
                        for k in sorted(special):
                            offset = 32 + 4*SLOTS[k]
                            if automatic and p.data[offset:offset+4] != mapping(k):
                                raise ValueError(tr('Профиль мыши изменился. Включите макросы вручную.'))
                            p.update(k)
                        if personalized:
                            confirm = (lambda _:False) if automatic else self.confirm_slots
                            self.game_sensor = GameSensor(p,options,confirm)
            except Exception as exc:
                if isinstance(exc,ValueError):
                    self.session.request(False)
                self.focus.unload("focus")
                self.status.setText(str(exc))
                self.start.setChecked(False)
                return
        if detect:
            self.sensor.setEnabled(False)
        elif special or personalized:
            self.sensor.reload()
        self.diagram.setEnabled(not detect)
        if not detect and not automatic:
            self.session.request(True)
        self.tray_start.setEnabled(False)
        self.memory.setEnabled(False)
        self.set_tray_status('G502 Control • '+profile_label(self.displayed))
        self.worker = Worker(active,detect,list(self.variants.values()))
        if auto:
            self.display(BASE)
        for control in self.profile_controls:
            control.setEnabled(False)
        for control in (self.key, self.editor, self.library_bar, self.learn, self.undo, *self.tabs.values()):
            control.setEnabled(False)
        self.start.setText(tr('Отменить') if detect else tr('Остановить макросы'))
        self.start.setChecked(True)
        self.counter.clear()
        self.worker.start()
        if self.game_sensor:
            self.sensor.setEnabled(False)
            self.sensor_timer.start(120)

    def poll(self):
        w = self.worker
        if not w:
            return
        running = set(w.repeat.jobs.copy()) if w.repeat and w.is_alive() else set()
        if running != self.diagram.running:
            self.diagram.running = running
            self.diagram.update()
        extra=''
        if self.game_sensor:
            dpi,interval=self.game_sensor.last
            extra = '  ·  '+(self.sensor_error or tr('{0} DPI · {1} Гц', dpi, 1000 // interval))
        self.status.setText(w.status if w.detect else w.status+'  ·  '+profile_label(self.displayed)+extra)
        if w.repeat:
            self.counter.setText(tr('Назначений   {0}     Кликов   {1}', len(w.bindings), w.repeat.count))
        if not w.is_alive():
            if w.result:
                self.select(w.result)
                self.settings.setValue('index', self.key.currentIndex())
            self.focus.unload('focus')
            if self.game_sensor:
                self.sensor_timer.stop()
                try:
                    self.game_sensor.switch()
                except Exception as exc:
                    self.restore_error = tr('Не удалось вернуть параметры мыши. {0}', exc)
                    self.status.setText(self.restore_error)
                self.game_sensor = None
                self.sensor_error = ''
                if self.isVisible():
                    self.sensor.reload()
            self.worker = None
            for control in self.profile_controls:
                control.setEnabled(True)
            self.pick(self.profiles.selected)
            self.diagram.setEnabled(True)
            if w.detect and self.sensor_path:
                self.sensor.reload()
            for control in (self.key, self.editor, self.library_bar, *self.tabs.values()):
                control.setEnabled(True)
            self.start.setChecked(False)
            self.start.setText(tr('Включить макросы'))
            self.refresh()

    def stop(self):
        if not self.worker or not self.worker.detect:
            self.session.request(False)
        self.restore_error = ''
        self.pause_worker()
        if not self.restore_error:
            self.status.setText(tr('Макросы выключены'))
        self.set_tray_status(tr('G502 Control • Макросы выключены'))

    def pause_worker(self):
        if self.worker:
            self.worker.stop.set()
            self.worker.join(6)
            self.poll()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    install_qt_translations(app)
    lock = QLockFile(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation) + '/g502-control.lock')
    if not lock.tryLock(0):
        if '--tray' not in sys.argv:
            activate_existing()
        sys.exit(0)
    window = Panel()
    app.aboutToQuit.connect(window.session.close)
    signal.signal(signal.SIGTERM,lambda *_:app.quit())
    window.session.start('--tray' in sys.argv)
    if '--paused' in sys.argv:
        window.session.request(False)
    result = app.exec()
    if window.restart_requested:
        # aboutToQuit has stopped the worker and closed the session socket.
        args = [arg for arg in sys.orig_argv if arg not in ('--tray', '--paused')]
        if not window.session.wanted:
            args.append('--paused')
        lock.unlock()
        os.execv(sys.executable, args)
    sys.exit(result)
