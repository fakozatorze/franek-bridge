"""Exercise the actual Python entrypoint. No live HA or Google traffic."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
APP = Path(__file__).resolve().parents[1] / 'franek_bridge_release'
sys.path.insert(0,str(APP))
import admin, controls, panel, chat_access, vault, registry


class Boot(unittest.TestCase):
    def test_chat_settings(self):
        sheet = 'x' * 40
        text = chat_access.instructions(sheet)
        self.assertIn(sheet,text)
        self.assertIn('A2:C2',text)
        self.assertLess(len(text),1500)
        self.assertNotIn('private_key',text)
        with self.assertRaises(ValueError):
            chat_access.instructions('<script>')

    def test_real_entrypoint(self):
        from google.oauth2.service_account import Credentials
        from google.auth.transport.requests import AuthorizedSession
        import requests
        import os
        import time
        import threading
        import socket
        import urllib.request
        import urllib.error
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            config=root/'config'
            data=root/'data'
            config.mkdir()
            data.mkdir()
            profile=dict(lights=['light.a'],climate=['climate.a'],automation=['automation.a'],
                         sheet='x'*40,owner_id='test-owner')
            (config/'profile.json').write_text(json.dumps(profile))
            (config/'approved.json').write_text('{}')
            (data/'proposal.json').write_text('{}')
            (data/'progress.json').write_text(json.dumps(dict(stage='KOPIA',ticket='stale',done=0)))
            writes=[]
            def virtual_path(obj,*args,**kwargs):
                name=str(obj)
                if name.startswith(('/data/', '/config/')):
                    name=str(root/name[1:])
                return Path(name,*args,**kwargs)
            class Done(BaseException):
                pass
            def pause(n):
                raise Done(n)
            def capture(url,json,**kw):
                writes.append({x['range']: x['values'] for x in json['data']})
                return Mock()
            sheet=Mock()
            sheet.post.side_effect=capture
            sheet.get.return_value.json.return_value={}
            r=requests.Response()
            r.status_code=200
            r._content=json.dumps([dict(entity_id='light.a',state='on',attributes={})]).encode()
            original=panel.ThreadingHTTPServer
            servers=[]
            def local(addr,handler):
                srv=original(('127.0.0.1',0),handler)
                servers.append(srv)
                self.addCleanup(srv.server_close)
                self.addCleanup(srv.shutdown)
                return srv
            with patch.dict(os.environ,{'SUPERVISOR_TOKEN':'fixture'}), patch.object(admin,'CONFIG',config), patch.object(admin,'DATA',data), patch.object(controls,'SERVICE',data/'service.json'), patch.object(panel,'ThreadingHTTPServer',local), patch.object(Credentials,'from_service_account_file'), patch('google.auth.transport.requests.AuthorizedSession',return_value=sheet), patch.object(requests.Session,'request',return_value=r), patch.object(time,'sleep',side_effect=pause), patch('pathlib.Path',side_effect=virtual_path):
                with self.assertRaises(Done) as caught:
                    runpy.run_path(str(APP/'test.py'),run_name='__main__')
            self.assertEqual(caught.exception.args[0],10)
            self.assertFalse((config/'approved.json').exists())
            self.assertFalse((data/'proposal.json').exists())
            self.assertTrue((config/'czaty.txt').exists())
            self.assertEqual(writes[0]['Raport!A198:B202'][0][1],'2.0.2')
            self.assertIn('PRZERWANO',writes[0]['Raport!A203:D203'][0][1])
            self.assertEqual(writes[0]['Sterowanie!D5:F10'][0][1],'2.0.2')
            # A direct client cannot become the Ingress proxy by setting headers.
            url='http://127.0.0.1:'+str(servers[0].server_port)+'/'
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with self.assertRaises(urllib.error.HTTPError) as caught:
                opener.open(urllib.request.Request(url,headers={'X-Remote-User-Id':'test-owner'}),timeout=3)
            self.assertEqual(caught.exception.code,403)
            caught.exception.close()

    def test_no_drive_no_edit(self):
        import google.oauth2.credentials
        with tempfile.TemporaryDirectory() as td, patch.object(vault,'Path',return_value=Path(td)/'missing'):
            h=Mock()
            with self.assertRaises(FileNotFoundError):
                vault.backup(h)
            h.request.assert_not_called()

    def test_batch_checks_feedback(self):
        s={'light.a':{'state':'off','attributes':{}}}
        profile={'lights':['light.a']}
        api=Mock(side_effect=[[],[dict(entity_id='light.a',state='on',attributes={'brightness':128})]])
        self.assertIn('OK',controls.batch('[["light.a",{"brightness_pct":50}]]',s,profile,api))
        self.assertFalse(controls.matches('cover/stop_cover',{},dict(state='open')))
        self.assertFalse(controls.matches('light/turn_on',{'brightness_pct':70},dict(state='on')))
