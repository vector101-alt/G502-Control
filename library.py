"""Named macros shared across software profiles with copy-on-write assignments."""
from i18n import tr
import json
from copy import deepcopy
from uuid import uuid4

from PyQt6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QListWidget,QListWidgetItem,
                             QMessageBox,QComboBox,QWidget,QHBoxLayout,QLineEdit)
from PyQt6.QtCore import Qt
from actions import button, line, label, MOUSE
from editor import Editor
from macros import MODES
from profiles import profile_label


def blank():
    return dict(name='',mode=0,steps=[[],[],[]],enabled=False)


def content(spec):
    return {key:deepcopy(spec[key]) for key in ('name','mode','steps')}


def suggested(spec):
    seq = spec['steps'][0]
    if len(seq)==1 and len(seq[0][0])==1:
        key = seq[0][0][0]
        if key in MOUSE and spec['mode'] in (1,2):
            return tr('Спам ')+MOUSE[key]
    return next((label(step[0]) for phase in spec['steps'] for step in phase),tr('Макрос'))


class Library:
    def __init__(self,profiles):
        self.profiles = profiles
        self.items = json.loads(profiles.settings.value('macroLibrary','{}'))
        for _,_,spec in self.bindings():
            if spec.get('macro_id') not in self.items and any(spec['steps']):
                self.sync(spec)
        self.save()

    def bindings(self):
        for profile,data in self.profiles.data.items():
            for code,spec in data['bindings'].items():
                yield profile,code,spec

    def users(self,uid):
        return [(p,k,s) for p,k,s in self.bindings() if s.get('macro_id')==uid and uid]

    def unique(self,name,exclude=None):
        used = {v['name'].casefold() for k,v in self.items.items() if k!=exclude}
        name = name.strip()[:40] or tr('Макрос')
        candidate = name
        n = 2
        while candidate.casefold() in used:
            suffix = f' ({n})'
            candidate = name[:40-len(suffix)] + suffix
            n += 1
        return candidate

    def save(self):
        self.profiles.settings.setValue('macroLibrary',json.dumps(self.items,ensure_ascii=False))

    def store(self,draft,uid=None):
        item = content(draft)
        item['name'] = self.unique(item['name'].strip() or suggested(item),uid)
        uid = uid or uuid4().hex
        self.items[uid] = item
        for _,_,spec in self.users(uid):
            if spec is not draft:
                spec.update(content(item))
        self.save()
        return uid

    def assign(self,spec,uid):
        if uid is None:
            spec.clear()
            spec.update(blank())
            return
        spec.update(content(self.items[uid]),macro_id=uid,enabled=True)

    def sync(self,spec):
        uid = spec.get('macro_id')
        if not any(spec['steps']):
            if uid:
                spec.pop('macro_id')
                spec['name']=''
                spec['enabled']=False
            return
        if uid in self.items and self.items[uid]==content(spec):
            return
        if uid not in self.items or len(self.users(uid))>1:
            uid = None
        uid = self.store(spec,uid)
        spec.update(macro_id=uid,name=self.items[uid]['name'])

    def delete(self,uid):
        if self.users(uid):
            raise ValueError(tr('Сначала снимите назначения с кнопок.'))
        del self.items[uid]
        self.save()


