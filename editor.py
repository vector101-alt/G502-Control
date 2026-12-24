from i18n import tr
from PyQt6.QtWidgets import (QPushButton, QLabel, QVBoxLayout, QMenu,
                             QTableWidget, QTableWidgetItem, QHeaderView, QSpinBox,
                             QAbstractItemView, QComboBox, QLineEdit, QCheckBox, QWidget)
from evdev import ecodes as E
from macros import MODES, STAGES

from actions import MOUSE, MODS, KEYS, label, button, line
from recorder import Recorder


class Editor(QWidget):
    def __init__(self, changed):
        super().__init__()
        self.changed = changed
        self.spec = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.enabled = QCheckBox(tr('Использовать'))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr('Название макроса'))
        self.name.setMaxLength(40)
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.phase = QComboBox()
        self.phase.addItems(STAGES)
        line(layout, self.enabled, self.name, self.mode, self.phase)
        self.enabled.toggled.connect(self.edit)
        self.name.textEdited.connect(self.edit)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.phase.currentIndexChanged.connect(self.render)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr('Действие'), tr('Зажать, мс'), tr('Пауза, мс')])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1,132)
        self.table.setColumnWidth(2,132)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setMinimumHeight(145)
        layout.addWidget(self.table)
        self.action = QComboBox()
        for code in MOUSE:
            self.action.addItem(label([code]), [code])
        for code in (E.KEY_C,E.KEY_V,E.KEY_X,E.KEY_Z,E.KEY_A):
            self.action.addItem(label([29,code]), [29,code])
        for code in MODS:
            self.action.addItem(label([code]), [code])
        for code in sorted(set(KEYS.values()),key=lambda k: label([k])):
            self.action.addItem(label([code]), [code])
        self.action.insertSeparator(self.action.count())
        self.action.addItem(tr('Клавиатура…'),None)
        self.action.activated.connect(self.choose_action)
        self.last_action = 0
        self.keyboard_button = button(tr('Клавиатура'),self.keyboard)
        self.table.cellDoubleClicked.connect(lambda row,col:self.keyboard(row) if col==0 else None)
        self.record_button = QPushButton(tr('● Запись'))
        self.record_menu = QMenu(self.record_button)
        self.record_menu.addAction(tr('Добавить в конец'),lambda:self.record(False))
        self.record_menu.addAction(tr('Заменить шаги'),lambda:self.record(True))
        self.record_menu.setStyleSheet('QMenu::item {padding:9px 18px} QMenu::item:selected {background:#214862} QMenu::item:disabled {color:#738196}')
        self.record_button.setAutoDefault(False)
        self.record_button.setMenu(self.record_menu)
        line(layout, self.action, button(tr('+ Шаг'), self.add), self.keyboard_button, self.record_button,
             None, button('↑',lambda:self.move(-1)), button('↓',lambda:self.move(1)),
             button(tr('Удалить'), self.remove))
        self.info = QLabel(objectName='hint')
        layout.addWidget(self.info)

    def load(self, spec):
        self.spec = None
        self.enabled.setChecked(spec['enabled'])
        self.name.setText(spec['name'])
        self.mode.setCurrentIndex(spec['mode'])
        self.phase.setCurrentIndex(0)
        self.spec = spec
        self.render()

    def edit(self):
        if self.spec is not None:
            self.spec.update(enabled=self.enabled.isChecked(), name=self.name.text(), mode=self.mode.currentIndex())
            self.summary()
            self.changed()

    def mode_changed(self):
        if self.spec is not None:
            self.phase.setCurrentIndex(0)
            self.edit()
            self.render()

    def summary(self):
        steps = self.steps()
        total = sum(d+g for _,d,g in steps)
        text = tr('Шагов {0}   ·   Цикл {1} мс', len(steps), total)
        if len(steps)==1 and steps[0][0][-1] in MOUSE and self.spec['mode'] in (1,2):
            text += tr('   ·   ≈ {0:.1f} кликов/с', 1000 / total)
        self.info.setText(text if steps else tr('Добавьте шаг или запишите действия.'))

    def steps(self):
        return self.spec['steps'][self.phase.currentIndex()]

    def render(self, selected=0):
        if self.spec is None:
            return
        self.phase.setVisible(self.spec['mode']==3)
        dest = tr('фазы «{0}»', self.phase.currentText()) if self.spec['mode']==3 else tr('макроса')
        self.record_menu.actions()[0].setText((tr('Добавить в конец ') if self.steps() else tr('Записать шаги '))+dest)
        self.record_menu.actions()[1].setText(tr('Заменить шаги ')+dest)
        self.record_menu.actions()[1].setEnabled(bool(self.steps()))
        self.table.setRowCount(0)
        for i, step in enumerate(self.steps()):
            self.table.insertRow(i)
            self.table.setItem(i, 0, QTableWidgetItem(label(step[0])))
            for col in (1,2):
                field = QSpinBox()
                field.setRange(10 if col==1 else 0,60000)
                field.setValue(step[col])
                field.valueChanged.connect(lambda value, s=step, c=col:self.change(s,c,value))
                self.table.setCellWidget(i,col,field)
        self.table.selectRow(min(selected,len(self.steps())-1))
        self.summary()

    def change(self, step, col, value):
        step[col] = value
        self.edit()

    def append(self, steps):
        if steps:
            self.steps().extend(steps)
            self.enabled.setChecked(True)
            self.render(len(self.steps())-1)
            self.edit()

    def add(self):
        self.append([[self.action.currentData(),25,25]])

    def choose_action(self,index):
        if self.action.itemData(index) is None:
            self.action.setCurrentIndex(self.last_action)
            self.keyboard()
        else:
            self.last_action=index

    def keyboard(self,row=None):
        dialog = Recorder(self,self.steps(),recording=False)
        if row is not None:
            dialog.table.selectRow(row)
        if dialog.exec() and self.steps()!=dialog.steps:
            empty = not self.steps()
            self.steps()[:] = dialog.steps
            if empty and dialog.steps:
                self.enabled.setChecked(True)
            elif not any(self.spec['steps']):
                self.enabled.setChecked(False)
            self.render(dialog.table.currentRow())
            self.edit()
        dialog.deleteLater()

    def record(self,replace=False):
        dialog = Recorder(self)
        target = self.phase.currentText() if self.spec['mode']==3 else self.name.text() or tr('Текущий макрос')
        dialog.setWindowTitle((tr('Замена шагов') if replace else tr('Добавление в конец'))+' · '+target)
        dialog.finish.setText(tr('Заменить шаги') if replace else tr('Добавить в конец'))
        if dialog.exec() and dialog.steps:
            if replace:
                self.steps().clear()
            self.append(dialog.steps)
        dialog.deleteLater()

    def remove(self):
        i = self.table.currentRow()
        if i >= 0:
            self.steps().pop(i)
            if not any(self.spec['steps']):
                self.enabled.setChecked(False)
            self.render(i)
            self.edit()

    def move(self, delta):
        i = self.table.currentRow()
        j = i + delta
        steps = self.steps()
        if i >= 0 and 0 <= j < len(steps):
            steps.insert(j,steps.pop(i))
            self.render(j)
            self.edit()
