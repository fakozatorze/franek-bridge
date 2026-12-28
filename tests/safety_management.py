import json
import tempfile
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'franek_bridge_release'))
import admin, management, test as core, guardian, controls


class Reviewed(unittest.TestCase):
    def setUp(self):
        self.mock = Mock(profile={'phones':['mobile_app_demo']})
        self.mock.save = core.save

    def test_edit(self):
        with tempfile.TemporaryDirectory() as d:
            old = {'alias':'old','action':[]}
            new = dict(old,alias='new')
            p = json.dumps(dict(changes={'alias':'new'},revision=management.digest(old)))
            self.mock.ha.side_effect = [old,old,{},new,new,new,{},old]
            management.perform('rule:automation:demo',p,self.mock,Path(d))
            management.perform('rollback:automation:demo','confirm',self.mock,Path(d))
            self.assertEqual(self.mock.ha.call_args_list[-2].args[1],old)

    def test_conflict(self):
        self.mock.ha.return_value = {'alias':'edited'}
        with self.assertRaises(ValueError):
            management.edit('automation:demo','{"revision":"obsolete"}',False,self.mock,Path('.'))
        self.assertEqual(self.mock.ha.call_count,1)

    def test_protected(self):
        for op,v in [('mobile:mobile_app_demo','command_location_update'),
                     ('mobile:unknown','x'),('entry:unknown','remove'),
                     ('repository:add','https://invalid.local/x/y'),
                     ('rule:automation:../x','{}'),('app_options:self','{}'),
                     ('setup:other','{}'),('dashboard_undo:../x','confirm')]:
            with self.assertRaises(ValueError):
                management.perform(op,v,self.mock,Path('.'))
        self.mock.ha.assert_not_called()

    def test_account(self):
        for user in [dict(is_owner=True),dict(is_owner=False,system_generated=True),
                     dict(is_owner=False,system_generated=False,group_ids=['system-admin'])]:
            with patch.object(management.registry,'command', return_value=[dict(user,id='a')]) as m:
                with self.assertRaises(ValueError):
                    management.perform('account:a','deactivate',self.mock,Path('.'))
                self.assertEqual(m.call_count,1)

    def test_phone(self):
        management.perform('mobile:mobile_app_demo','test',self.mock,Path('.'))
        self.mock.ha.assert_called_once_with('services/notify/mobile_app_demo',dict(message='test',title='Franek Bridge'))

    def test_order(self):
        with self.assertRaises(ValueError):
            admin.propose([['host_reboot','confirm'],['app:demo','start']],core.save)

    def test_guard(self):
        self.assertFalse(guardian.stale(301,'KOPIA'))
        self.assertTrue(guardian.stale(301,''))
        self.assertTrue(guardian.stale(14401,'KOPIA'))

    def test_cost(self):
        s={'sensor.k':dict(state='2000',attributes=dict(device_class='energy',unit_of_measurement='Wh'))}
        self.assertEqual(json.loads(controls.energy(s,{'tariffs':{'sensor.k':1.5}}))['sensor.k']['PLN'],3)

    def test_hacs(self):
        with patch.object(management.registry,'command',side_effect=[
            [dict(domain='hacs',entry_id='one')],
            [dict(config_entry_id='one',entity_id='update.hacs_demo'),dict(config_entry_id='two',entity_id='update.other')]]):
            self.assertEqual(json.loads(management.report('hacs','list',core)),['update.hacs_demo'])
