"""Per-application settings. Flash writes are restricted to explicit setup."""
from binascii import crc_hqx
from time import sleep, time_ns
import os

from onboard import checked, raw_path, Hidpp
from sensor import DeviceSensor


def seal(body):
    return body + crc_hqx(body,65535).to_bytes(2)


def rate_copy(source, slot, interval):
    body = bytearray(checked(source)[:-2])
    body[0] = interval
    name = f'G502Control {slot} {1000//interval}Hz'
    body[160:208] = name.encode('utf-16le').ljust(48,b'\0')
    return seal(body)


def plan(p, intervals):
    """Reuse exact clones. Only offer disabled factory slots for new rates."""
    base = int.from_bytes(p.sector)
    available = {p.data[0]:p.sector}
    pending = set(intervals)-available.keys()
    if not pending:
        return available, []
    directory = p.read(b'\0\0')
    updated = bytearray(directory[:-2])
    free = []
    for n in range(1,6):
        offset = 4*(n-1)
        sector = n.to_bytes(2)
        if directory[offset:offset+2]!=sector:
            raise ValueError('Неизвестный каталог профилей мыши.')
        if n==base:
            continue
        data = p.read(sector)
        if directory[offset+2]==1 and data[0] in pending and data==rate_copy(p.data,base,data[0]):
            available[data[0]]=sector
            pending.remove(data[0])
        elif directory[offset+2]==0 and data[-2:]==b'\xa4\x98' and data[160:208]==b'\xff'*48:
            # Compare the entire disabled slot to this mouse's read-only template.
            rom = b''.join(p.call(5,b'\1\1'+pos.to_bytes(2)) for pos in range(0,240,16))
            rom += p.call(5,b'\1\1\0\xef')[1:14]
            if rom==data[:-2]:
                free.append((offset,sector,data))
    if len(free)<len(pending):
        raise ValueError('Не хватает свободных заводских профилей. Выберите общую частоту.')
    writes=[]
    for interval,(offset,sector,data) in zip(sorted(pending),free):
        updated[offset+2]=1
        writes.append((sector,data,rate_copy(p.data,base,interval)))
        available[interval]=sector
    if writes:
        writes.append((b'\0\0',directory,seal(updated)))
    return available,writes


def provision(p,writes):
    if not writes:
        return
    folder = p.folder / f'rates-{time_ns()}'
    folder.mkdir(parents=True)
    for sector,before,after in writes:
        checked(before)
        checked(after)
        with (folder/(sector.hex()+'.bin')).open('xb') as f:
            f.write(before)
            f.flush()
            os.fsync(f.fileno())
    for sector,before,after in writes:
        if p.call(4)[:2]!=p.sector or p.read()!=p.data or p.read(sector)!=before:
            raise ValueError('Профиль изменился. Остановлена настройка частоты.')
        p.write_verified(sector,after)


class GameSensor:
    def __init__(self,p,options,confirm):
        d = DeviceSensor(p)
        self.origin = p.sector
        self.index = d.settings.active
        self.base = d.live()
        self.options = options
        self.current = self.origin
        self.path = raw_path()
        intervals = set()
        for dpi,interval in options.values():
            if dpi and (not d.limits.low<=dpi<=d.limits.high or (dpi-d.limits.low)%d.limits.step):
                raise ValueError('Выберите DPI от 100 до 25600 с шагом 50.')
            if interval:
                if interval not in d.limits.intervals:
                    raise ValueError('Частота недоступна на этой мыши.')
                intervals.add(interval)
        self.slots,writes = plan(p,intervals)
        if writes:
            if not confirm([(int.from_bytes(s),1000//data[0]) for s,_,data in writes[:-1]]):
                raise ValueError('Подготовка частоты отменена. Для запуска выберите общую частоту.')
            provision(p,writes)
        self.feature_ids = (p.feature,d.dpi.feature,d.rate.feature)
        self.last = self.base

    def switch(self,name=None):
        dpi,rate=self.options.get(name,(0,0))
        target = self.slots[rate] if rate else self.origin
        wanted = (dpi or self.base[0],rate or self.base[1])
        if self.path is None or self.path!=raw_path():
            raise RuntimeError('Подключение мыши изменилось')
        with open(self.path,'r+b',buffering=0) as stream:
            onboard,sensor,freq = [Hidpp(stream) for _ in range(3)]
            onboard.feature,sensor.feature,freq.feature = self.feature_ids
            sector=onboard.call(4)[:2]
            if sector not in self.slots.values():
                raise RuntimeError('Встроенный профиль переключён вручную')
            if sector!=target:
                onboard.call(3,target)
                if onboard.call(4)[:2]!=target:
                    raise RuntimeError('Мышь не переключила профиль')
                if onboard.call(11)[0]!=self.index:
                    onboard.call(12,bytes([self.index]))
            self.current = target
            if int.from_bytes(sensor.call(2)[1:3])!=wanted[0]:
                sensor.call(3,b'\0'+wanted[0].to_bytes(2))
            for _ in range(3):
                actual=int.from_bytes(sensor.call(2)[1:3]),freq.call(1)[0]
                if actual==wanted:
                    self.last=actual
                    return actual
                sleep(.04)
            raise RuntimeError('Мышь не подтвердила DPI или частоту')
