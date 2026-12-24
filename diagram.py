from i18n import tr
from pathlib import Path
from PyQt6.QtCore import Qt, QPointF, QRectF, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QPolygonF
from PyQt6.QtWidgets import QWidget
from PyQt6.QtSvg import QSvgRenderer
from editor import label

# Coordinates in the viewBox of the original illustration.
SHAPES = {
    279: [(67,58),(91,40),(84,96),(60,105)],
    278: [(59,111),(83,102),(76,151),(49,160)],
    276: [(48,169),(69,161),(70,206),(49,215)],
    277: [(30,183),(42,175),(43,218),(33,230),(22,217)],
    275: [(51,221),(71,212),(87,257),(66,262)],
}
ROWS = {279:62,278:139,276:216,277:293,275:370}
OX, OY = 156, 17


class Diagram(QWidget):
    chosen = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.art = QSvgRenderer(str(Path(__file__).with_name('mouse.svg')))
        self.setMouseTracking(True)
        self.setMinimumSize(320,385)
        self.setMaximumWidth(490)
        self.specs = {}
        self.selected = self.hover = None
        self.running = set()
        self.shapes = {k:QPolygonF([QPointF(x+OX,y+OY) for x,y in points])
                       for k,points in SHAPES.items()}

    def scale(self):
        return min(self.width()/436,self.height()/494)

    def origin(self):
        s = self.scale()
        return QPointF((self.width()-436*s)/2,(self.height()-494*s)/2)

    def card(self, code):
        return QRectF(8,ROWS[code]-31,130,62)

    def hit(self, point):
        pos = (point-self.origin())/self.scale()
        for code, shape in self.shapes.items():
            if self.card(code).contains(pos) or shape.containsPoint(pos,Qt.FillRule.OddEvenFill):
                return code

    def mouseMoveEvent(self, ev):
        code = self.hit(ev.position())
        if self.hover != code:
            self.hover = code
            self.setCursor(Qt.CursorShape.PointingHandCursor if code else Qt.CursorShape.ArrowCursor)
            self.setToolTip(self.description(code) if code else '')
            self.update()

    def leaveEvent(self, ev):
        self.hover = None
        self.update()

    def mousePressEvent(self, ev):
        code = self.hit(ev.position())
        if code and ev.button()==Qt.MouseButton.LeftButton:
            self.chosen.emit(code)

    def description(self, code):
        spec = self.specs[code]
        actions = [step for phase in spec['steps'][:3 if spec['mode']==3 else 1] for step in phase]
        if not actions:
            return tr('Без макроса')
        action = label(actions[0][0])
        if len(actions)>1:
            action += f' +{len(actions)-1}'
        elif spec['mode']==1 and actions[0][0] == [272]:
            action += tr(' · {0} мс', sum(actions[0][1:]))
        return spec['name'].strip() or action

    def paintEvent(self, event):
        if not self.specs:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.origin())
        p.scale(self.scale(),self.scale())
        self.art.render(p,QRectF(OX,OY,270,460))
        for code, shape in self.shapes.items():
            rect = self.card(code)
            bright = code in (self.selected,self.hover)
            enabled = self.specs[code]['enabled']
            live = code in self.running
            color = QColor('#5ef6ac' if live else '#50d5ff' if bright else '#399ebc' if enabled else '#667b91')
            anchor = shape.boundingRect().center()
            p.setPen(QPen(color,1.6))
            p.drawPolyline(QPolygonF([QPointF(rect.right(),rect.center().y()),
                QPointF(151,rect.center().y()),QPointF(anchor.x()-15,anchor.y()),anchor]))
            tint = QColor(color)
            tint.setAlpha(145 if live else 90 if bright else 40)
            p.setBrush(tint)
            p.drawPolygon(shape)
            p.setBrush(color)
            p.drawEllipse(anchor,3,3)
            p.setBrush(QColor('#153446' if bright else '#1a2330'))
            p.setPen(QPen(color if bright or live else QColor('#304052'),1.5))
            p.drawRoundedRect(rect,8,8)
            font = QFont('Sans Serif')
            font.setPixelSize(17)
            font.setBold(True)
            p.setFont(font)
            p.setPen(color if bright or live else QColor('#e0eaf4'))
            p.drawText(20,ROWS[code]-6,f'G{code-271}')
            if enabled:
                p.setBrush(QColor('#5ef6ac' if live else '#50d5ff'))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(120,ROWS[code]-12),4,4)
            font.setPixelSize(14)
            font.setBold(False)
            p.setFont(font)
            p.setPen(QColor('#d2dfec' if enabled else '#9eafbf'))
            text = p.fontMetrics().elidedText(self.description(code),Qt.TextElideMode.ElideRight,110)
            p.drawText(20,ROWS[code]+16,text)
        p.end()
