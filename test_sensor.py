from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock
from binascii import crc_hqx
from sensor import capabilities, decode, encode, DeviceSensor
from onboard import Profile


class TestSensor(TestCase):
    def setUp(self):
        self.limits = capabilities(bytes.fromhex('000064e0326400'),0x8b)
        raw = bytes.fromhex('0102002003b00440066009800c') + bytes(range(240))
        self.raw = raw + crc_hqx(raw,65535).to_bytes(2)
        self.current = decode(self.raw,2)

    def test_roundtrip(self):
        self.assertEqual(self.limits.intervals,(1,2,4,8))
        self.assertEqual(self.current.levels,(800,1200,1600,2400,3200))
        self.assertEqual(encode(self.raw,self.current,self.limits),self.raw)

    def test_each_rate(self):
        for interval in self.limits.intervals:
            settings = replace(self.current, levels=(100,450,900,2300,25600),
                               default=1,shift=2,interval=interval)
            encoded = encode(self.raw,settings,self.limits)
            self.assertEqual(encoded[13:-2],self.raw[13:-2])
            self.assertEqual(decode(encoded,2),settings)

    def test_reject_invalid(self):
        for bad in (dict(levels=(100,120,150,200,250)),dict(interval=3),
                    dict(default=5),dict(active=-1),dict(shift=7)):
            with self.assertRaises(ValueError):
                encode(self.raw,replace(self.current,**bad),self.limits)

    def test_switch_without_flash(self):
        p = Profile.__new__(Profile)
        p.folder, p.data, p.sector = 'folder', self.raw, b'\0\2'
        p.call = Mock(side_effect=[p.sector,p.sector,b'\2',b'',b'\1'])
        p.backup = Mock()
        d = DeviceSensor.__new__(DeviceSensor)
        d.p, d.limits = p, self.limits
        d.live = Mock(return_value=(1200,1))
        d.apply((p.folder,p.data),replace(self.current,active=1))
        p.call.assert_any_call(12,b'\1')
        p.backup.assert_not_called()
        with self.assertRaises(RuntimeError):
            d.apply(('other',p.data),self.current)