class MacroDialog(QDialog):
    def __init__(self,parent,library,uid=None,copy_from=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Редактировать макрос') if uid else tr('Создать макрос'))
        self.resize(790,480)
        self.library = library
        self.uid = uid
        self.draft = blank()
        if uid or copy_from:
            self.draft.update(content(library.items[uid or copy_from]))
        if copy_from:
            self.draft['name'] = library.unique(self.draft['name'])
        layout = QVBoxLayout(self)
        self.editor = Editor(lambda:None)
        self.editor.enabled.hide()
        self.editor.load(self.draft)
        layout.addWidget(self.editor)
        self.message = QLabel(objectName='hint')
        self.message.setWordWrap(True)
        count = len(library.users(uid))
        if count:
            self.message.setText(tr('Изменения из библиотеки применятся ко всем назначениям этого макроса ({0}).', count))
        else:
            self.message.setText(tr('Введите название и добавьте действия. Назначение на кнопку можно выбрать позже.'))
        layout.addWidget(self.message)
        line(layout,button(tr('Отмена'),self.reject),None,button(tr('Сохранить'),self.submit))
        self.editor.name.setFocus()
        self.editor.name.selectAll()

    def submit(self):
        name = self.editor.name.text().strip()
        if not name or self.library.unique(name,self.uid)!=name:
            self.message.setText(tr('Укажите уникальное название макроса.'))
            return
        if not any(self.draft['steps'][:3 if self.draft['mode']==3 else 1]):
            self.message.setText(tr('Добавьте действие для выбранного режима.'))
            return
        self.draft['name'] = name
        self.accept()


class Browser(QDialog):
    def __init__(self,parent,uid):
        super().__init__(parent)
        self.bar = parent
        self.library = parent.library
        self.setWindowTitle(tr('Библиотека макросов'))
        self.resize(640,480)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr('Поиск по названию'))
        self.search.textChanged.connect(lambda:self.populate())
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setStyleSheet('QListWidget::item {padding:10px} QListWidget::item:selected {background:#214862}')
        layout.addWidget(self.list)
        self.info = QLabel(objectName='hint')
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.edit = button(tr('Редактировать'),lambda:self.modify('edit'))
        self.copy = button(tr('Копия'),lambda:self.modify('copy'))
        self.remove = button(tr('Удалить'),self.delete)
        line(layout,button(tr('+ Создать'),lambda:self.modify('new')),self.edit,self.copy,None,self.remove)
        self.use = button(tr('Назначить на ')+parent.target,self.accept)
        self.use.setObjectName('start')
        line(layout,button(tr('Закрыть'),self.reject),None,self.use)
        self.list.currentRowChanged.connect(self.describe)
        self.list.itemDoubleClicked.connect(lambda:self.accept())
        self.populate(uid)

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def populate(self,selected=None):
        self.list.clear()
        for uid,spec in self.library.items.items():
            if self.search.text().casefold() not in spec['name'].casefold():
                continue
            count = sum(map(len,spec['steps'][:3 if spec['mode']==3 else 1]))
            item = QListWidgetItem(tr('{0}    ·    {1}    ·    шагов {2}', spec['name'], MODES[spec['mode']], count))
            item.setData(Qt.ItemDataRole.UserRole,uid)
            self.list.addItem(item)
            if uid==selected:
                self.list.setCurrentItem(item)
        if self.list.currentRow()<0:
            self.list.setCurrentRow(0)
        self.describe()

    def describe(self):
        uid = self.current()
        users = self.library.users(uid)
        for btn in (self.edit,self.copy,self.use):
            btn.setEnabled(bool(uid))
        self.remove.setEnabled(bool(uid and not users))
        self.remove.setToolTip(tr('Сначала снимите назначения с кнопок.') if users else '')
        if not uid:
            self.info.setText(tr('Нет макросов. Создайте новый или измените поиск.'))
            return
        names = [f'{profile_label(p)} / '+(f'G{k-271}' if k<=279 else str(k)) for p,k,_ in users]
        spec = self.library.items[uid]
        seq = [label(s[0]) for phase in spec['steps'][:3 if spec['mode']==3 else 1] for s in phase]
        preview = ' → '.join(seq[:8]) + (' …' if len(seq)>8 else '')
        self.info.setText(preview+'\n'+(', '.join(names) or tr('Нет назначений')))

    def modify(self,kind):
        uid = self.bar.modify(self.current() if kind=='edit' else None,
                              self.current() if kind=='copy' else None, parent=self)
        if uid:
            self.search.clear()
            self.populate(uid)

    def delete(self):
        uid = self.current()
        if uid and QMessageBox.question(self,tr('Удаление'),tr('Удалить «{0}»?', self.library.items[uid]['name']))==QMessageBox.StandardButton.Yes:
            self.library.delete(uid)
            self.populate()


class LibraryBar(QWidget):
    def __init__(self,library,assign,refresh):
        super().__init__()
        self.library,self.assign,self.refresh = library,assign,refresh
        self.combo = QComboBox()
        self.combo.setMinimumContentsLength(16)
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.activated.connect(lambda i:self.assign(self.combo.itemData(i)))
        self.create = button(tr('+ Создать макрос'),self.new)
        self.browse = button(tr('Библиотека'),self.open)
        row = QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        row.addWidget(QLabel(tr('Макрос'),objectName='accent'))
        row.addWidget(self.combo,1)
        row.addWidget(self.create)
        row.addWidget(self.browse)

    def load(self,spec,target):
        self.target = target
        self.combo.clear()
        self.combo.addItem(tr('Без назначения'),None)
        for uid,item in self.library.items.items():
            self.combo.addItem(item['name'],uid)
        self.combo.setCurrentIndex(max(0,self.combo.findData(spec.get('macro_id'))))

    def modify(self,uid=None,copy_from=None,parent=None,steps=None):
        dlg = MacroDialog(parent or self,self.library,uid,copy_from)
        if steps:
            dlg.draft['steps'][0] = deepcopy(steps)
            dlg.editor.load(dlg.draft)
        if parent is None:
            dlg.setWindowTitle(tr('Новый макрос для ')+self.target)
            dlg.message.setText(tr('После сохранения новый макрос займёт {0}. Прежний останется в библиотеке.', self.target))
        try:
            if dlg.exec():
                result = self.library.store(dlg.draft,uid)
                self.library.profiles.save()
                return result
        finally:
            dlg.deleteLater()

    def new(self,steps=None):
        uid = self.modify(steps=steps)
        if uid:
            self.assign(uid)

    def open(self):
        dlg = Browser(self,self.combo.currentData())
        if dlg.exec() and dlg.current():
            self.assign(dlg.current())
        else:
            self.refresh()
        dlg.deleteLater()
