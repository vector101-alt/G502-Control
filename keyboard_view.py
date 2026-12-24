"""Clickable 104-key ANSI layout. Positions are measured in key widths."""
from i18n import tr
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QPushButton, QWidget
from evdev import ecodes as E

CAPS = {'ESC':'Esc','SYSRQ':'Prt','SCROLLLOCK':'Scr','PAUSE':'Pau','GRAVE':'`',
        'MINUS':'−','EQUAL':'=','BACKSPACE':'Backspace','TAB':'Tab',
        'LEFTBRACE':'[','RIGHTBRACE':']','BACKSLASH':'\\','CAPSLOCK':'Caps',
        'SEMICOLON':';','APOSTROPHE':"'",'ENTER':'Enter','LEFTSHIFT':'Shift',
        'RIGHTSHIFT':'Shift','COMMA':',','DOT':'.','SLASH':'/','LEFTCTRL':'Ctrl',
        'RIGHTCTRL':'Ctrl','LEFTMETA':'Meta','RIGHTMETA':'Meta','LEFTALT':'Alt',
        'RIGHTALT':'Alt','MENU':'☰','SPACE':tr('Пробел'),'INSERT':'Ins','DELETE':'Del',
        'HOME':'Home','END':'End','PAGEUP':'PgUp','PAGEDOWN':'PgDn','UP':'↑',
        'LEFT':'←','DOWN':'↓','RIGHT':'→','NUMLOCK':'Num','KPSLASH':'/',
        'KPASTERISK':'×','KPMINUS':'−','KPPLUS':'+','KPENTER':'↵','KPDOT':'.'}
RUSSIAN = dict(zip(('GRAVE Q W E R T Y U I O P LEFTBRACE RIGHTBRACE A S D F G H J K L '
                    'SEMICOLON APOSTROPHE Z X C V B N M COMMA DOT SLASH').split(),
                   'ЁЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ.'))
MODIFIERS = {29,42,56,125,97,54,100,126}
ROWS = [
 (0,0,'ESC _1 F1 F2 F3 F4 _0.5 F5 F6 F7 F8 _0.5 F9 F10 F11 F12'),
 (0,1.3,'GRAVE 1 2 3 4 5 6 7 8 9 0 MINUS EQUAL BACKSPACE:2'),
 (0,2.3,'TAB:1.5 Q W E R T Y U I O P LEFTBRACE RIGHTBRACE BACKSLASH:1.5'),
 (0,3.3,'CAPSLOCK:1.75 A S D F G H J K L SEMICOLON APOSTROPHE ENTER:2.25'),
 (0,4.3,'LEFTSHIFT:2.25 Z X C V B N M COMMA DOT SLASH RIGHTSHIFT:2.75'),
 (0,5.3,'LEFTCTRL:1.25 LEFTMETA:1.25 LEFTALT:1.25 SPACE:6.25 RIGHTALT:1.25 RIGHTMETA:1.25 MENU:1.25 RIGHTCTRL:1.25'),
 (15.3,0,'SYSRQ SCROLLLOCK PAUSE'),(15.3,1.3,'INSERT HOME PAGEUP'),
 (15.3,2.3,'DELETE END PAGEDOWN'),(16.3,4.3,'UP'),(15.3,5.3,'LEFT DOWN RIGHT'),
 (18.6,1.3,'NUMLOCK KPSLASH KPASTERISK KPMINUS'),(18.6,2.3,'KP7 KP8 KP9 KPPLUS:1:2'),
 (18.6,3.3,'KP4 KP5 KP6'),(18.6,4.3,'KP1 KP2 KP3 KPENTER:1:2'),(18.6,5.3,'KP0:2 KPDOT')]


class Keyboard(QWidget):
    tapped = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(904,245)
        self.setMaximumHeight(315)
        self.keys = {}
        self.coords = {}
        self.setStyleSheet("""
            QPushButton { padding:0; font-size:12px; font-weight:550; border-radius:5px;
                background:#263344; color:#eef5ff; border:1px solid #3c4b60; border-bottom:3px solid #172231 }
            QPushButton:hover {background:#354b62; border-color:#53c6ed}
            QPushButton:checked, QPushButton:pressed {background:#53d5ff; color:#081827; border-color:#2485ab}
        """)
        for x,y,row in ROWS:
            for token in row.split():
                if token.startswith('_'):
                    x += float(token[1:])
                    continue
                name,*size = token.split(':')
                width,height = (list(map(float,size))+[1,1])[:2]
                code = E.ecodes['KEY_'+name]
                btn = QPushButton(self)
                btn.setCheckable(True)
                btn.setAutoDefault(False)
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolTip(name)
                btn.clicked.connect(lambda _,k=code:self.tapped.emit(k))
                self.keys[code] = btn
                self.coords[code] = (name,x,y,width,height)
                x += width
        self.translate_caps(False)

    def translate_caps(self, russian):
        for code, (name,*_) in self.coords.items():
            caption = CAPS.get(name,name.removeprefix('KP'))
            self.keys[code].setText(RUSSIAN.get(name,caption) if russian else caption)

    def resizeEvent(self, event):
        dx,dy = self.width()/22.6,self.height()/6.3
        for code,(_,x,y,w,h) in self.coords.items():
            self.keys[code].setGeometry(round(x*dx),round(y*dy),round(w*dx)-4,round(h*dy)-4)

    def highlight(self, codes):
        for code,btn in self.keys.items():
            btn.setChecked(code in codes)
