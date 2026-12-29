import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock
import sys
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'franek_bridge_release'))
import admin, jobs, test as core, controls, channel, chat_access


class Auto(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for obj,key,value in [(admin,'DATA',self.root),(admin,'CONFIG',self.root),
                              (admin,'FILES',self.root/'files'),(controls,'SERVICE',self.root/'service'),
                              (core,'h',Mock()),(core,'ha',Mock(return_value={'result':'valid'})),
                              (core,'snapshot',Mock(return_value={})),(core,'owner','user@example.org')]:
            self.enterContext(patch.object(obj,key,value,create=True))
        self.backup=self.enterContext(patch.object(admin,'backup',side_effect=['first','last']))
        self.worker=jobs.Worker(core)
        self.enterContext(patch.object(core,'worker',self.worker))

    def submit(self,cmd,payload='[["reload","script"]]'):
        msg=core.execute(cmd,payload,{})
        self.assertIn('W KOLEJCE',msg)
        return self.worker.queue.get_nowait()

    def run_job(self,*args):
        item=self.submit(*args)
        self.worker.handle(item)
        return json.loads(self.worker.status(item[1]))

    def test_many(self):
        self.assertEqual(self.run_job('begin:example')['backup'],'first')
        self.run_job('apply:example')
        self.assertEqual(self.backup.call_count,1)
        result=self.run_job('end:example','ok')
        self.assertEqual(result['after'],'last')
        self.assertFalse(self.worker.work)
        self.assertFalse((self.root/'proposal.json').exists())
        self.assertEqual(len(json.loads(self.worker.status('list'))),3)

    def test_one(self):
        self.assertEqual(self.run_job('session')['stage'],'ZAKOŃCZONO')
        self.assertEqual(self.backup.call_count,2)

    def test_async(self):
        arrived=threading.Event()
        release=threading.Event()
        def copy(h):
            arrived.set()
            release.wait(3)
            return 'before'
        self.backup.side_effect=copy
        thread=threading.Thread(target=self.worker.handle,args=(self.submit('begin:abc'),))
        thread.start()
        try:
            self.assertTrue(arrived.wait(2))
            self.assertIn('KOPIA PRZED',core.execute('jobs','current',{}))
            self.assertIn('HA OK',core.execute('diagnostics','check',{}))
            self.assertFalse(core.ha.called)
        finally:
            release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())

    def test_failed_backup_cancels_queue(self):
        self.backup.side_effect=TimeoutError
        one,two=self.submit('session'),self.submit('session')
        with patch.object(admin,'perform') as action:
            self.worker.handle(one)
            self.worker.handle(two)
            action.assert_not_called()
        self.assertEqual(self.backup.call_count,1)
        self.assertIn('STOP KOPIA PRZED',self.worker.status(one[1]))

    def test_no_replay_after_failure(self):
        self.backup.side_effect=['before',TimeoutError(),'after']
        with patch.object(admin,'perform',return_value='OK') as action:
            result=self.run_job('session')
            self.assertIn('STOP KOPIA PO',result['stage'])
            self.assertTrue(jobs.Worker(core).work['interrupted'])
            self.run_job('resume_work:'+result['group'],'ok')
            self.run_job('end:'+result['group'],'ok')
            action.assert_called_once()

    def test_stop(self):
        (self.root/'STOP').touch()
        self.assertIn('STOP',self.run_job('session')['stage'])
        self.backup.assert_not_called()

    def test_conflict(self):
        self.run_job('begin:a')
        self.assertIn('STOP',self.run_job('apply:b')['stage'])
        self.assertEqual(self.worker.work['group'],'a')

    def test_update_timeout(self):
        entity='update.demo'
        core.snapshot.return_value={entity:dict(state='on',attributes=dict(latest_version='2',in_progress=False,supported_features=1))}
        core.ha.side_effect=[requests.ReadTimeout(),dict(state='off',attributes=dict(installed_version='2',in_progress=False))]
        self.assertIn('ZWERYFIKOWANO',admin.perform('update:'+entity,'2',core))
        self.assertEqual(core.ha.call_count,2)

    def test_incompatible(self):
        with patch.object(admin,'supervisor',return_value=dict(slug='demo',available=True,installed=False,arch=['arm'])) as api:
            with self.assertRaises(ValueError):
                admin.perform('app:demo','install',core)
            api.assert_called_once()

    def test_yaml_conflict(self):
        admin.write_file('abc.yaml','a: 1',core.ha,core.save)
        old=json.loads(admin.file_info('abc.yaml'))
        (admin.FILES/'abc.yaml').write_text('b: 2')
        with self.assertRaises(ValueError):
            admin.perform('patch_yaml:abc.yaml',json.dumps(dict(revision=old['revision'],content='a: 3')),core)
        self.assertEqual((admin.FILES/'abc.yaml').read_text(),'b: 2')

    def test_utc_once(self):
        row=[core.now(),'diagnostics','check']
        with patch.object(channel,'verify') as check:
            self.assertTrue(channel.claim(core,row,row[0]))
            self.assertFalse(channel.claim(core,row,row[0]))
            check.assert_called_once()

    def test_sender(self):
        permissions=[dict(type='user',role='owner',emailAddress='owner'),dict(type='user',role='writer',emailAddress='bridge')]
        meta=dict(version='1',mimeType='application/vnd.google-apps.spreadsheet',capabilities=dict(canShare=True),
                  lastModifyingUser=dict(emailAddress='owner'),permissions=permissions)
        self.assertEqual(channel.private(meta,'owner','bridge'),'1')
        for change in [dict(lastModifyingUser=dict(emailAddress='bridge')),dict(permissions=permissions+[dict(type='anyone')]),
                       dict(capabilities={}),dict(trashed=True)]:
            with self.assertRaises(ValueError):
                channel.private(dict(meta,**change),'owner','bridge')

    def test_literal_only(self):
        with patch.object(core,'g',create=True) as g, patch.object(core,'service','bridge',create=True),patch.object(core,'profile',{'sheet':'demo'}),patch.object(channel,'private',return_value='1'):
            g.get.return_value.status_code=200
            cell={'userEnteredValue':dict(formulaValue='=1')}
            g.get.return_value.json.return_value=dict(sheets=[dict(data=[dict(rowData=[dict(values=[cell])])])])
            with self.assertRaises(KeyError):
                channel.verify(core,['a','b','c'])

    def test_instructions(self):
        self.assertLess(len(chat_access.instructions('x'*100,True)),1500)

    def test_auto_loop(self):
        writes=[]
        def read_row():
            if not writes:
                return []
            if len(writes)==3:
                raise KeyboardInterrupt
            return [writes[0]['Sterowanie!A4:F10'][0][1],'session','[["reload","script"]]']
        audit=self.root/'audit'
        with patch.object(core,'read',side_effect=read_row),patch.object(core,'put',side_effect=writes.append),patch.object(channel,'verify') as check,patch.object(core,'Path',side_effect=lambda n:self.root/Path(n).name),patch.object(core.time,'sleep'):
            with self.assertRaises(KeyboardInterrupt):
                core.run()
        self.assertEqual(self.worker.queue.qsize(),1)
        check.assert_called_once()
        row=writes[1]['Sterowanie!A4:F10'][0]
        self.assertEqual(row[0],'AUTO')
        self.assertIn('W KOLEJCE',row[2])
        self.assertEqual(row[3],writes[0]['Sterowanie!A4:F10'][0][1])
        self.worker.handle(self.worker.queue.get_nowait())
        result=json.loads(self.worker.status(row[2].split()[-1]))
        self.assertEqual((result['backup'],result['after']),('first','last'))

    def test_restart_barrier(self):
        result=self.run_job('session','[["restart_core","confirm"]]')
        self.assertIn('RESTART',result['stage'])
        self.assertTrue(self.worker.work['interrupted'])
        self.backup.assert_called_once()
        self.run_job('resume_work:'+result['group'],'ok')
        self.assertEqual(self.run_job('end:'+result['group'],'ok')['after'],'last')

    def test_store_page(self):
        rows=[dict(slug='addon_%03d'%i,installed=False,secret='secret') for i in range(81)]
        with patch.object(admin,'supervisor',return_value={'addons':rows}):
            page=json.loads(admin.catalog(core.h,'1'))
        self.assertEqual(page['total'],81)
        self.assertEqual(len(page['items']),1)
        self.assertNotIn('secret',page['items'][0])

    def test_removal_verified(self):
        with patch.object(admin,'supervisor',side_effect=[{},dict(addons=[])]) as api:
            self.assertEqual(admin.perform('app:core_demo','uninstall',core),'ZWERYFIKOWANO')
        self.assertEqual(api.call_count,2)

    def test_update_wrong_version(self):
        entity='update.demo'
        core.snapshot.return_value={entity:dict(state='on',attributes=dict(latest_version='2',in_progress=False,supported_features=1))}
        core.ha.side_effect=[requests.ReadTimeout()]+[dict(state='on',attributes=dict(installed_version='1',in_progress=False))]*120
        with patch.object(admin.time,'sleep'):
            self.assertIn('NIEPOTWIERDZONE',admin.perform('update:'+entity,'2',core))
        self.assertEqual(sum(call.args[0]=='services/update/install' for call in core.ha.call_args_list),1)

    def test_automation_offset(self):
        p=dict(sun='sunset',offset=-15,mode='single',steps=[['wait',1]])
        doc=core.build('automation','fb_demo',p,{})
        self.assertEqual(doc['triggers'][0]['offset'],-900)
        self.assertEqual(doc['mode'],'single')
