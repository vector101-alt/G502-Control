from i18n import tr
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from devices import discover
from session import connected


class DeviceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pointer(1, '409f', 'usb-a/input2:1')
        self.raw(1, '409F', 'usb-a/input2:1', '0')

    def pointer(self, number, product, phys, rel='1943'):
        dev = self.root / f'input/event{number}/device'
        (dev / 'id').mkdir(parents=True)
        (dev / 'capabilities').mkdir()
        (dev / 'id/vendor').write_text('046d')
        (dev / 'id/product').write_text(product)
        (dev / 'phys').write_text(phys)
        (dev / 'capabilities/rel').write_text(rel)

    def raw(self, number, product, phys, online):
        dev = self.root / f'hidraw/hidraw{number}/device'
        battery = dev / 'power_supply/hidpp_battery_0'
        battery.mkdir(parents=True)
        (battery / 'online').write_text(online)
        (dev / 'uevent').write_text(f'HID_ID=0003:0000046D:0000{product}\nHID_PHYS={phys}\n')

    def test_hotplug(self):
        receiver = discover(self.root)
        self.assertEqual(receiver.raw, '/dev/hidraw1')
        with patch('session.discover', return_value=receiver):
            self.assertIsNone(connected())
        self.pointer(2, 'c098', 'usb-b/input1', '0')
        self.pointer(3, 'c098', 'usb-b/input0')
        for i in range(2):
            self.raw(i+2, 'C098', f'usb-b/input{i}', '0')
        self.assertIsNone(discover(self.root).raw)
        self.raw(4, 'C098', 'usb-b/input2', '1')
        cable = discover(self.root)
        self.assertTrue(cable.wired)
        self.assertEqual(cable.event, '/dev/input/event3')
        self.assertEqual(cable.raw, '/dev/hidraw4')
        self.assertEqual(cable.power('online'), '1')
        (self.root / 'input/event3/device/id/product').unlink()
        (receiver.battery / 'online').write_text('1')
        self.assertEqual(discover(self.root), receiver)
        self.assertEqual(receiver.power('online'), '1')

    def test_battery(self):
        from battery import battery_info
        from devices import Mouse
        mouse = Mouse('event', True, battery=self.root)
        for status, value, expected, level, charging in [
            ('Charging', '55', '55%  ·  ' + tr('Заряжается'), 55, True),
            ('Full', '100', '100%  ·  ' + tr('Заряжена'), 100, False),
            ('Not charging', '0', '0%  ·  ' + tr('Не заряжается'), 0, False),
            ('Unknown', '101', tr('Заряд неизвестен'), None, False),
            ('Unknown', '', tr('Заряд неизвестен'), None, False),
        ]:
            (self.root / 'capacity').write_text(value)
            (self.root / 'status').write_text(status)
            self.assertEqual(battery_info(mouse), ('USB  ·  ' + expected, level, charging))
        receiver = discover(self.root)
        (receiver.battery / 'capacity').write_text('20')
        (receiver.battery / 'status').write_text('Discharging')
        self.assertEqual(battery_info(receiver), (tr('Нет подключения'), None, False))
        (receiver.battery / 'online').write_text('1')
        self.assertEqual(battery_info(receiver), ('LIGHTSPEED  ·  20%  ·  ' + tr('От батареи'), 20, False))
