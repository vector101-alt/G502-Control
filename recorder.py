"""Edit a private copy of a sequence; physical input is local to this dialog."""
from i18n import tr
from copy import deepcopy
from time import monotonic
from PyQt6.QtCore import Qt, QEvent, QTimer
from PyQt6.QtWidgets import (QDialog, QLabel, QPushButton, QVBoxLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QSpinBox, QAbstractItemView, QCheckBox)
from evdev import ecodes as E
from actions import KEYS, MODS, MOUSE, label, button, line
from keyboard_view import Keyboard, MODIFIERS

FLAGS = (Qt.KeyboardModifier.ControlModifier,Qt.KeyboardModifier.ShiftModifier,
         Qt.KeyboardModifier.AltModifier,Qt.KeyboardModifier.MetaModifier)
PAD_KEYS = {ord(str(i)):E.ecodes['KEY_KP'+str(i)] for i in range(10)}
PAD_KEYS.update({Qt.Key.Key_Enter:E.KEY_KPENTER,Qt.Key.Key_Plus:E.KEY_KPPLUS,
                 Qt.Key.Key_Minus:E.KEY_KPMINUS,Qt.Key.Key_Asterisk:E.KEY_KPASTERISK,
                 Qt.Key.Key_Slash:E.KEY_KPSLASH,Qt.Key.Key_Period:E.KEY_KPDOT,Qt.Key.Key_Comma:E.KEY_KPDOT})
PHYSICAL = {**KEYS,Qt.Key.Key_CapsLock:E.KEY_CAPSLOCK,Qt.Key.Key_NumLock:E.KEY_NUMLOCK,
            Qt.Key.Key_ScrollLock:E.KEY_SCROLLLOCK,Qt.Key.Key_Pause:E.KEY_PAUSE,
            Qt.Key.Key_Menu:E.KEY_MENU, Qt.Key.Key_Backtab:E.KEY_TAB}
for symbol,key in zip('!@#$%^&*()_+{}|:"<>?~','1234567890-=[]\\;\',./`'):
    PHYSICAL[ord(symbol)] = KEYS[ord(key)]


