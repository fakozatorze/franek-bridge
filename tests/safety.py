import io
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'franek_bridge_release'))
import admin, controls, vault, test as core


def response(payload, status=200):
    obj = Mock(status_code=status)
    obj.json.return_value = payload
    return obj


class Guards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for mod, k, v in [(admin, 'CONFIG', self.root), (admin, 'DATA', self.root),
                          (admin, 'FILES', self.root / 'files'), (controls, 'SERVICE', self.root / 'pause')]:
            ctx = patch.object(mod, k, v)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.profile = dict(lights=['light.a'], automation=['automation.a'], climate=['climate.a'], sheet='x'*24)
        core.setup(self.profile)
        self.s = {'light.a': dict(state='off', attributes={})}

    def propose(self):
        core.execute('session', json.dumps([['backup', 'confirm'], ['app:core_demo', 'restart']]), self.s)
        next(self.root.glob('review_*.json')).rename(self.root / 'approved.json')

    def test_backup_failure(self):
        self.propose()
        with patch.object(admin, 'backup', side_effect=ValueError), patch.object(admin, 'perform') as run, patch.object(core, 'h', create=True):
            admin.process(core)
            run.assert_not_called()
            self.assertIn('STOP KOPIA', (self.root / 'progress.json').read_text())

    def test_once_per_session(self):
        self.propose()
        with patch.object(admin, 'backup', return_value='abc') as backup, patch.object(admin, 'perform', return_value='ok') as run, patch.object(core, 'h', create=True):
            admin.process(core)
            admin.process(core)
            backup.assert_called_once()
            self.assertEqual(run.call_count, 2)

    def test_reject_modified(self):
        self.propose()
        f = self.root / 'approved.json'
        f.write_text(f.read_text().replace('restart', 'uninstall'))
        with self.assertRaises(ValueError):
            admin.process(core)

    def test_expired(self):
        self.propose()
        with patch.object(admin.time, 'time', return_value=1e12), self.assertRaises(ValueError):
            admin.process(core)

    def test_ordinary(self):
        with patch.object(core, 'ha', return_value={'state': 'on'}), patch.object(admin, 'backup') as backup:
            self.assertEqual(core.execute('light.a', 'on', self.s), 'OK')
            backup.assert_not_called()

    def test_simulation(self):
        with patch.object(core, 'ha') as ha:
            core.execute('simulate', '[["light.a",{"brightness_pct":45}]]', self.s)
            for x in ['[["light.a","on"],["light.a","off"]]', '[["light.a","on"],["switch.x","off"]]',
                      '[["light.a",{"rgb_color":[1,2,300]}]]']:
                with self.assertRaises(ValueError):
                    core.execute('batch', x, self.s)
            ha.assert_not_called()

    def test_config_approval(self):
        with patch.object(core, 'ha') as ha:
            for cmd in ['bridge_update','create:script:fb_x','delete:scene:fb_x','trigger:automation:fb_x']:
                self.assertIn('AKCEPTACJI', core.execute(cmd, 'confirm', self.s))
            ha.assert_not_called()

    def test_service(self):
        a,b = 'automation.a','automation.b'
        ha = Mock(return_value=dict(state='on'))
        controls.pause(json.dumps(dict(ids=[a,b],minutes=1)),[a,b],{a:dict(state='on'),b:dict(state='off')},ha,core.save)
        self.assertEqual(ha.call_args.args[1]['entity_id'], [a])
        self.assertEqual(controls.resume(ha), 'BEZ ZMIAN')
        self.assertEqual(controls.resume(ha, True), 'WZNOWIONO')

    def test_files(self):
        ha = Mock(return_value=dict(result='valid'))
        for name in ['../secrets.yaml','test.yml','a/b.yaml']:
            with self.assertRaises(ValueError):
                admin.write_file(name, '{}', ha, core.save)
        admin.write_file('a.yaml', 'a: 1', ha, core.save)
        ha.return_value = dict(result='invalid')
        with self.assertRaises(ValueError):
            admin.write_file('a.yaml', 'a: 2', ha, core.save)
        self.assertEqual((admin.FILES / 'a.yaml').read_text(), 'a: 1')

    def test_monitor(self):
        m, ha = controls.Monitor(), Mock()
        with patch.object(controls.time, 'monotonic', side_effect=[0,180,181,190]):
            for s in [{},{},{},self.s]:
                m.tick(s, dict(watch=['light.a']), ha)
        self.assertEqual(ha.call_count, 2)


class Rotation(unittest.TestCase):
    def setUp(self):
        self.drive = Mock()
        self.files = [dict(id=str(n), parents=['folder'], trashed=False, createdTime=str(n),
                           appProperties=dict(bridge='m',verified='yes',digest='a'*64),
                           sha256Checksum='a'*64, mimeType='application/x-tar') for n in range(5)]
        self.files[0]['appProperties']['bridge'] = 'foreign'
        self.drive.get.side_effect = [response(dict(files=self.files)),response(self.files[1])]
        self.drive.delete.return_value = response({},204)

    def test_rotate(self):
        vault.rotate(self.drive,'folder','m','4')
        self.drive.delete.assert_called_once_with(vault.API + '/1', timeout=30, allow_redirects=False)

    def test_no_latest(self):
        with self.assertRaises(ValueError):
            vault.rotate(self.drive,'folder','m','missing')
        self.drive.delete.assert_not_called()

    def test_failed_transfer(self):
        d = self.drive
        d.post.return_value = response({})
        d.post.return_value.headers = {'Location':vault.UPLOAD}
        d.put.return_value = response(dict(id='xyz'))
        d.get.side_effect = [response(dict(sha256Checksum='bad'))]
        with self.assertRaises(ValueError):
            vault.transfer(d,io.BytesIO(b'abc'),3,'name','folder','m')
        d.delete.assert_not_called()
        d.patch.assert_not_called()

    def test_upload(self):
        d = self.drive
        d.post.return_value = response({})
        d.post.return_value.headers = {'Location':vault.UPLOAD}
        d.put.return_value = response(dict(id='xyz'))
        d.patch.return_value = response({})
        digest = hashlib.sha256(b'abc').hexdigest()
        f = dict(self.files[-1],id='xyz',size=3,sha256Checksum=digest)
        f['appProperties']['digest'] = digest
        d.get.side_effect = [response(f),response(dict(files=[f]))]
        self.assertEqual(vault.transfer(d,io.BytesIO(b'abc'),3,'name','folder','m'),'xyz')

if __name__ == '__main__':
    unittest.main()
