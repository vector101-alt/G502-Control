import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from onboard import Profile, SLOTS, checked, replace, mapping, crc_hqx


class TestOnboard(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = self.p = Profile.__new__(Profile)
        p.folder = Path(folder.name)
        p.sector = b'\0\1'
        body = bytearray(253)
        body[48:52] = bytes.fromhex('9007ff00')
        self.original = self.memory = p.data = bytes(body) + crc_hqx(body,65535).to_bytes(2)
        p.call = Mock(side_effect=self.call)
        p.read = lambda: checked(self.memory)

    def call(self, fn, args=b''):
        if fn == 4:
            return self.p.sector
        if fn == 6:
            self.assertEqual(args, bytes.fromhex('0001000000ff'))
            self.pending = b''
        if fn == 7:
            self.pending += args
        if fn == 8:
            self.memory = self.pending

    def test_roundtrip(self):
        for code in SLOTS:
            self.p.update(code)
            self.p.call.reset_mock()
            self.p.update(code)
            self.p.call.assert_not_called()
        for code, slot in SLOTS.items():
            pos = 32 + 4*slot
            self.assertEqual(self.memory[pos:pos+4], mapping(code))
            self.p.update(code, True)
        self.assertEqual(self.memory, self.original)

    def test_invalid_crc(self):
        with self.assertRaises(RuntimeError):
            replace(bytes(255), 277, mapping(277))

    def test_conflict(self):
        with self.assertRaises(RuntimeError):
            replace(replace(self.original, 278, mapping(277)), 277, mapping(277))

    def test_profile_changed(self):
        self.p.read = lambda: b''
        with self.assertRaises(RuntimeError):
            self.p.update(277)
        self.assertEqual(self.memory, self.original)
