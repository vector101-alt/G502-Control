import unittest
from unittest.mock import Mock, patch
from evdev import InputEvent, ecodes as E
from engine import OutputMouse, EVENT
from macros import binding, Playback
from pointer import NAME, SPEED, FLAT, ADAPTIVE, mirror


class PointerTests(unittest.TestCase):
    def test_kde_profiles(self):
        for flat in (False,True):
            source, target = Mock(), Mock()
            src = {'name':'Logitech G502 X LS', SPEED:-.8, FLAT:flat, ADAPTIVE:not flat}
            dst = {'name':NAME, SPEED:0., FLAT:not flat, ADAPTIVE:flat}
            source.GetAll.return_value = src
            target.GetAll.return_value = dst
            def change(interface, key, value, **kw):
                dst[key] = value
                if key in (FLAT, ADAPTIVE):
                    dst[ADAPTIVE if key==FLAT else FLAT] = not value
            target.Set.side_effect = change
            self.assertEqual(mirror(source,target),(-.8,flat))
            source.Set.assert_not_called()
            self.assertEqual(target.Set.call_count,2)

    def test_motion_all_modes(self):
        for mode in range(4):
            for interval in (1,2,4,8):
                with self.subTest(mode=mode,interval=interval):
                    spec = binding()
                    spec['mode'] = mode
                    if mode == 3:
                        spec['steps'][1] = spec['steps'][0]
                    output = Mock()
                    player = Playback(output,{279:spec})
                    events = []
                    for i in range(100):
                        now = i*interval/1000
                        if i in (5,45,65,90):
                            player.event(InputEvent(1,0,E.EV_KEY,279,int(i in (5,65))),now)
                        for kind, code, value in [(2,0,i-50),(2,1,100-i),(0,0,0)]:
                            ev = InputEvent(1,i*interval*1000,kind,code,value)
                            events.append((ev.sec,ev.usec,kind,code,value))
                            player.event(ev,now)
                        player.tick(now)
                    with patch('engine.os.write') as write:
                        for args in output.write_event.call_args_list:
                            OutputMouse.write_event(output,args.args[0])
                        actual = [EVENT.unpack(c.args[1]) for c in write.call_args_list]
                    self.assertEqual(actual,events)
