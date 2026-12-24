"""Nonblocking playback. Each trigger owns its own timeline."""
from i18n import tr
from evdev import ecodes as E

MODES = [tr('Один раз'), tr('Пока удерживаю'), tr('До повторного нажатия'), tr('По фазам')]
STAGES = [tr('Нажатие'), tr('Удержание'), tr('Отпускание')]


def binding(target=272, delay=50, enabled=False):
    return dict(enabled=enabled, mode=1, name='', steps=[[[[target], delay//2, delay-delay//2]], [], []])


class Playback:
    def __init__(self, out, bindings):
        self.out = out
        self.bindings = bindings
        self.jobs = {}
        self.held = set()
        self.suppressed = set()
        self.owners = {}
        self.count = 0

    @property
    def deadline(self):
        return min((job[0] for job in self.jobs.values()), default=None)

    def key(self, owner, code, down):
        owners = self.owners.setdefault(code, set())
        before = bool(owners)
        if down:
            owners.add(owner)
        else:
            owners.discard(owner)
        if before != bool(owners):
            self.out.write(E.EV_KEY, code, int(bool(owners)))
            if down and owner and 272 <= code <= 274:
                self.count += 1

    def cancel(self, trigger):
        self.jobs.pop(trigger, None)
        for code in reversed(list(self.owners)):
            if trigger in self.owners[code]:
                self.key(trigger, code, False)
        self.out.syn()

    def rebind(self, bindings):
        # Release macro-owned keys only. Real drags must survive Alt+Tab.
        for trigger in list(self.jobs):
            self.cancel(trigger)
        self.suppressed.update(self.held)
        self.held.clear()
        self.bindings = bindings

    def stop(self):
        for trigger in list(self.jobs):
            self.cancel(trigger)
        for code in self.owners:
            self.key(None, code, False)
        self.out.syn()

    def start(self, trigger, phase, now):
        self.jobs[trigger] = (now, phase, 0, False)
        self.advance(trigger, now)

    def event(self, ev, now):
        if ev.type == E.EV_SYN and ev.code == E.SYN_DROPPED:
            raise RuntimeError(tr('Потеря событий мыши. Включите макросы заново.'))
        if ev.type != E.EV_KEY:
            if ev.type in (E.EV_REL, E.EV_SYN):
                self.out.write_event(ev)
            return
        t = ev.code
        if t in self.suppressed:
            if ev.value == 0:
                self.suppressed.discard(t)
            return
        if t not in self.bindings or None in self.owners.get(t, ()):
            if ev.value == 2:
                self.out.write_event(ev)
            else:
                self.key(None, t, ev.value)
            return
        mode = self.bindings[t]['mode']
        if ev.value == 1 and t not in self.held:
            self.held.add(t)
            if t in self.jobs:
                self.cancel(t)
                if mode == 2:
                    return
            self.start(t, 0, now)
        elif ev.value == 0 and t in self.held:
            self.held.remove(t)
            if mode in (1, 3):
                self.cancel(t)
                if mode == 3:
                    self.start(t, 2, now)

    def advance(self, t, now):
        _, phase, i, releasing = self.jobs[t]
        spec = self.bindings[t]
        steps = spec['steps'][phase]
        if i >= len(steps):
            if spec['mode'] == 3 and phase != 2:
                phase = 1
                steps = spec['steps'][1]
            elif spec['mode'] not in (1, 2):
                steps = []
            if not steps:
                self.jobs.pop(t)
                return
            i = 0
        keys, duration, gap = steps[i]
        if releasing:
            for code in reversed(keys):
                self.key(t, code, False)
            self.jobs[t] = (now + gap/1000, phase, i+1, False)
        else:
            for code in keys:
                self.key(t, code, True)
            self.jobs[t] = (now + duration/1000, phase, i, True)
        self.out.syn()

    def tick(self, now):
        for t, job in list(self.jobs.items()):
            if now >= job[0]:
                self.advance(t, now)
