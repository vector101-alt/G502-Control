from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from mouse_memory import simple_dpi, Memory, DIRECTORY, SLOTS, enabled_slots, directory_for
from onboard import checked, seal
from sensor import Limits, decode, SensorBar


class FakeMouse:
    def __init__(self, folder):
        self.folder = folder
        self.sector = self.current = SLOTS[0]
        self.data = seal(bytes.fromhex('0102002003b00440066009800c') + bytes(range(240)))
        self.disk = dict.fromkeys(SLOTS, self.data)
        self.disk[DIRECTORY] = seal(bytes.fromhex('0001010000020100000300000004000000050000') + bytes(233))
        self.writes = []
        self.level = 2

    def read(self, sector):
        return checked(self.disk[sector])

    def call(self, fn, args=None):
        if fn == 4:
            return self.current
        if fn == 3:
            assert args in enabled_slots(self.read(DIRECTORY))
            self.current = args
        elif fn == 12:
            self.level = args[0]
        elif fn == 11:
            return bytes([self.level])
        else:
            raise AssertionError(fn)

    def write_verified(self, sector, data):
        self.disk[sector] = checked(data)
        assert self.current in enabled_slots(self.read(DIRECTORY))
        self.writes.append(sector)


class MemoryTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p = FakeMouse(Path(folder.name))
        self.memory = Memory.read(self.p)
        self.settings = {s: decode(d, 0) for s, d in self.memory.data.items()}
        self.limits = Limits(100, 25600, 50, (1, 2, 4, 8))

    def apply(self, enabled, active):
        self.memory.apply(self.p, self.limits, enabled, active, self.settings)

    def test_swap_active_and_edit_disabled(self):
        a,b,c,d,e = SLOTS
        before = self.p.disk.copy()
        for sector in (c,e):
            self.settings[sector] = replace(self.settings[sector], default=1, shift=4,
                                            levels=(400,650,1200,1550,1750))
        self.apply({c}, c)
        self.assertEqual(self.p.current, c)
        self.assertEqual(self.p.level, 1)
        self.assertEqual(enabled_slots(self.p.read(DIRECTORY)), {c})
        self.assertEqual(self.p.writes, [c,e,DIRECTORY,DIRECTORY])
        for sector in (a,b,d):
            self.assertEqual(before[sector], self.p.read(sector))
        for sector in (c,e):
            self.assertEqual(self.p.read(sector)[13:-2], before[sector][13:-2])
            self.assertEqual(decode(self.p.read(sector), 0), self.settings[sector])
        backups = {f.stem: f.read_bytes() for f in self.p.folder.rglob('*.bin')}
        self.assertEqual(backups, {s.hex():before[s] for s in (c,e,DIRECTORY)})

    def test_selection_only_no_flash(self):
        self.apply(set(SLOTS[:2]), SLOTS[0])
        self.assertEqual(self.p.writes, [])
        self.apply(set(SLOTS[:2]), SLOTS[1])
        self.assertEqual(self.p.current, SLOTS[1])
        self.assertEqual(self.p.writes, [])

    def test_no_disabled_target_or_invalid_settings(self):
        for enabled in (set(), {SLOTS[1]}):
            with self.assertRaises(ValueError):
                self.apply(enabled, SLOTS[0])
        self.settings[SLOTS[4]] = replace(self.settings[SLOTS[4]], default=5)
        with self.assertRaises(ValueError):
            self.apply(set(SLOTS), SLOTS[0])
        self.assertFalse(self.p.writes)

    def test_conflict(self):
        self.p.disk[DIRECTORY] = directory_for(self.memory.directory, set(SLOTS))
        with self.assertRaises(ValueError):
            self.apply({SLOTS[0]}, SLOTS[0])
        self.p.disk[DIRECTORY] = self.memory.directory
        self.p.current = SLOTS[1]
        with self.assertRaises(ValueError):
            self.apply({SLOTS[0]}, SLOTS[0])
        self.assertFalse(self.p.writes)

    def test_invalid_directory(self):
        with self.assertRaises(ValueError):
            enabled_slots(seal(bytes(253)))
        with self.assertRaises(RuntimeError):
            enabled_slots(bytes(255))

    def test_shared_dpi(self):
        original = replace(self.settings[SLOTS[0]], default=1, shift=1)
        self.assertEqual(simple_dpi(original, 1200, 1200), original)
        aim = simple_dpi(original, 1200, 600)
        self.assertEqual(aim.levels, (600,1200,1600,2400,3200))
        self.assertEqual((aim.default, aim.shift), (1,0))
        main = simple_dpi(original, 2400, 1200)
        self.assertEqual(main.levels, original.levels)
        self.assertEqual((main.default, main.shift), (3,1))

    def test_watch_g9(self):
        bar = Mock(selection=(SLOTS[0], 2))
        with patch('sensor.open', return_value=nullcontext(Mock())), patch('sensor.Hidpp') as hid:
            hid.return_value.call.side_effect = [bytes([9]), SLOTS[0], bytes([2]),
                                                  bytes([9]), SLOTS[1], bytes([1])]
            SensorBar.check_slot(bar, 'mouse')
            bar.reload.assert_not_called()
            SensorBar.check_slot(bar, 'mouse')
            bar.reload.assert_called_once()
