"""G502 X LS onboard profile format (HID++ 0x8100)."""
from i18n import tr
import os
import select
import time
from binascii import crc_hqx
from pathlib import Path
from contextlib import contextmanager

from devices import raw_path

# Physical slots in the G502 X profile, indexed from zero.
SLOTS = {277: 4, 278: 10, 279: 9}
LABELS = {277: tr('G6  ·  Прицел'), 278: tr('G7  ·  Верхняя DPI −'), 279: tr('G8  ·  Верхняя DPI +')}
BACKUPS = Path.home() / '.local/share/G502Control/backups'


def seal(body):
    return body + crc_hqx(body, 65535).to_bytes(2)


def checked(data):
    if len(data) != 255 or crc_hqx(data[:-2], 65535) != int.from_bytes(data[-2:]):
        raise RuntimeError(tr('Не совпала контрольная сумма профиля'))
    return data


def backup_sectors(p, writes, label):
    folder = p.folder / f'{label}-{time.time_ns()}'
    folder.mkdir(parents=True)
    for sector,before,after in writes:
        checked(before)
        checked(after)
        with (folder/(sector.hex()+'.bin')).open('xb') as f:
            f.write(before)
            f.flush()
            os.fsync(f.fileno())


def mapping(code):
    return b'\x80\x01' + (1 << (code - 272)).to_bytes(2)


def replace(data, code, action):
    checked(data)
    offset = 32 + SLOTS[code]*4
    if len(action) != 4:
        raise ValueError(tr('Неверное назначение'))
    for pos in range(32, 96, 4):
        if pos != offset and data[pos:pos+4] == action == mapping(code):
            raise RuntimeError(tr('Этот код уже занят другой кнопкой'))
    body = data[:offset] + action + data[offset+4:-2]
    return body + crc_hqx(body, 65535).to_bytes(2)


@contextmanager
def profile():
    path = raw_path()
    if not path:
        raise RuntimeError(tr('Подключите G502 X через USB или LIGHTSPEED'))
    with open(path, 'r+b', buffering=0) as stream:
        yield Profile(stream)


class Hidpp:
    def __init__(self, stream):
        self.stream = stream
        self.feature = 0

    def call(self, fn, args=b'', timeout=1.5):
        packet = bytes((17, 255, self.feature, fn*16+12)) + args
        self.stream.write(packet.ljust(20, b'\0'))
        end = time.monotonic()+timeout
        while time.monotonic() < end and select.select([self.stream], [], [], max(0, end-time.monotonic()))[0]:
            reply = self.stream.read(64)
            if len(reply) == 20 and reply[2:4] == packet[2:4]:
                return reply[4:]
            if reply[2:3] == b'\xff' and reply[3:5] == packet[2:4]:
                raise RuntimeError(tr('Ошибка HID++ {0}', reply[5]))
        raise RuntimeError(tr('Мышь не отвечает. Подвигайте её и повторите.'))


PHYSICAL = {3: 275, 5: 276, **{slot: code for code, slot in SLOTS.items()}}


@contextmanager
def button_reports(path):
    with open(path, 'r+b', buffering=0) as stream:
        device = Hidpp(stream)
        device.feature = device.call(0, bytes.fromhex('8110'))[0]
        if not device.feature or device.call(0)[0] != 11:
            raise RuntimeError(tr('Мышь не поддерживает определение G-кнопок'))
        try:
            # Spy mode temporarily redirects the physical buttons to HID++.
            device.call(1)
            yield device
        finally:
            device.call(2)


def physical_buttons(report, feature):
    if len(report) == 20 and report[0] == 17 and report[2:4] == bytes((feature, 0)):
        return int.from_bytes(report[4:6])
    return 0


class Profile(Hidpp):
    def __init__(self, stream):
        super().__init__(stream)
        self.feature = self.call(0, b'\x81\x00')[0]
        if not self.feature or self.call(0)[:9] != bytes.fromhex('01030105020b1000ff'):
            raise RuntimeError(tr('Неизвестный формат профиля'))
        if self.call(2)[0] != 1:
            raise RuntimeError(tr('Включите встроенные профили мыши'))
        self.sector = self.call(4)[:2]
        if not 1 <= int.from_bytes(self.sector) <= 5:
            raise RuntimeError(tr('Профиль недоступен для записи'))
        self.data = self.read()
        info = (Path('/sys/class/hidraw') / Path(stream.name).name / 'device/uevent').read_text()
        serial = next(s[9:] for s in info.splitlines() if s.startswith('HID_UNIQ='))
        if not serial or not serial.replace('-', '').isalnum():
            raise RuntimeError(tr('Не удалось определить мышь'))
        self.folder = BACKUPS / serial / self.sector.hex()

    def read(self,sector=None):
        sector = self.sector if sector is None else sector
        def chunk(pos):
            return self.call(5, sector + pos.to_bytes(2))
        return checked(b''.join(chunk(i) for i in range(0, 240, 16)) + chunk(239)[1:])

    def backup(self, name):
        self.folder.mkdir(parents=True, exist_ok=True)
        with (self.folder / name).open('xb') as f:
            f.write(self.data)
            f.flush()
            os.fsync(f.fileno())

    def update(self, code, restore=False):
        pos = 32 + 4*SLOTS[code]
        original = self.folder / f'{code}.bin'
        current = self.data[pos:pos+4]
        if restore:
            if current != mapping(code) or not original.exists():
                raise RuntimeError(tr('Нет сохранённого назначения для этой кнопки'))
            action = checked(original.read_bytes())[pos:pos+4]
        else:
            action = mapping(code)
            if current == action:
                return
            if original.exists() and checked(original.read_bytes())[pos:pos+4] != current:
                raise RuntimeError(tr('Назначение изменено в другой программе'))
        new = replace(self.data, code, action)
        if not original.exists():
            self.backup(original.name)
        self.commit(new)

    def commit(self, new):
        checked(new)
        if new == self.data:
            return
        self.backup(f'{time.time_ns()}.bin')
        if self.call(4)[:2] != self.sector or self.read() != self.data:
            raise RuntimeError(tr('Профиль изменился. Повторите операцию.'))
        self.write_verified(self.sector,new)
        self.data = new

    def write_verified(self,sector,new):
        checked(new)
        self.call(6, sector + b'\0\0\0\xff')
        for i in range(0, len(new), 16):
            self.call(7, new[i:i+16])
        self.call(8)
        if (self.read() if sector==self.sector else self.read(sector)) != new:
            raise RuntimeError(tr('Не удалось подтвердить запись профиля'))
