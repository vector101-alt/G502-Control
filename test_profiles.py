import unittest
from unittest.mock import Mock
from evdev import InputEvent
from profiles import Profiles,BASE
from macros import binding,Playback


class Rules(unittest.TestCase):
    def setUp(self):
        self.db = {}
        self.settings = Mock(value=self.db.get, setValue=self.db.__setitem__)
        self.default = {279: binding(enabled=True)}
        self.p = Profiles(self.settings,self.default)

    def test_select_and_persist(self):
        self.p.update('Игра','GAME.EXE, steam_app_123')
        self.p.data['Игра']['bindings'][279]['steps'][0][0][1] = 50
        self.p.save()
        p = Profiles(self.settings,self.default)
        self.assertEqual(p.match('Game.exe'),'Игра')
        self.assertEqual(p.match('steam_app_123'),'Игра')
        self.assertEqual(p.match('game.exe2'),BASE)
        self.assertEqual(p.data[BASE]['bindings'][279]['steps'][0][0][1],25)
        self.assertEqual(p.data['Игра']['bindings'][279]['steps'][0][0][1],50)
        self.assertEqual(list(p.active(False)),['Игра'])
        self.assertEqual(list(p.active(True)),[BASE,'Игра'])

    def test_conflict_and_rename(self):
        self.p.update('Game','game')
        with self.assertRaises(ValueError):
            self.p.update('Other','GAME')
        self.p.update('Новый','newgame',editing=True)
        self.assertEqual(self.p.match('game'),BASE)
        self.assertEqual(self.p.match('newgame'),'Новый')
        self.p.update('Пустой','',duplicate=False)
        self.assertNotIn('Пустой',self.p.active(True))
        self.assertFalse(self.p.active(False)['Пустой'])

    def test_rebind(self):
        for mode in range(4):
            self.default[279]['mode']=mode
            play=Playback(Mock(),self.default)
            play.event(InputEvent(0,0,1,272,1),0)
            play.event(InputEvent(0,0,1,279,1),.01)
            play.rebind({279:dict(binding(273),mode=3,steps=[[],[],[[[273],10,10]]])})
            self.assertFalse(play.jobs)
            self.assertEqual(play.owners[272],{None})
            play.event(InputEvent(0,0,1,279,0),.02)
            self.assertFalse(play.jobs)
            play.event(InputEvent(0,0,1,272,0),.03)
            self.assertFalse(any(play.owners.values()))

    def test_release_passthrough(self):
        play=Playback(Mock(),{})
        play.event(InputEvent(0,0,1,279,1),0)
        play.rebind(self.default)
        play.event(InputEvent(0,0,1,279,0),.01)
        self.assertFalse(play.owners[279])
