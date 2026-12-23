import json
from copy import deepcopy
from PyQt6.QtWidgets import QDialog, QWidget, QVBoxLayout, QLineEdit, QLabel, QComboBox, QCheckBox, QSpinBox
from editor import line, button

BASE = 'Основной'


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
            raise ValueError('Введите уникальное имя профиля.')
        if editing and self.selected == BASE:
            raise ValueError('Основной профиль используется по умолчанию.')
        rules = sorted({s.strip().casefold() for s in apps.split(',') if s.strip()})
        for rule in rules:
            owner = self.match(rule)
            if owner != BASE and not (editing and owner==self.selected):
                raise ValueError(f'Приложение {rule} уже назначено профилю «{owner}».')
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
        self.setWindowTitle('Изменить профиль' if editing else 'Новый профиль')
        self.store = parent.profiles
        self.editing = editing
        self.focus = parent.focus
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.name = QLineEdit()
        self.name.setMaxLength(42)
        self.name.setPlaceholderText('Например, Шутеры')
        self.rules = QLineEdit()
        self.rules.setPlaceholderText('Идентификаторы через запятую')
        self.apps = QComboBox()
        self.apps.setMinimumContentsLength(22)
        self.apps.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(QLabel('Название профиля'))
        layout.addWidget(self.name)
        self.app_only = QCheckBox('Работа только в приложении')
        layout.addWidget(self.app_only)
        self.app_controls = QWidget()
        controls = QVBoxLayout(self.app_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.addWidget(QLabel('Открытые приложения'))
        line(controls, self.apps, button('Добавить', self.add), button('Обновить', self.refresh))
        controls.addWidget(self.rules)
        self.app_controls.setEnabled(False)
        layout.addWidget(self.app_controls)
        hint = QLabel('Без галочки профиль работает во всех окнах. С галочкой добавьте одно '
                      'или несколько приложений из списка или введите их идентификаторы.', objectName='hint')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.dpi = QSpinBox()
        self.dpi.setRange(0,25600)
        self.dpi.setSingleStep(50)
        self.dpi.setSpecialValueText('Общий')
        self.dpi.setSuffix(' DPI')
        self.rate = QComboBox()
        self.rate.addItem('Общая',0)
        for interval in (1,2,4,8):
            self.rate.addItem(f'{1000//interval} Гц',interval)
        if editing:
            spec = self.store.data[self.store.selected]
            self.dpi.setValue(spec.get('dpi',0))
            self.rate.setCurrentIndex(self.rate.findData(spec.get('interval',0)))
        line(layout,QLabel('DPI'),self.dpi,None,QLabel('Частота'),self.rate)
        tip=QLabel('DPI от 100 до 25 600 с шагом 50. Укажите 0 для общего DPI. '
                   'Для другой частоты понадобится свободная ячейка памяти мыши.',objectName='hint')
        tip.setWordWrap(True)
        layout.addWidget(tip)
        self.copy = QCheckBox('Копировать назначения из «'+self.store.selected+'»')
        self.copy.setChecked(True)
        if editing:
            self.name.setText(self.store.selected)
            self.rules.setText(', '.join(spec['apps']))
        else:
            layout.addWidget(self.copy)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        line(layout,button('Отмена',self.reject),None,button('Сохранить',self.submit))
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
            self.error.setText('Список недоступен. Введите идентификатор вручную.')

    def add(self):
        if self.apps.currentText():
            self.rules.setText(', '.join(filter(None,[self.rules.text().strip(),self.apps.currentText()])))

    def submit(self):
        try:
            dpi = self.dpi.value()
            if dpi and (dpi<100 or dpi%50):
                raise ValueError('Укажите 0 или DPI от 100 до 25 600 с шагом 50.')
            apps = self.rules.text() if self.app_only.isChecked() else ''
            if self.app_only.isChecked() and not any(app.strip() for app in apps.split(',')):
                raise ValueError('Добавьте приложение или снимите галочку «Работа только в приложении».')
            self.store.update(self.name.text(),apps,self.editing,self.copy.isChecked(),
                              dpi,self.rate.currentData())
            self.accept()
        except ValueError as exc:
            self.error.setText(str(exc))
