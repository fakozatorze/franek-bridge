import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, Mock
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'franek_bridge_release'))
import admin, panel, controls, management, test as core, registry


class Offline(unittest.TestCase):
    def test_from_sheet_to_report(self):
        with tempfile.TemporaryDirectory() as td, patch.object(admin,'CONFIG',Path(td)), patch.object(admin,'DATA',Path(td)), patch.object(core,'h',create=True), patch.object(core,'snapshot',return_value={}):
            calls=[]
            def api(path,body):
                calls.append(path)
            def backup(h):
                calls.append('backup')
                return 'abc'
            with patch.object(admin,'backup',backup), patch.object(core,'ha',api):
                request = [['reload','script'],['reload','automation']]
                msg = core.execute('session',json.dumps(request),{})
                self.assertIn(panel.current()['ticket'],msg)
                admin.process(core)
                self.assertEqual(calls,[])
                panel.decide('owner',panel.token('owner',panel.current()),'approve',core.save)
                admin.process(core)
                admin.process(core)
                self.assertEqual(calls,['backup','services/script/reload','services/automation/reload'])
                result = json.loads((Path(td)/'progress.json').read_text())
                self.assertEqual(result['done'],2)
                self.assertEqual(result['backup'],'abc')

    def test_partial(self):
        with tempfile.TemporaryDirectory() as td, patch.object(admin,'CONFIG',Path(td)), patch.object(admin,'DATA',Path(td)), patch.object(core,'h',create=True), patch.object(core,'snapshot',return_value={}):
            with patch.object(admin,'backup',return_value='backup'), patch.object(core,'ha',side_effect=[{},TimeoutError()]) as api:
                core.execute('session',json.dumps([['reload','script'],['reload','automation'],['reload','scene']]),{})
                panel.decide('owner',panel.token('owner',panel.current()),'approve',core.save)
                admin.process(core)
                state = json.loads((Path(td)/'progress.json').read_text())
                self.assertEqual(state['done'],1)
                self.assertIn('STOP',state['stage'])
                self.assertEqual(api.call_count,2)

    def test_card(self):
        old={'views':[{'cards':[]}]}
        card={'type':'tile','entity':'light.example'}
        new={'views':[{'cards':[card]}]}
        spec={'path':'fb-demo','view':0,'op':'add','index':0,'card':card,'revision':management.digest(old)}
        with tempfile.TemporaryDirectory() as td, patch.object(registry,'command',side_effect=[old,old,None,new,new,None]) as r:
            registry.cards(json.dumps(spec),Path(td),core.save)
            management.perform('dashboard_undo:fb-demo','confirm',core,Path(td))
            self.assertEqual(r.call_args.kwargs['config'],old)

    def test_setup(self):
        c=Mock(profile={'integrations':['demo']})
        c.ha.side_effect=[{'type':'form','flow_id':'id1'},{'type':'create_entry'}]
        self.assertEqual(management.perform('setup:demo','{}',c,Path('.')),'ZLECONO')
        self.assertEqual(c.ha.call_count,2)

    def test_app(self):
        with patch.object(core,'snapshot',return_value={}), patch.object(core,'h',create=True), patch.object(admin,'supervisor') as api:
            api.side_effect=[dict(slug='core_demo',available=True,installed=False,arch=['amd64']),
                             {},dict(addons=[dict(slug='core_demo',version='1')])]
            self.assertEqual(admin.perform('app:core_demo','install',core),'ZWERYFIKOWANO')
            self.assertEqual(api.call_args_list[1].args,(core.h,'store/addons/core_demo/install',{}))

    def test_trace(self):
        with patch.object(registry,'command',return_value=[dict(state='stopped',secret='hidden')]):
            result = management.report('trace','automation:demo',core)
            self.assertNotIn('hidden', result)

    def test_schedule(self):
        with patch.object(registry,'command') as api:
            management.perform('schedule:fb_demo','{"monday":[]}',core,Path('.'))
            api.assert_called_once_with('schedule/update',schedule_id='fb_demo',monday=[])
