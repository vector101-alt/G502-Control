"""Battery display for the active G502 connection."""
from i18n import tr
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPixmap, QPolygonF


def battery_info(mouse):
    if not mouse or (not mouse.wired and mouse.power('online') == '0'):
        return tr('Нет подключения'), None, False
    connection = 'USB' if mouse.wired else 'LIGHTSPEED'
    status = mouse.power('status')
    state = {
        'Charging': tr('Заряжается'),
        'Full': tr('Заряжена'),
        'Not charging': tr('Не заряжается'),
        'Discharging': tr('От батареи'),
    }.get(status)
    try:
        level = int(mouse.power('capacity'))
        if not 0 <= level <= 100:
            level = None
    except (TypeError, ValueError):
        level = None
    value = f'{level}%' if level is not None else tr('Заряд неизвестен')
    parts = [connection, value]
    if state:
        parts.append(state)
    return '  ·  '.join(parts), level, status == 'Charging'


def battery_icon(level, charging, scale):
    pixmap = QPixmap(round(38 * scale), round(20 * scale))
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    paint = QPainter(pixmap)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(QColor('#aab8ca'))
    paint.drawRoundedRect(QRectF(0, 1, 34, 18), 4, 4)
    paint.drawRoundedRect(QRectF(35, 7, 3, 6), 1, 1)
    paint.setBrush(QColor('#11151c'))
    paint.drawRoundedRect(QRectF(1.5, 2.5, 31, 15), 3, 3)
    if level:
        color = '#5ef6ac' if charging or level > 30 else '#ffba65' if level > 15 else '#ff737b'
        paint.setBrush(QColor(color))
        paint.drawRoundedRect(QRectF(3, 4, max(1, 28 * level / 100), 12), 1.5, 1.5)
    if charging:
        paint.setBrush(QColor('#11151c'))
        paint.setPen(QColor('#5ef6ac'))
        paint.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                                    [(19, 2), (11, 11), (16, 11), (14, 18), (23, 8), (18, 8)]]))
    paint.end()
    return pixmap
