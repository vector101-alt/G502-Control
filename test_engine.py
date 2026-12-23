import unittest
from unittest.mock import Mock, call
from evdev import InputEvent
from engine import Playback, E
from macros import binding


class TestRepeat(unittest.TestCase):
    def setUp(self):
        self.out = Mock()
        self.r = Playback(self.out, {276: binding()})

    def key(self, code, value, t=0):
        self.r.event(InputEvent(0, 0, E.EV_KEY, code, value), t)

    def test_hold(self):
        self.key(E.BTN_EXTRA, 1)
        for i in range(1000):
            self.r.tick(i / 1000)
        self.key(E.BTN_EXTRA, 0, 1)
        self.r.tick(2)
        self.assertEqual(self.r.count, 20)
        self.assertEqual(self.out.write.call_args_list,
                         [call(E.EV_KEY, E.BTN_LEFT, v) for v in (1, 0)] * 20)
        self.out.write_event.assert_not_called()

    def test_release_mid_click(self):
        self.key(E.BTN_EXTRA, 1)
        self.r.tick(0)
        self.key(E.BTN_EXTRA, 0, .003)
        self.r.tick(1)
        self.assertFalse(self.r.owners[272])
        self.assertEqual(self.r.count, 1)

    def test_drag(self):
        self.key(E.BTN_EXTRA, 1)
        self.r.tick(0)
        self.key(E.BTN_LEFT, 1)
        self.r.tick(1)
        self.key(E.BTN_EXTRA, 0)
        self.assertTrue(self.r.owners[272])
        self.key(E.BTN_LEFT, 0)
        self.assertFalse(self.r.owners[272])

    def test_passthrough(self):
        self.key(E.BTN_RIGHT, 1)
        self.r.event(InputEvent(0, 0, E.EV_REL, E.REL_X, 42), 0)
        self.assertEqual(self.out.write_event.call_count, 1)
        self.out.write.assert_called_once_with(E.EV_KEY, E.BTN_RIGHT, 1)

    def test_dropped(self):
        with self.assertRaises(RuntimeError):
            self.r.event(InputEvent(0, 0, E.EV_SYN, E.SYN_DROPPED, 0), 0)


class TestLearn(unittest.TestCase):
    def test_wireless_buttons(self):
        from engine import Worker
        from unittest.mock import patch
        from contextlib import nullcontext
        for mask, expected in [(8,275),(32,276),(16,277),(1024,278),(512,279),(1,None)]:
            with self.subTest(mask=mask):
                spy = Mock(feature=10)
                spy.stream.read.return_value = (bytes([17,1,10,0])+mask.to_bytes(2)).ljust(20,b'\0')
                worker = Worker({},True)
                with patch('engine.raw_path',return_value='mouse'), \
                     patch('engine.button_reports',return_value=nullcontext(spy)), \
                     patch('engine.select.select',return_value=([spy.stream],[],[])):
                    worker.listen(Mock())
                self.assertEqual(worker.result,expected)
