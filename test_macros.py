import unittest
from unittest.mock import Mock,call
from evdev import InputEvent, ecodes as E
from macros import Playback,binding


class Timeline(unittest.TestCase):
    def setUp(self):
        self.out = Mock()
        self.a, self.b = binding(), binding(273)
        self.player = Playback(self.out,{275:self.a,276:self.b})

    def press(self, code, value, now=0):
        self.player.event(InputEvent(0,0,1,code,value),now)

    def test_concurrent(self):
        self.press(275,1)
        self.press(276,1)
        self.press(275,0)
        self.assertTrue(self.player.owners[273])
        self.assertFalse(self.player.owners[272])
        self.player.stop()
        self.assertFalse(any(self.player.owners.values()))

    def test_toggle(self):
        self.a['mode']=2
        self.press(275,1)
        self.press(275,0)
        self.player.tick(.026)
        self.player.tick(.052)
        self.assertEqual(self.player.count,2)
        self.press(275,1,.053)
        self.assertFalse(self.player.owners[272])
        self.assertFalse(self.player.jobs)

    def test_shared_modifier(self):
        self.a['steps'][0]=[[[29,46],25,25]]
        self.b['steps'][0]=[[[29,47],25,25]]
        self.press(275,1)
        self.press(276,1)
        self.press(275,0)
        self.assertTrue(self.player.owners[29])
        self.press(276,0)
        self.assertEqual(self.out.write.call_args_list,
                         [call(1,k,v) for k,v in [(29,1),(46,1),(47,1),(46,0),(47,0),(29,0)]])

    def test_once(self):
        self.a.update(mode=0,steps=[[[[29,46],30,10],[[29,47],20,10]],[],[]])
        self.press(275,1)
        self.press(275,0)
        for t in (.03,.041,.065,.08):
            self.player.tick(t)
        self.assertFalse(self.player.jobs)
        self.assertFalse(any(self.player.owners.values()))
        self.assertEqual(self.out.write.call_count,8)

    def test_phases(self):
        self.a.update(mode=3,steps=[[[[30],10,10]],[[[31],10,10]],[[[32],10,10]]])
        self.press(275,1)
        self.player.tick(.01)
        self.player.tick(.02)
        self.assertTrue(self.player.owners[31])
        self.press(275,0,.022)
        self.assertFalse(self.player.owners[31])
        self.assertTrue(self.player.owners[32])
        self.player.tick(.033)
        self.player.tick(.05)
        self.assertFalse(self.player.jobs)