class Recorder(QDialog):
    def __init__(self,parent,steps=None,recording=True):
        super().__init__(parent)
        self.setWindowTitle(tr('Действия макроса'))
        self.resize(1060,758)
        self.editing = steps is not None
        self.steps = deepcopy(steps or [])
        self.pending = self.last = None
        self.sticky = []
        self.recording = False
        self.setStyleSheet("""
            QLabel#heading {font-size:21px;font-weight:650}
            QPushButton#recording:checked {background:#432735;color:#ff9caa;border-color:#a44c60}
            QLabel#pad {color:#b4d7ed;border:1px dashed #536b83;padding:8px}
            QTableWidget::item {padding:3px}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(20,18,20,18)
        root.setSpacing(10)
        self.rec = QPushButton(objectName='recording')
        self.rec.setCheckable(True)
        self.rec.clicked.connect(self.set_recording)
        self.timing = QCheckBox(tr('Записывать интервалы'))
        self.timing.setChecked(True)
        self.timing.toggled.connect(self.break_timing)
        self.ru = QCheckBox(tr('Русские буквы'))
        line(root,QLabel(tr('Действия макроса'),objectName='heading'),None,self.ru,self.timing,self.rec)
        self.keyboard = Keyboard()
        self.keyboard.tapped.connect(self.tap)
        self.ru.toggled.connect(self.keyboard.translate_caps)
        self.ru.setToolTip(tr('Меняет подписи клавиш. Раскладка в системе остаётся прежней.'))
        root.addWidget(self.keyboard,3)
        self.pad = QLabel(tr('Нажмите здесь любой кнопкой мыши'),objectName='pad')
        self.pad.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pad.installEventFilter(self)
        self.pad.setToolTip(tr('Во время записи нажмите здесь ЛКМ, ПКМ или СКМ'))
        self.single = button(tr('Отдельным шагом'),self.modifier_step)
        self.single.setEnabled(False)
        self.tip = QLabel(objectName='hint')
        line(root,self.tip,self.single,None,*(button(name,lambda c=c:self.tap(c)) for c,name in MOUSE.items()),self.pad)
        self.table = QTableWidget(0,3)
        self.table.setHorizontalHeaderLabels([tr('Последовательность'),tr('Зажать, мс'),tr('Пауза, мс')])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.setMinimumHeight(124)
        self.table.setColumnWidth(1,125)
        self.table.setColumnWidth(2,125)
        self.table.currentCellChanged.connect(self.selected)
        self.table.cellClicked.connect(self.break_timing)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        root.addWidget(self.table,2)
        self.hold,self.gap = QSpinBox(),QSpinBox()
        for field,low in [(self.hold,10),(self.gap,0)]:
            field.setRange(low,60000)
            field.setSuffix(tr(' мс'))
            field.setValue(25)
            field.setKeyboardTracking(False)
            field.setMinimumWidth(118)
            field.valueChanged.connect(self.times)
            field.installEventFilter(self)
        self.up = button('↑',lambda:self.move(-1))
        self.down = button('↓',lambda:self.move(1))
        self.remove = button(tr('Удалить'),self.delete)
        self.up.setToolTip(tr('Переместить выше'))
        self.down.setToolTip(tr('Переместить ниже'))
        line(root,QLabel(tr('Зажать')),self.hold,QLabel(tr('Пауза')),self.gap,None,self.up,self.down,self.remove)
        self.info = QLabel(objectName='hint')
        self.finish = button(tr('Сохранить шаги') if steps is not None else tr('Добавить запись'),self.accept)
        self.finish.setObjectName('start')
        line(root,self.info,None,button(tr('Отмена'),self.reject),self.finish)
        for btn in self.findChildren(QPushButton):
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setAutoDefault(False)
        for control in (self.ru, self.timing):
            control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.redraw(len(self.steps)-1)
        self.set_recording(recording)

    def set_recording(self,on):
        self.break_timing()
        self.recording = on
        self.rec.setChecked(on)
        self.rec.setText(tr('■  Стоп') if on else tr('●  Запись'))
        self.timing.setEnabled(on)
        self.pad.setText(tr('Поле записи кликов'))
        self.pad.setVisible(on)
        if on:
            self.setFocus()
        self.summary()

    def break_timing(self,*_):
        self.last = None
        self.pending = None

    def summary(self):
        i = self.table.currentRow()
        self.up.setEnabled(i>0)
        self.down.setEnabled(0<=i<len(self.steps)-1)
        self.remove.setEnabled(i>=0)
        self.single.setEnabled(bool(self.sticky))
        self.tip.setText(label(self.sticky)+' + …' if self.sticky else tr('Ctrl, Shift, Alt, Meta → клавиша'))
        self.finish.setEnabled(not self.sticky and (bool(self.steps) or self.editing))
        self.info.setText(tr('Шагов {0}  ·  {1} мс  ·  ', len(self.steps), sum((s[1] + s[2] for s in self.steps)))+
                          (tr('Запись в этом окне') if self.recording else tr('Новый шаг после выбранного')))
        self.keyboard.highlight(self.sticky or (self.steps[i][0] if i>=0 else []))

    def paint_row(self,i):
        keys,d,g = self.steps[i]
        for col,text in enumerate((label(keys),str(d),str(g))):
            self.table.setItem(i,col,QTableWidgetItem(text))

    def redraw(self,i):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.steps))
        for index in range(len(self.steps)):
            self.paint_row(index)
        if i>=0:
            self.table.selectRow(i)
        self.table.blockSignals(False)
        self.selected(i)

    def selected(self,i,*_):
        if i>=0:
            for field,value in zip((self.hold,self.gap),self.steps[i][1:]):
                field.blockSignals(True)
                field.setValue(value)
                field.blockSignals(False)
        self.summary()

    def times(self):
        self.break_timing()
        i=self.table.currentRow()
        if i>=0:
            self.steps[i][1:]=[self.hold.value(),self.gap.value()]
            self.paint_row(i)
            self.summary()

    def move(self,delta):
        self.break_timing()
        i=self.table.currentRow()
        if i>=0 and 0<=i+delta<len(self.steps):
            self.steps.insert(i+delta,self.steps.pop(i))
            self.redraw(i+delta)

    def delete(self):
        self.break_timing()
        i=self.table.currentRow()
        if i>=0:
            self.steps.pop(i)
            self.redraw(min(i,len(self.steps)-1))

    def insert(self,keys):
        i=self.table.currentRow()+1
        self.steps.insert(i,[keys,25,25])
        self.table.insertRow(i)
        self.paint_row(i)
        self.table.selectRow(i)
        self.table.scrollToItem(self.table.item(i,0))
        self.sticky=[]
        self.selected(i)
        self.setFocus()
        return i

    def modifier_step(self):
        self.break_timing()
        if self.sticky:
            self.insert(self.sticky.copy())

    def tap(self,code):
        self.break_timing()
        if code in MODIFIERS:
            if code in self.sticky:
                self.sticky.remove(code)
            else:
                self.sticky.append(code)
            self.summary()
        else:
            self.insert(self.sticky+[code])

    def capture(self,code,mods,down):
        if not code:
            return
        now=monotonic()
        if down:
            if self.pending:
                self.capture(self.pending[0],None,False)
            if self.last is not None and self.timing.isChecked():
                prev,timestamp=self.last
                self.steps[prev][2]=max(0,min(60000,round((now-timestamp)*1000)))
                self.paint_row(prev)
            held=[k for k,flag in zip(MODS,FLAGS) if mods & flag]
            i=self.insert(list(dict.fromkeys(self.sticky+held+[code])))
            self.pending=(code,now,i)
            self.last=None
        elif self.pending and self.pending[0]==code:
            _,start,i=self.pending
            self.pending=None
            if self.timing.isChecked():
                self.steps[i][1]=max(10,min(60000,round((now-start)*1000)))
                self.paint_row(i)
                self.selected(i)
                self.last=(i,now)

    def event(self,ev):
        kind=ev.type()
        if kind==QEvent.Type.WindowDeactivate and getattr(self,'recording',False):
            self.set_recording(False)
        if kind==QEvent.Type.ShortcutOverride and self.recording:
            ev.accept()
            return True
        if kind in (QEvent.Type.KeyPress,QEvent.Type.KeyRelease) and self.recording:
            if ev.key()==Qt.Key.Key_Escape:
                self.reject()
            elif not ev.isAutoRepeat():
                key=ev.key()
                code=PHYSICAL.get(key)
                if ev.modifiers() & Qt.KeyboardModifier.KeypadModifier:
                    code=PAD_KEYS.get(key,code)
                self.capture(code,ev.modifiers(),kind==QEvent.Type.KeyPress)
            return True
        return super().event(ev)

    def eventFilter(self,source,ev):
        if self.recording and source is self.pad and ev.type() in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease,
                                                QEvent.Type.MouseButtonDblClick):
            self.capture({Qt.MouseButton.LeftButton:272,Qt.MouseButton.RightButton:273,
                          Qt.MouseButton.MiddleButton:274}.get(ev.button()),ev.modifiers(),
                         ev.type()!=QEvent.Type.MouseButtonRelease)
            return True
        if ev.type()==QEvent.Type.FocusIn and source in (self.hold,self.gap) and self.recording:
            self.set_recording(False)
        return super().eventFilter(source,ev)
