import sys
from pathlib import Path
import tempfile
import io
import tarfile
import json
import hashlib
import unittest
from unittest.mock import patch, Mock
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / 'franek_bridge_release')]
import registry, emergency, admin, controls, test as core


class More(unittest.TestCase):
    def test_owner(self):
        with patch.object(registry, 'command', return_value=[dict(id='x',is_owner=True)]) as m:
            with self.assertRaises(ValueError):
                registry.change('users','{"id":"x","name":"y"}',root,Mock())
            self.assertEqual(m.call_count,1)

    def test_no_privilege(self):
        with self.assertRaises(ValueError):
            registry.change('users','{"id":"x","group_ids":["system-admin"]}',root,Mock())

    def test_area(self):
        with patch.object(registry, 'command', side_effect=[[dict(area_id='a', name='old')],None,[dict(area_id='a',name='new')]]) as m:
            registry.change('areas','{"area_id":"a","name":"new"}',root,Mock())
            self.assertEqual(m.call_args_list[1].args[0], 'config/area_registry/update')

    def test_no_url(self):
        with patch.object(core,'snapshot',return_value={}), self.assertRaises(ValueError):
            admin.perform('app:../supervisor','restart', core)

    def test_backup_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'backup.tar'
            with tarfile.open(file,'w') as archive:
                for name, value in [('backup.json', b'{"type":"full"}'), ('homeassistant.tar.gz', b'x')]:
                    entry = tarfile.TarInfo(name)
                    entry.size = len(value)
                    archive.addfile(entry,io.BytesIO(value))
            self.assertEqual(emergency.inspect(file)['sha256'], hashlib.sha256(file.read_bytes()).hexdigest())

if __name__ == '__main__':
    unittest.main()
