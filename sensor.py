"""Sensor controls for the five onboard DPI slots on the G502 X LS."""
from i18n import tr
from binascii import crc_hqx
from dataclasses import dataclass, replace
from struct import unpack_from, pack
from time import sleep

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QDialog, QLabel, QVBoxLayout, QGridLayout, QSpinBox,
                             QMenu, QButtonGroup, QRadioButton, QWidget, QHBoxLayout, QPushButton, QMessageBox)
from editor import button, line
from onboard import Hidpp, profile, checked


@dataclass(frozen=True)
class Sensor:
    levels: tuple
    active: int
    default: int
    shift: int
    interval: int


@dataclass(frozen=True)
class Limits:
    low: int
    high: int
    step: int
    intervals: tuple

    def validate(self, settings):
        if settings.interval not in self.intervals:
            raise ValueError(tr('Мышь не поддерживает эту частоту.'))
        if len(settings.levels) != 5 or any(i not in range(5) for i in
                (settings.active, settings.default, settings.shift)):
            raise ValueError(tr('Выберите ступени DPI.'))
        for v in settings.levels:
            if not self.low <= v <= self.high or (v-self.low) % self.step:
                raise ValueError(tr('Допустимый диапазон {0}–{1} DPI с шагом {2}.', self.low, self.high, self.step))


def feature(p, number):
    dev = Hidpp(p.stream)
    dev.feature = dev.call(0, number.to_bytes(2))[0]
    if not dev.feature:
        raise RuntimeError(tr('Мышь не поддерживает настройку сенсора.'))
    return dev


def capabilities(dpi, rate):
    low, encoded, high = unpack_from('>3H', dpi, 1)
    step = encoded & 0x1fff
    intervals = tuple(i for i in (1,2,4,8) if rate & (1 << (i-1)))
    if not (encoded & 0xe000 == 0xe000 and step and 0 < low < high and intervals):
        raise RuntimeError(tr('Неизвестный формат параметров сенсора.'))
    return Limits(low, high, step, intervals)


def decode(data, active):
    interval, default, shift, *levels = unpack_from('<3B5H', checked(data))
    return Sensor(tuple(levels), active, default, shift, interval)


def encode(data, settings, limits):
    limits.validate(settings)
    header = pack('<3B5H', settings.interval, settings.default, settings.shift, *settings.levels)
    body = header + checked(data)[13:-2]
    return body + crc_hqx(body, 65535).to_bytes(2)


class DeviceSensor:
    def __init__(self, p):
        self.p = p
        self.dpi = feature(p, 0x2201)
        self.rate = feature(p, 0x8060)
        self.limits = capabilities(self.dpi.call(1), self.rate.call(0)[0])
        self.settings = decode(p.data, p.call(11)[0])
        self.limits.validate(self.settings)

    def live(self):
        return int.from_bytes(self.dpi.call(2)[1:3]), self.rate.call(1)[0]

    def apply(self, expected, settings):
        p = self.p
        if expected != (p.folder, p.data) or p.call(4)[:2] != p.sector:
            raise RuntimeError(tr('Профиль изменился. Нажмите «Обновить».'))
        new = encode(p.data, settings, self.limits)
        p.commit(new)
        if p.call(4)[:2] != p.sector:
            raise RuntimeError(tr('Профиль переключён. Нажмите «Обновить».'))
        if p.call(11)[0] != settings.active or self.live()[0] != settings.levels[settings.active]:
            p.call(12, bytes([settings.active]))
        for _ in range(4):
            if self.live() == (settings.levels[settings.active], settings.interval) and p.call(11)[0] == settings.active:
                return
            sleep(.06)
        raise RuntimeError(tr('Профиль сохранён, но текущие параметры отличаются. Нажмите «Обновить».'))


class SensorDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr('G502 X • Настройки DPI'))
        self.setMinimumWidth(570)
        self.setStyleSheet("""
            QRadioButton::indicator {width:15px; height:15px; border-radius:9px;
                                     border:2px solid #53667c; background:#19222f}
            QRadioButton::indicator:checked {background:#54dbff; border-color:#227292}
            QRadioButton::indicator:hover {border-color:#54dbff}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22,20,22,20)
        layout.setSpacing(12)
        self.title = QLabel(objectName='accent')
        line(layout, QLabel(tr('Настройки DPI'),objectName='title'),None,self.title)
        self.range = QLabel(objectName='hint')
        layout.addWidget(self.range)
        grid = QGridLayout()
        layout.addLayout(grid)
        for col, title in enumerate([tr('Ступень'),'DPI',tr('Сейчас'),tr('При старте'),tr('Прицел')]):
            grid.addWidget(QLabel(title,objectName='hint'),0,col)
        self.groups = [QButtonGroup(self) for _ in range(3)]
        self.boxes = []
        for i in range(5):
            grid.addWidget(QLabel(str(i+1)),i+1,0)
            field = QSpinBox()
            field.setMinimumWidth(125)
            self.boxes.append(field)
            grid.addWidget(field,i+1,1)
            for col, group in enumerate(self.groups,2):
                radio = QRadioButton()
                radio.setAccessibleName(tr('Ступень {0}, {1}', i + 1, grid.itemAtPosition(0, col).widget().text()))
                group.addButton(radio,i)
                grid.addWidget(radio,i+1,col)
        self.hint = QLabel(objectName='hint')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.undo = button(tr('Отменить правку'),self.revert)
        self.undo.setEnabled(False)
        self.apply_btn = button(tr('Применить'),self.apply)
        self.apply_btn.setObjectName('start')
        line(layout,button(tr('Обновить'),self.reload),self.undo,None,button(tr('Закрыть'),self.reject),self.apply_btn)
        self.load()

    def load(self):
        with profile() as p:
            dev = DeviceSensor(p)
            live, _ = dev.live()
            self.snapshot = p.folder, p.data
            self.current = dev.settings
            lim = dev.limits
            self.title.setText(tr('Профиль {0}   •   {1} DPI', int.from_bytes(p.sector), live))
            self.range.setText(tr('{0}–{1} DPI   ·   Шаг {2}', lim.low, lim.high, lim.step))
            for box in self.boxes:
                box.setRange(lim.low, lim.high)
                box.setSingleStep(lim.step)
            self.fill(self.current)
            hint = tr('«Сейчас» переключает ступень. Остальные изменения сохраняются в памяти мыши.')
            if p.data[48:50] != bytes.fromhex('9007'):
                hint += tr(' Для прицела верните исходное действие G6.')
            self.hint.setText(hint)
            self.status.setText(tr('Настройки прочитаны с мыши.'))

    def fill(self, settings):
        for box, value in zip(self.boxes, settings.levels):
            box.setValue(value)
        for group, i in zip(self.groups,(settings.active,settings.default,settings.shift)):
            group.button(i).setChecked(True)

    def reload(self):
        self.undo.setEnabled(False)
        try:
            self.load()
        except Exception as exc:
            self.status.setText(str(exc))

    def revert(self):
        self.fill(self.previous)
        self.status.setText(tr('Предыдущие значения выбраны. Нажмите «Применить» для возврата.'))

    def apply(self):
        settings = Sensor(tuple(b.value() for b in self.boxes),
                          *(g.checkedId() for g in self.groups),self.current.interval)
        try:
            with profile() as p:
                device = DeviceSensor(p)
                previous = device.settings
                device.apply(self.snapshot, settings)
            self.undo.setEnabled(False)
            self.load()
            if self.snapshot[0] != p.folder or self.current != settings:
                raise RuntimeError(tr('Профиль изменился. Проверьте значения.'))
            if previous != settings:
                self.previous = previous
                self.undo.setEnabled(True)
            self.status.setText(tr('Мышь подтвердила настройки DPI.'))
        except Exception as exc:
            self.status.setText(str(exc))


class SensorBar(QWidget):
    """Quick DPI selection and an independent polling-rate menu."""
    profile_changed = pyqtSignal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.snapshot = None
        self.selection = None
        self.setStyleSheet('QPushButton:checked {background:#153446;color:#54dbff;border:1px solid #54dbff}')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(5)
        self.edit = button('DPI ⚙', self.open_editor)
        self.edit.setToolTip(tr('Настроить ступени DPI, стартовую чувствительность и прицел'))
        layout.addWidget(self.edit)
        self.slots = []
        for i in range(5):
            item = button('—', lambda index=i:self.change(active=index))
            item.setCheckable(True)
            item.setMinimumWidth(60)
            layout.addWidget(item)
            self.slots.append(item)
        layout.addSpacing(10)
        self.rate = QPushButton(tr('Частота'))
        self.rate.setMinimumWidth(165)
        self.rate.setToolTip(tr('Частота опроса сохраняется в текущем профиле мыши'))
        self.menu = QMenu(self.rate)
        self.rate.setMenu(self.menu)
        layout.addWidget(self.rate)
        self.render(None)

    def render(self, device):
        self.menu.clear()
        if device is None:
            self.snapshot = None
            self.selection = None
            self.profile_changed.emit(0)
            self.rate.setText(tr('Частота'))
            self.rate.setEnabled(False)
            for item in self.slots:
                item.setEnabled(False)
                item.setText('—')
                item.setChecked(False)
            return
        current = device.settings
        live, interval = device.live()
        self.snapshot = device.p.folder, device.p.data
        self.selection = device.p.sector, current.active
        self.profile_changed.emit(int.from_bytes(device.p.sector))
        for i, item in enumerate(self.slots):
            item.setEnabled(True)
            item.setText(str(current.levels[i]))
            item.setChecked(i == current.active)
            roles = [tr('Ступень {0}', i + 1)]
            if i == current.default:
                roles.append(tr('при старте'))
            if i == current.shift:
                roles.append(tr('прицел'))
            if i == current.active:
                roles.append(tr('сейчас {0} DPI', live))
            item.setToolTip(' · '.join(roles))
        self.rate.setEnabled(True)
        self.rate.setText(tr('Частота · {0} Гц', 1000 // interval))
        for ms in device.limits.intervals:
            action = self.menu.addAction(tr('{0} Гц', 1000 // ms))
            action.setCheckable(True)
            action.setChecked(ms==interval)
            action.triggered.connect(lambda _, value=ms:self.change(interval=value))

    def check_slot(self, path):
        # Poll only the active sector and DPI index. Read flash on changes.
        try:
            with open(path, 'r+b', buffering=0) as stream:
                dev = Hidpp(stream)
                dev.feature = dev.call(0, bytes.fromhex('8100'), timeout=.15)[0]
                if not dev.feature:
                    return
                sector = dev.call(4, timeout=.15)[:2]
                index = dev.call(11, timeout=.15)[0]
            if int.from_bytes(sector) in range(1, 6) and index in range(5):
                if (sector, index) != self.selection:
                    self.reload()
                return sector, index
        except (OSError, RuntimeError):
            return

    def reload(self):
        try:
            with profile() as p:
                self.render(DeviceSensor(p))
            self.edit.setToolTip(tr('Настроить ступени DPI, стартовую чувствительность и прицел'))
        except Exception as exc:
            self.render(None)
            self.edit.setToolTip(str(exc))

    def open_editor(self):
        try:
            dialog = SensorDialog(self)
            dialog.exec()
            dialog.deleteLater()
        except Exception as exc:
            QMessageBox.warning(self,tr('Настройки DPI'),str(exc))
        self.reload()

    def change(self, **fields):
        try:
            with profile() as p:
                device = DeviceSensor(p)
                if self.snapshot != (p.folder, p.data):
                    raise RuntimeError(tr('Профиль мыши изменился. Проверьте обновлённые значения и повторите выбор.'))
                updated = replace(device.settings, **fields)
                if updated != device.settings:
                    device.apply(self.snapshot, updated)
        except Exception as exc:
            QMessageBox.warning(self,'G502 X',str(exc))
        self.reload()
