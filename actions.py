from i18n import tr
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QPushButton
from evdev import ecodes as E

MOUSE = {272: tr('ЛКМ'), 273: tr('ПКМ'), 274: tr('СКМ')}
MODS = {29:'Ctrl', 42:'Shift', 56:'Alt', 125:'Meta'}
NAMES = {**MOUSE, **MODS, 97:'R Ctrl',54:'R Shift',100:'R Alt',126:'R Meta'}
KEYS = {ord(c): E.ecodes['KEY_'+c] for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'}
for i in range(1,25):
    KEYS[getattr(Qt.Key, f'Key_F{i}')] = E.ecodes[f'KEY_F{i}']
for char, key in zip('ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮЁ',
                     'Q W E R T Y U I O P LEFTBRACE RIGHTBRACE A S D F G H J K L SEMICOLON APOSTROPHE Z X C V B N M COMMA DOT GRAVE'.split()):
    KEYS[ord(char)] = E.ecodes['KEY_'+key]
for name, key in dict(Return='ENTER', Enter='ENTER', Space='SPACE', Tab='TAB', Backspace='BACKSPACE',
                      Delete='DELETE', Insert='INSERT', Home='HOME', End='END', PageUp='PAGEUP',
                      PageDown='PAGEDOWN', Left='LEFT', Right='RIGHT', Up='UP', Down='DOWN',
                      Comma='COMMA', Period='DOT', Minus='MINUS', Equal='EQUAL', Slash='SLASH',
                      Backslash='BACKSLASH', BracketLeft='LEFTBRACE', BracketRight='RIGHTBRACE',
                      Semicolon='SEMICOLON', Apostrophe='APOSTROPHE', QuoteLeft='GRAVE').items():
    KEYS[getattr(Qt.Key, 'Key_'+name)] = E.ecodes['KEY_'+key]


def label(keys):
    return ' + '.join(NAMES.get(k, str(E.KEY.get(k, k)).removeprefix('KEY_')) for k in keys)


def line(layout, *items):
    box = QHBoxLayout()
    for item in items:
        if item is None:
            box.addStretch()
        else:
            box.addWidget(item)
    layout.addLayout(box)


def button(text, fn):
    btn = QPushButton(text)
    btn.setAutoDefault(False)
    btn.clicked.connect(lambda: fn())
    return btn
