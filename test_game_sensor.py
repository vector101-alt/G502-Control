from unittest import TestCase
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path
from game_sensor import plan,provision,seal,rate_copy,GameSensor
from profiles import Profiles
from onboard import checked


class SettingsTests(TestCase):
    def test_profile_save(self):
        cache={}
        settings=Mock(value=cache.get,setValue=cache.__setitem__)
        p=Profiles(settings,{})
        p.update('Test','game',dpi=1450,interval=2)
        p.save()
        p=Profiles(settings,{})
        self.assertEqual(p.sensors(p.active(True)),{'Основной':(0,0),'Test':(1450,2)})

    def test_slots(self):
        p=Mock()
        p.data=seal(bytes([1])+bytes(252))
        p.sector=b'\0\2'
        p.read.side_effect=lambda s:seal(bytes.fromhex('0001010000020100000300000004000000050000')+bytes(233)) if s==bytes(2) else p.data
        self.assertEqual(plan(p,[1]),({1:p.sector},[]))
        with self.assertRaises(ValueError):
            plan(p,[2])
        p.write_verified.assert_not_called()
        clone=rate_copy(p.data,2,2)
        self.assertEqual(clone[0],2)
        self.assertEqual(clone[1:160],p.data[1:160])
        self.assertEqual(clone[208:-2],p.data[208:-2])
        checked(clone)

    def test_verified_write(self):
        with TemporaryDirectory() as root:
            p=Mock(folder=Path(root),data=seal(bytes(253)),sector=b'\0\2')
            before=seal(bytes([1])*253)
            after=rate_copy(p.data,2,4)
            p.read.side_effect=[p.data,before]
            p.call.return_value=p.sector
            provision(p,[(b'\0\3',before,after)])
            self.assertEqual(next(Path(root).rglob('*.bin')).read_bytes(),before)
            p.write_verified.assert_called_once_with(b'\0\3',after)

    def test_changed_slot(self):
        with TemporaryDirectory() as root:
            p=Mock(folder=Path(root),data=seal(bytes(253)),sector=b'\0\2')
            p.read.return_value=p.data
            p.call.return_value=p.sector
            with self.assertRaises(ValueError):
                provision(p,[(b'\0\3',seal(bytes([1])*253),rate_copy(p.data,2,4))])
            p.write_verified.assert_not_called()
