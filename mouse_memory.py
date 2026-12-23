"""Five onboard G502 X profiles. Preserve assignments and unknown firmware fields."""
from dataclasses import dataclass, replace
from time import sleep
from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QGridLayout,
                             QLabel, QRadioButton, QSpinBox, QVBoxLayout)
from editor import button, line
from onboard import backup_sectors, checked, profile, seal
from sensor import DeviceSensor, decode, encode

DIRECTORY = bytes(2)
SLOTS = tuple(i.to_bytes(2) for i in range(1, 6))


def enabled_slots(directory):
    checked(directory)
    enabled = set()
    for i, sector in enumerate(SLOTS):
        entry = directory[4*i:4*i+4]
        if entry[:2] != sector or entry[2] not in (0, 1):
            raise ValueError('Неизвестный формат списка профилей.')
        if entry[2]:
            enabled.add(sector)
    return enabled


def directory_for(directory, enabled):
    if not enabled or not enabled.issubset(SLOTS):
        raise ValueError('Оставьте хотя бы один профиль включённым.')
    data = bytearray(checked(directory)[:-2])
    for i, sector in enumerate(SLOTS):
        data[4*i+2] = int(sector in enabled)
    return seal(data)


@dataclass
class Memory:
    folder: Path
    active: bytes
    directory: bytes
    data: dict

    @classmethod
    def read(cls, p):
        directory = p.read(DIRECTORY)
        if p.sector not in enabled_slots(directory):
            raise ValueError('Текущий профиль отключён. Проверьте настройки мыши.')
        data = {s: p.data if s == p.sector else p.read(s) for s in SLOTS}
        if p.call(4)[:2] != p.sector:
            raise ValueError('Профиль изменился. Нажмите «Обновить».')
        return cls(p.folder, p.sector, directory, data)

    def apply(self, p, limits, enabled, target, settings):
        final = directory_for(self.directory, enabled)
        if target not in enabled:
            raise ValueError('Выберите включённый профиль для работы.')
        changes = []
        for sector in SLOTS:
            old = self.data[sector]
            new = encode(old, settings[sector], limits)
            if new != old:
                changes.append((sector, old, new))
        if p.folder != self.folder or Memory.read(p) != self:
            raise ValueError('Настройки мыши изменились. Нажмите «Обновить».')
        backups = changes.copy()
        if final != self.directory:
            backups.append((DIRECTORY, self.directory, final))
        if backups:
            backup_sectors(p, backups, 'profiles')

        current = self.active
        directory = self.directory

        def write(sector, before, after):
            if p.read(sector) != before or p.call(4)[:2] != current:
                raise ValueError('Профиль изменился. Проверьте память кнопкой «Обновить».')
            p.write_verified(sector, after)

        for sector, before, after in changes:
            write(sector, before, after)
        if current != target:
            # Keep the old profile enabled until the device confirms the new one.
            if target not in enabled_slots(directory):
                interim = directory_for(directory, enabled | {current})
                write(DIRECTORY, directory, interim)
                directory = interim
            if p.call(4)[:2] != current or p.read(DIRECTORY) != directory:
                raise ValueError('Список профилей изменился. Нажмите «Обновить».')
            p.call(3, target)
            if p.call(4)[:2] != target:
                raise RuntimeError('Мышь не подтвердила переключение профиля.')
            current = target
        if directory != final:
            write(DIRECTORY, directory, final)
        if p.call(4)[:2] != target:
            raise RuntimeError('Активный профиль изменился. Нажмите «Обновить».')
        if target != self.active or any(s == target for s, _, _ in changes):
            index = settings[target].default
            p.call(12, bytes([index]))
            for _ in range(4):
                if p.call(11)[0] == index:
                    return
                sleep(.06)
            raise RuntimeError('Настройки записаны. Проверьте текущую ступень DPI.')


def simple_dpi(settings, main, aim):
    levels = list(settings.levels)
    start, shift = settings.default, settings.shift
    if start == shift and main != aim:
        # Keep the unchanged role on its original level when possible.
        moving_main = aim == levels[start]
        value = main if moving_main else aim
        candidates = [i for i in range(5) if i != start]
        other = min(candidates, key=lambda i: abs(levels[i] - value))
        if moving_main:
            start = other
        else:
            shift = other
    levels[start], levels[shift] = main, aim
    return replace(settings, levels=tuple(levels), default=start, shift=shift)


class MemoryDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('G502 X • Профили мыши')
        self.setStyleSheet('''
            QRadioButton::indicator {width:15px; height:15px; border-radius:9px;
                                     border:2px solid #53667c; background:#19222f}
            QRadioButton::indicator:checked {background:#54dbff; border:2px solid #54dbff}
            QRadioButton::indicator:disabled {background:#11151c; border-color:#303948}
            QCheckBox::indicator {width:16px; height:16px}
            QCheckBox::indicator:unchecked {background:#19222f; border:1px solid #71849a; border-radius:3px}
        ''')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        self.current = QLabel(objectName='accent')
        line(layout, QLabel('Память мыши', objectName='title'), None, self.current)
        layout.addWidget(QLabel('G9 переключает включённые профили. Отключение сохраняет их настройки.'))
        self.advanced = button('Расширенные настройки', self.toggle_view)
        self.advanced.setCheckable(True)
        line(layout, self.advanced, None)
        self.simple = {}
        self.basic_fields = []
        self.extra_fields = []
        grid = QGridLayout()
        grid.setSpacing(9)
        layout.addLayout(grid)
        self.active = QButtonGroup(self)
        self.rows = {}
        for col, title in enumerate(['Профиль', 'Активный', 'Основной DPI', 'DPI прицела',
                                     *[f'DPI {n}' for n in range(1, 6)], 'При старте', 'Прицел']):
            label = QLabel(title, objectName='hint')
            grid.addWidget(label, 0, col)
            if col >= 2:
                (self.basic_fields if col < 4 else self.extra_fields).append(label)
        for i, sector in enumerate(SLOTS, 1):
            check = QCheckBox(f'№ {i}')
            radio = QRadioButton()
            radio.setAccessibleName(f'Сделать профиль №{i} активным')
            self.active.addButton(radio, i)
            check.toggled.connect(radio.setEnabled)
            pair = self.simple[sector] = (QSpinBox(), QSpinBox())
            for field, role in zip(pair, ('Основной DPI', 'DPI прицела')):
                field.setAccessibleName(f'Профиль №{i}, {role}')
                field.valueChanged.connect(self.update_hint)
            self.basic_fields.extend(pair)
            boxes = [QSpinBox() for _ in range(5)]
            default, shift = QComboBox(), QComboBox()
            for combo in (default, shift):
                combo.addItems([''] * 5)
                combo.setMinimumWidth(102)
            self.rows[sector] = (check, radio, boxes, default, shift)
            self.extra_fields.extend([*boxes, default, shift])
            for col, widget in enumerate([check, radio, *pair, *boxes, default, shift]):
                grid.addWidget(widget, i, col)
            for j, field in enumerate(boxes):
                field.setAccessibleName(f'Профиль №{i}, ступень DPI {j+1}')
                field.valueChanged.connect(lambda value, s=sector, n=j: self.update_level(s, n, value))
        for field in self.extra_fields:
            field.hide()
        self.hint = QLabel(objectName='hint')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.save = button('Применить', self.apply)
        self.save.setObjectName('start')
        line(layout, button('Обновить', self.reload), None, button('Закрыть', self.reject), self.save)
        self.load()

    def read_row(self, sector):
        _, _, boxes, default, shift = self.rows[sector]
        return replace(decode(self.snapshot.data[sector], 0),
                       levels=tuple(box.value() for box in boxes),
                       default=default.currentIndex(), shift=shift.currentIndex())

    def sync_simple(self):
        for sector, (main, aim) in self.simple.items():
            settings = self.read_row(sector)
            for field, index in ((main, settings.default), (aim, settings.shift)):
                field.blockSignals(True)
                field.setRange(self.limits.low, self.limits.high)
                field.setSingleStep(self.limits.step)
                field.setValue(settings.levels[index])
                field.blockSignals(False)

    def toggle_view(self):
        advanced = self.advanced.isChecked()
        if advanced:
            for sector, (main, aim) in self.simple.items():
                values = simple_dpi(self.read_row(sector), main.value(), aim.value())
                _, _, boxes, default, shift = self.rows[sector]
                for box, value in zip(boxes, values.levels):
                    box.setValue(value)
                default.setCurrentIndex(values.default)
                shift.setCurrentIndex(values.shift)
        else:
            self.sync_simple()
        for field in self.basic_fields:
            field.setVisible(not advanced)
        for field in self.extra_fields:
            field.setVisible(advanced)
        self.advanced.setText('Основные настройки' if advanced else 'Расширенные настройки')
        self.update_hint()
        QTimer.singleShot(0, self.adjustSize)

    def update_hint(self):
        hint = f'От {self.limits.low} до {self.limits.high} DPI с шагом {self.limits.step}. '
        if self.advanced.isChecked():
            hint += 'G7 и G8 переключают ступени при стандартном назначении.'
        else:
            hint += 'Основной DPI включается при выборе профиля, прицел — при удержании G6.'
            for sector, (main, aim) in self.simple.items():
                old = self.read_row(sector)
                if old.default == old.shift and main.value() != aim.value():
                    hint += ' Для разделения значений будет использована ближайшая другая ступень. Проверьте её в расширенных настройках.'
                    break
        self.hint.setText(hint)

    def update_level(self, sector, index, value):
        for combo in self.rows[sector][-2:]:
            combo.setItemText(index, f'{index+1} · {value}')

    def load(self):
        with profile() as p:
            dev = DeviceSensor(p)
            snapshot = Memory.read(p)
            dpi, _ = dev.live()
        lim = dev.limits
        enabled = enabled_slots(snapshot.directory)
        self.current.setText(f'Сейчас №{int.from_bytes(snapshot.active)}  ·  {dpi} DPI')
        for s, (check, radio, boxes, default, shift) in self.rows.items():
            settings = decode(snapshot.data[s], 0)
            lim.validate(settings)
            check.setChecked(s in enabled)
            radio.setEnabled(s in enabled)
            if s == snapshot.active:
                radio.setChecked(True)
            for field, value in zip(boxes, settings.levels):
                field.setRange(lim.low, lim.high)
                field.setSingleStep(lim.step)
                field.setValue(value)
            default.setCurrentIndex(settings.default)
            shift.setCurrentIndex(settings.shift)
        self.snapshot, self.limits = snapshot, lim
        self.sync_simple()
        self.update_hint()
        self.status.setText('Перед записью приложение сохранит резервную копию изменяемых данных.')
        self.save.setEnabled(True)

    def observe(self, sector, index):
        if sector != self.snapshot.active:
            self.current.setText(f'Сейчас №{int.from_bytes(sector)}')
            self.status.setText('Профиль переключён. Нажмите «Обновить», чтобы перечитать память и сбросить правки.')
            self.save.setEnabled(False)
        elif index in range(5):
            dpi = decode(self.snapshot.data[sector], index).levels[index]
            self.current.setText(f'Сейчас №{int.from_bytes(sector)}  ·  {dpi} DPI')

    def reload(self):
        self.save.setEnabled(False)
        try:
            self.load()
        except Exception as exc:
            self.status.setText(str(exc))

    def apply(self):
        enabled = set()
        settings = {}
        for s, (check, radio, boxes, default, shift) in self.rows.items():
            if check.isChecked():
                enabled.add(s)
            settings[s] = self.read_row(s)
            if not self.advanced.isChecked():
                main, aim = self.simple[s]
                settings[s] = simple_dpi(settings[s], main.value(), aim.value())
        try:
            target = self.active.checkedId().to_bytes(2)
            if target not in enabled:
                raise ValueError('Оставьте хотя бы один профиль включённым и выберите его в столбце «Активный».')
            for value in settings.values():
                self.limits.validate(value)
            self.save.setEnabled(False)
            with profile() as p:
                self.snapshot.apply(p, self.limits, enabled, target, settings)
            self.load()
            self.status.setText('Настройки подтверждены мышью.')
        except Exception as exc:
            self.status.setText(str(exc))
