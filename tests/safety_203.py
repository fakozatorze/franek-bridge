import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, MagicMock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'franek_bridge_release'))
import admin, jobs, logview, main_yaml, management, registry, retry_read, test as core, verify
import requests


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stop = self.root/'STOP'
        for module, name in [(main_yaml,'ROOT'),(admin,'DATA'),(admin,'CONFIG')]:
            self.enterContext(patch.object(module,name,self.root))
        self.sleep = self.enterContext(patch('time.sleep'))
        self.c = Mock(owner='owner',save=core.save,now=core.now,err=core.err)
        self.c.controls.SERVICE = self.root/'service'
        self.c.ha.return_value = {'result':'valid'}

    def test_stop_in_progress(self):
        api = Mock(side_effect=[{'state':s} for s in ['stopping','stopping','stopped','stopped']])
        self.assertEqual(verify.app(api,'demo','stop',self.stop),'ZWERYFIKOWANO')
        self.assertTrue(all(len(call.args)==1 for call in api.call_args_list))

    def test_error_after_start(self):
        api = Mock(side_effect=[dict(state='stopped'),{},dict(state='started'),dict(state='error')])
        with self.assertRaisesRegex(verify.Failure,'error'):
            verify.app(api,'demo','start',self.stop)

    def test_start_stable(self):
        api = Mock(side_effect=[dict(state='stopped'),requests.Timeout(),dict(state='started'),
                                dict(state='starting'),dict(state='started'),dict(state='started')])
        self.assertEqual(verify.app(api,'demo','start',self.stop),'ZWERYFIKOWANO')
        self.assertEqual(sum(len(x.args)==2 for x in api.call_args_list),1)

    def test_trace(self):
        for result in ('finished','error'):
            row = dict(run_id='new',state='stopped',script_execution=result)
            ha = Mock(side_effect=[[],dict(state='off')])
            with patch.object(registry,'command',side_effect=[[],[row],row]):
                if result=='finished':
                    self.assertEqual(verify.script(ha,'fb_a',self.stop),'ZWERYFIKOWANO')
                else:
                    with self.assertRaises(verify.Failure):
                        verify.script(ha,'fb_a',self.stop)
            self.assertEqual(sum(len(x.args)>1 for x in ha.call_args_list),1)

    def test_old_trace(self):
        row = dict(run_id='old',state='stopped',script_execution='finished')
        with patch.object(registry,'command',return_value=[row]):
            self.assertIn('NIEPOTWIERDZONE',verify.script(Mock(return_value=[]),'fb_a',self.stop))

    def test_loaded(self):
        keys = {'sensor.temp'}
        self.c.ha.side_effect = [[dict(entity_id='sensor.temp',state=s)] for s in ('unavailable','15')]
        with patch.object(verify,'entries',return_value={'a':dict(state='loaded')}),patch.object(verify,'entities',return_value=keys):
            self.assertEqual(verify.loaded(self.c,'a',self.stop,keys),'ZWERYFIKOWANO')
            self.assertEqual(self.c.ha.call_count,2)
            self.assertIn('BRAKUJE',verify.loaded(self.c,'a',self.stop,{'sensor.other'}))

    def test_options(self):
        data = dict(domain='demo',state='loaded')
        self.c.ha.side_effect = [dict(type='form',flow_id='flow',data_schema=[dict(name='interval')]),
                                 dict(type='create_entry')]
        with patch.object(verify,'entries',return_value={'a':data}),patch.object(verify,'entities',return_value=set()):
            args = dict(expected=management.entry_info('a'),steps=[dict(interval=20)])
            result = management.perform('configure_entry:a',json.dumps(args),self.c,self.root)
            self.assertIn('WYKONANO',result)
            self.assertEqual(self.c.ha.call_args.args[0],'config/config_entries/options/flow/flow')

    def test_denied(self):
        for domain,fields in [('auth',{}),('demo',{'password':'x'}),('demo',{'account':{'token':'x'}})]:
            with self.assertRaises(ValueError):
                management.flow(self.c,domain,[fields])
        self.c.ha.assert_not_called()

    def test_remove_stale(self):
        with patch.object(verify,'entries',return_value={'a':dict(domain='demo',state='setup_error')}):
            args = dict(expected={},action='remove')
            with self.assertRaises(ValueError):
                management.perform('entry:a',json.dumps(args),self.c,self.root)
            self.c.h.delete.assert_not_called()

    def test_main(self):
        name = 'configuration.yaml'
        old = 'automation: !include automations.yaml\n# test\napi: !secret private\n'
        file = self.root/name
        file.write_text(old)
        rev = main_yaml.info(name)['revision']
        raw = json.dumps(dict(revision=rev,key='input_boolean',value={'fb_sample':{'name':'Test'}}))
        self.c.ha.return_value = dict(result='invalid')
        with self.assertRaisesRegex(verify.Failure,'cofnięto'):
            main_yaml.edit(name,raw,self.c,self.root)
        self.assertEqual(file.read_text(),old)
        self.c.ha.return_value = dict(result='valid')
        main_yaml.edit(name,raw,self.c,self.root)
        self.assertTrue(file.read_text().startswith(old))
        with self.assertRaisesRegex(verify.Failure,'KONFLIKT'):
            main_yaml.edit(name,raw,self.c,self.root)
        main_yaml.edit(name,json.dumps(dict(undo=True,revision=main_yaml.info(name)['revision'])),self.c,self.root)
        self.assertEqual(file.read_text(),old)

    def test_protect_files(self):
        (self.root/'scripts.yaml').symlink_to(self.root/'secrets.yaml')
        for name in ['scripts.yaml','../scripts.yaml','secrets.yaml']:
            with self.assertRaises(ValueError):
                main_yaml.info(name)

    def test_cloud(self):
        client = Mock()
        client.get.side_effect = [requests.Timeout(),Mock(status_code=429,headers={'Retry-After':'4'}),Mock(status_code=200)]
        self.assertEqual(retry_read.get(client,'url').status_code,200)
        self.sleep.assert_called_with(4)
        client.post.assert_not_called()

    def test_logs(self):
        self.c.h = MagicMock()
        self.c.h.get.return_value.__enter__.return_value.raw.read.return_value = (
            b'2025-01-01 01:00:00 ERROR [homeassistant.components.demo] old\n'
            b'2025-01-01 02:00:00 ERROR [homeassistant.components.demo] timeout myPrivateString\n'
            b'2025-01-01 02:00:00 ERROR [homeassistant.components.other] failed\n')
        result = logview.report(self.c,json.dumps(dict(source='core',level='error',integration='demo',since='2025-01-01T01:30:00')))
        self.assertNotIn('myPrivateString',result)
        self.assertIn('timeout',result)
        self.assertEqual(json.loads(result)['count'],1)

    def test_restart(self):
        worker = jobs.Worker(self.c)
        ticket = worker.submit('begin:one','[["reload","scene"]]').split()[-1]
        worker.submit('apply:one','[["reload","scene"]]')
        self.assertEqual(len(json.loads(worker.status('queue'))),2)
        restarted = jobs.Worker(self.c)
        self.assertIn('PRZERWANO',restarted.status(ticket))
        self.assertEqual(len(json.loads(restarted.status('list'))),2)
        self.assertTrue(restarted.queue.empty())
        self.c.ha.assert_not_called()

    def test_end_to_end(self):
        worker = jobs.Worker(self.c)
        with patch.object(admin,'backup',side_effect=['before','after']),patch.object(admin,'FILES',self.root/'files'):
            for cmd,payload in [('begin:one',[['file:fb_demo.yaml','a: 1']]),('apply:one',[['file:fb_demo.yaml','a: 2'],['restore_file:fb_demo.yaml','ok']]),('end:one',None)]:
                ticket = worker.submit(cmd,json.dumps(payload) if payload else 'ok').split()[-1]
                worker.handle(worker.queue.get_nowait())
            row = json.loads(worker.status(ticket))
            self.assertEqual(row['checks'],dict(total=1,verified=1,issues=[]))
            self.assertEqual((row['operations'],row['percent'],row['after']),(3,100,'after'))
            self.assertEqual((admin.FILES/'fb_demo.yaml').read_text(),'a: 1')

    def test_existing_stop(self):
        api = Mock(return_value={'state':'stopped'})
        self.assertEqual(verify.app(api,'demo','stop',self.stop),'ZWERYFIKOWANO')
        self.assertEqual(api.call_count,3)
        self.assertTrue(all(len(x.args)==1 for x in api.call_args_list))

    def test_failed_entry(self):
        data = dict(domain='demo',state='setup_error')
        self.c.B = 'test/'
        self.c.h.delete.return_value.status_code = 200
        args = dict(expected=dict(data,revision=management.digest(data)),action='remove')
        with patch.object(verify,'entries',side_effect=[{'a':data},{'a':data},{}]):
            self.assertEqual(management.perform('entry:a',json.dumps(args),self.c,self.root),'USUNIĘTO WPIS')
            self.c.h.delete.assert_called_once()

    def test_setup_multi(self):
        self.c.ha.side_effect = [['demo'],dict(type='form',flow_id='flow',data_schema=[dict(name='city')]),
                                 dict(type='form',flow_id='flow',data_schema=[dict(name='metric')]),
                                 dict(type='create_entry',result=dict(entry_id='a'))]
        with patch.object(verify,'entries',return_value={'a':dict(domain='demo',state='loaded')}),patch.object(verify,'entities',return_value=set()):
            result = management.perform('setup_flow:demo','[{"city":"test"},{"metric":true}]',self.c,self.root)
            self.assertEqual(result,'ZWERYFIKOWANO a')

    def test_external_change(self):
        name = 'scenes.yaml'
        p = self.root/name
        p.write_text('[]')
        def change(*args):
            p.write_text('# external\n[]')
            return {'result':'invalid'}
        self.c.ha.side_effect = change
        args = dict(revision=main_yaml.info(name)['revision'],key='fb_scene',value=dict(name='demo',entities={}))
        with self.assertRaisesRegex(verify.Failure,'równoległa'):
            main_yaml.edit(name,json.dumps(args),self.c,self.root)
        self.assertEqual(p.read_text(),'# external\n[]')

    def test_final_drift(self):
        self.c.ha.return_value = None
        work = dict(goals={'rule:script:fb_test':'revision','update:update.test':'2'})
        result = jobs.final_checks(work,self.c,{'update.test':dict(attributes=dict(installed_version='2',in_progress=False))})
        self.assertEqual(result,dict(total=2,verified=1,issues=['rule:script:fb_test']))

    def test_cloud_forbidden(self):
        client = Mock()
        client.get.return_value.status_code = 403
        self.assertEqual(retry_read.get(client,'url').status_code,403)
        client.get.assert_called_once()
        self.sleep.assert_not_called()
