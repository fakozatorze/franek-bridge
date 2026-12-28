import io
import hashlib
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'franek_bridge_release'))
import vault


def response(payload,status=200,**headers):
    r=Mock(status_code=status,headers=headers)
    r.json.return_value=payload
    return r


class Drive(unittest.TestCase):
    def test_four_uploads(self):
        # Exercise the multi-part path including the Drive 308 acknowledgement.
        store={}
        drive=Mock()
        folder='folder'
        marker='owner'
        def get(url,**kw):
            if url==vault.API:
                return response({'files':list(store.values())})
            return response(store[url.split('/')[-1]])
        def patch_meta(url,json,**kw):
            store[url.split('/')[-1]].update(json)
            return response({})
        def delete(url,**kw):
            del store[url.split('/')[-1]]
            return response({},204)
        drive.get.side_effect=get
        drive.patch.side_effect=patch_meta
        drive.delete.side_effect=delete
        drive.post.return_value=response({},Location=vault.UPLOAD)
        for i in range(4):
            body=b'x'*(8*1024**2)+bytes([i])
            name=str(i)
            store[name]=dict(id=name,parents=[folder],appProperties=dict(bridge=marker),
                createdTime=name,trashed=False,mimeType='application/x-tar',
                size=str(len(body)),sha256Checksum=hashlib.sha256(body).hexdigest())
            drive.put.side_effect=[response({},308,Range='bytes=0-8388607'),response(dict(id=name))]
            vault.transfer(drive,io.BytesIO(body),len(body),name,folder,marker)
        self.assertEqual(list(store),['1','2','3'])
        self.assertEqual(drive.delete.call_count,1)

    def test_failed_chunk(self):
        drive=Mock()
        drive.post.return_value=response({},Location=vault.UPLOAD)
        drive.put.return_value=response({},308,Range='bytes=0-1')
        body=b'x'*(8*1024**2+1)
        with self.assertRaises(ValueError):
            vault.transfer(drive,io.BytesIO(body),len(body),'x','folder','owner')
        drive.delete.assert_not_called()
        drive.patch.assert_not_called()
