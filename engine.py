"""Pass through the G502 input stream, replacing one button while enabled."""
from i18n import tr
import os
import fcntl
from queue import SimpleQueue
import struct
from pointer import NAME, sync_pointer
import select
import threading
import time
from contextlib import closing, nullcontext
from onboard import PHYSICAL, button_reports, physical_buttons, raw_path
from devices import mouse_path
from evdev import InputDevice, UInput, ecodes as E
from macros import Playback

# Linux input_event on this x86_64 system. uinput uses monotonic timestamps.
EVENT = struct.Struct('@llHHi')
EVIOCSCLOCKID = 0x400445a0


class OutputMouse(UInput):
    def write_event(self, event):
        # Keep the original motion timing even if userspace wakes up late.
        os.write(self.fd, EVENT.pack(event.sec, event.usec, event.type, event.code, event.value))

    def _find_device(self, fd):
        # No read access needed. Avoid probing unrelated input devices.
        return None


class Worker(threading.Thread):
    def __init__(self, bindings, detect=False, variants=None):
        super().__init__(daemon=True)
        self.bindings = bindings
        self.variants = variants or [bindings]
        self.changes = SimpleQueue()
        self.detect = detect
        self.stop = threading.Event()
        self.ready = False
        self.status = tr('Подключение…')
        self.result = self.repeat = None

    def run(self):
        try:
            path = mouse_path()
            if not path:
                raise RuntimeError(tr('G502 X не найдена'))
            if not os.access(path, os.R_OK):
                raise RuntimeError(tr('Нужен доступ к мыши'))
            with closing(InputDevice(path)) as dev:
                if dev.info.vendor != 0x046d or dev.info.product not in (0x409f, 0xc098):
                    raise RuntimeError(tr('Устройство изменилось'))
                if self.detect:
                    self.listen(dev)
                else:
                    self.route(dev)
        except Exception as exc:
            self.status = str(exc)

    def listen(self, dev):
        path = raw_path()
        with button_reports(path) if path else nullcontext() as spy:
            readers = [dev, spy.stream] if spy else [dev]
            self.status = (tr('Нажмите G4–G8 • ЛКМ или Esc — отмена') if spy else
                           tr('Нажмите боковую кнопку в течение 10 секунд'))
            end = time.monotonic() + 10
            while not self.stop.is_set() and time.monotonic() < end:
                ready = select.select(readers, [], [], .05)[0]
                if spy and spy.stream in ready:
                    report = spy.stream.read(64)
                    if not report:
                        raise RuntimeError(tr('Мышь отключена'))
                    mask = physical_buttons(report, spy.feature)
                    if mask & 7:
                        break
                    for slot, code in PHYSICAL.items():
                        if mask & (1 << slot):
                            self.result = code
                            self.status = tr('Кнопка выбрана')
                            return
                if dev in ready:
                    for ev in dev.read():
                        if ev.type == E.EV_KEY and ev.value == 1 and E.BTN_SIDE <= ev.code < 288:
                            self.result = ev.code
                            self.status = tr('Кнопка выбрана')
                            return
        self.status = tr('Определение завершено')

    def route(self, dev):
        fcntl.ioctl(dev.fd, EVIOCSCLOCKID, struct.pack('i', time.CLOCK_MONOTONIC))
        caps = dev.capabilities()
        if not all(b.keys() <= set(caps[E.EV_KEY]) for b in self.variants):
            raise RuntimeError(tr('Кнопка недоступна'))
        keys = {key for variant in self.variants for spec in variant.values() for phase in spec['steps']
                for chord, _, _ in phase for key in chord}
        caps[E.EV_KEY] = sorted(keys.union(caps[E.EV_KEY]))
        with OutputMouse({k: caps[k] for k in (E.EV_KEY, E.EV_REL)}, name=NAME) as out:
            self.repeat = Playback(out, self.bindings)
            # While KDE registers the virtual mouse, discard events already
            # delivered through the physical one, including high-rate motion.
            ready = time.monotonic() + .55
            while time.monotonic() < ready:
                if self.stop.is_set():
                    return
                if select.select([dev], [], [], .02)[0]:
                    list(dev.read())
            sync_pointer(dev.path)
            # Ignore reports that arrived before exclusive input was enabled.
            while select.select([dev], [], [], 0)[0]:
                list(dev.read())
            release_limit = time.monotonic() + 4
            while dev.active_keys():
                self.status = tr('Отпустите кнопки мыши для запуска')
                if self.stop.is_set():
                    return
                if time.monotonic() >= release_limit:
                    raise RuntimeError(tr('Отпустите кнопки и повторите'))
                if select.select([dev], [], [], .02)[0]:
                    list(dev.read())
            with dev.grab_context():
                try:
                    self.ready = True
                    self.status = tr('Макросы включены')
                    while not self.stop.is_set():
                        deadline = self.repeat.deadline
                        wait = .04 if deadline is None else min(.04, max(0, deadline - time.monotonic()))
                        ready = select.select([dev], [], [], wait)[0]
                        while not self.changes.empty():
                            self.bindings = self.changes.get()
                            self.repeat.rebind(self.bindings)
                        if ready:
                            for ev in dev.read():
                                self.repeat.event(ev, time.monotonic())
                        self.repeat.tick(time.monotonic())
                finally:
                    self.repeat.stop()
            self.status = tr('Макросы выключены')
