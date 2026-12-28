import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'franek_bridge_release'))
import admin, panel, test as core


class Approval(unittest.TestCase):
    def test_owner_only_once(self):
        with tempfile.TemporaryDirectory() as td, patch.object(admin,'CONFIG',Path(td)), patch.object(admin,'DATA',Path(td)):
            admin.propose([['file:demo.yaml','<script>']],core.save)
            self.assertNotIn('<script>',panel.page('owner'))
            sig = panel.token('owner',panel.current())
            self.assertFalse(panel.decide('other',sig,'approve',core.save))
            admin.propose([['backup','confirm']],core.save)
            self.assertFalse(panel.decide('owner',sig,'approve',core.save))
            sig = panel.token('owner',panel.current())
            self.assertTrue(panel.decide('owner',sig,'approve',core.save))
            self.assertFalse(panel.decide('owner',sig,'approve',core.save))
