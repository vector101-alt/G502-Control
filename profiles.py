from i18n import tr
import json
from copy import deepcopy
from PyQt6.QtWidgets import QDialog, QWidget, QVBoxLayout, QLineEdit, QLabel, QComboBox, QCheckBox, QSpinBox
from editor import line, button

BASE = 'Основной'


def profile_label(name):
    return tr('Основной') if name == BASE else name


class Profiles:
    def __init__(self, settings, default):
        self.settings = settings
        self.data = {BASE:dict(apps=[],bindings=default)}
        for name, spec in json.loads(settings.value('profiles','{}')).items():
            self.data[name] = dict(apps=spec['apps'],dpi=spec.get('dpi',0),interval=spec.get('interval',0),bindings={int(k):v for k,v in spec['bindings'].items()})
        self.selected = settings.value('selectedProfile',BASE)
        if self.selected not in self.data:
            self.selected = BASE

    def save(self):
        self.settings.setValue('selectedProfile',self.selected)
        self.settings.setValue('bindings',json.dumps(self.data[BASE]['bindings'],ensure_ascii=False))
        self.settings.setValue('profiles',json.dumps({k:v for k,v in self.data.items() if k!=BASE},ensure_ascii=False))

    def match(self, app):
        return next((name for name,spec in self.data.items() if app.strip().casefold() in spec['apps']),BASE)

    def update(self, name, apps, editing=False, duplicate=True, dpi=None, interval=None):
        source = self.data[self.selected]
        name = name.strip()
        if not name or any(k.casefold()==name.casefold() for k in self.data if not editing or k!=self.selected):
            raise ValueError(tr('Введите уникальное имя профиля.'))
        if editing and self.selected == BASE:
            raise ValueError(tr('Основной профиль используется по умолчанию.'))
        rules = sorted({s.strip().casefold() for s in apps.split(',') if s.strip()})
        for rule in rules:
            owner = self.match(rule)
            if owner != BASE and not (editing and owner==self.selected):
                raise ValueError(tr('Приложение {0} уже назначено профилю «{1}».', rule, owner))
        if editing:
            binds = self.data.pop(self.selected)['bindings']
        else:
            binds = deepcopy(self.data[self.selected]['bindings'])
            if not duplicate:
                for v in binds.values():
                    v.pop("macro_id",None)
                    v.update(enabled=False,mode=0,name='',steps=[[],[],[]])
        self.data[name] = dict(apps=rules,bindings=binds,
            dpi=source.get('dpi',0) if dpi is None else dpi,
            interval=source.get('interval',0) if interval is None else interval)
        self.selected = name

    def sensors(self,names):
        return {name:(self.data[name].get('dpi',0),self.data[name].get('interval',0)) for name in names}

    def active(self, auto):
        names = [name for name,spec in self.data.items() if name==BASE or spec['apps']] if auto else [self.selected]
        return {name:{k:v for k,v in self.data[name]['bindings'].items() if v['enabled']} for name in names}


class ProfileDialog(QDialog):
    def __init__(self, parent, editing):
        super().__init__(parent)
        self.setMinimumWidth(530)
        self.setWindowTitle(tr('Изменить профиль') if editing else tr('Новый профиль'))
        self.store = parent.profiles
        self.editing = editing
        self.focus = parent.focus
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.name = QLineEdit()
        self.name.setMaxLength(42)
        self.name.setPlaceholderText(tr('Например, Шутеры'))
        self.rules = QLineEdit()
        self.rules.setPlaceholderText(tr('Идентификаторы через запятую'))
        self.apps = QComboBox()
        self.apps.setMinimumContentsLength(22)
        self.apps.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(QLabel(tr('Название профиля')))
        layout.addWidget(self.name)
        self.app_only = QCheckBox(tr('Работа только в приложении'))
        layout.addWidget(self.app_only)
        self.app_controls = QWidget()
        controls = QVBoxLayout(self.app_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.addWidget(QLabel(tr('Открытые приложения')))
        line(controls, self.apps, button(tr('Добавить'), self.add), button(tr('Обновить'), self.refresh))
        controls.addWidget(self.rules)
        self.app_controls.setEnabled(False)
        layout.addWidget(self.app_controls)
        hint = QLabel(tr('Без галочки профиль работает во всех окнах. С галочкой добавьте одно или несколько приложений из списка или введите их идентификаторы.'), objectName='hint')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.dpi = QSpinBox()
        self.dpi.setRange(0,25600)
        self.dpi.setSingleStep(50)
        self.dpi.setSpecialValueText(tr('Общий'))
        self.dpi.setSuffix(' DPI')
        self.rate = QComboBox()
        self.rate.addItem(tr('Общая'),0)
        for interval in (1,2,4,8):
            self.rate.addItem(tr('{0} Гц', 1000 // interval),interval)
        if editing:
            spec = self.store.data[self.store.selected]
            self.dpi.setValue(spec.get('dpi',0))
            self.rate.setCurrentIndex(self.rate.findData(spec.get('interval',0)))
        line(layout,QLabel('DPI'),self.dpi,None,QLabel(tr('Частота')),self.rate)
        tip=QLabel(tr('DPI от 100 до 25 600 с шагом 50. Укажите 0 для общего DPI. Для другой частоты понадобится свободная ячейка памяти мыши.'),objectName='hint')
        tip.setWordWrap(True)
        layout.addWidget(tip)
        self.copy = QCheckBox(tr('Копировать назначения из «{0}»', profile_label(self.store.selected)))
        self.copy.setChecked(True)
        if editing:
            self.name.setText(self.store.selected)
            self.rules.setText(', '.join(spec['apps']))
        else:
            layout.addWidget(self.copy)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        line(layout,button(tr('Отмена'),self.reject),None,button(tr('Сохранить'),self.submit))
        self.focus.windows.connect(self.populate)
        self.app_only.toggled.connect(self.toggle_apps)
        if editing:
            self.app_only.setChecked(bool(spec['apps']))

    def toggle_apps(self, enabled):
        self.app_controls.setEnabled(enabled)
        self.error.clear()
        if enabled:
            self.refresh()
        else:
            self.focus.unload('windows')

    def populate(self, apps):
        if not self.app_only.isChecked():
            return
        self.apps.clear()
        self.apps.addItems(apps)
        self.focus.unload('windows')

    def refresh(self):
        try:
            self.focus.load('windows')
        except Exception:
            self.error.setText(tr('Список недоступен. Введите идентификатор вручную.'))

    def add(self):
        if self.apps.currentText():
            self.rules.setText(', '.join(filter(None,[self.rules.text().strip(),self.apps.currentText()])))

    def submit(self):
        try:
            dpi = self.dpi.value()
            if dpi and (dpi<100 or dpi%50):
                raise ValueError(tr('Укажите 0 или DPI от 100 до 25 600 с шагом 50.'))
            apps = self.rules.text() if self.app_only.isChecked() else ''
            if self.app_only.isChecked() and not any(app.strip() for app in apps.split(',')):
                raise ValueError(tr('Добавьте приложение или снимите галочку «Работа только в приложении».'))
            self.store.update(self.name.text(),apps,self.editing,self.copy.isChecked(),
                              dpi,self.rate.currentData())
            self.accept()
        except ValueError as exc:
            self.error.setText(str(exc))
