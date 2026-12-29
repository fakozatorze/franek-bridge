"""Private spreadsheet transport. Trust the Google account, not text in a cell."""
import json
from datetime import datetime, timezone
from vault import API, checked, require


def private(meta, owner, service):
    require(owner and service and owner != service and not meta.get('trashed'))
    require(meta.get('mimeType') == 'application/vnd.google-apps.spreadsheet')
    require(meta.get('capabilities', {}).get('canShare') is True)
    permissions = meta['permissions']
    require(len(permissions) == 2 and all(p['type']=='user' and not p.get('deleted') for p in permissions))
    require({(p['emailAddress'].lower(),p['role']) for p in permissions}
            == {(owner,'owner'),(service,'writer')})
    require(meta['lastModifyingUser']['emailAddress'].lower() == owner)
    return meta['version']


def verify(core, row):
    def version():
        fields = ('version,trashed,mimeType,capabilities(canShare),lastModifyingUser(emailAddress),'
                  'permissions(type,emailAddress,role,deleted)')
        r = core.g.get(API+'/'+core.profile['sheet'],params={'fields':fields},timeout=12)
        return private(checked(r).json(),core.owner,core.service)
    old = version()
    r = core.g.get(core.G.removesuffix('/values'),params={
        'ranges':'Sterowanie!A2:C2',
        'fields':'sheets(data(rowData(values(userEnteredValue))))'},timeout=12)
    cells = checked(r).json()['sheets'][0]['data'][0]['rowData'][0]['values']
    require([c['userEnteredValue']['stringValue'] for c in cells] == row and version()==old)


def claim(core, row, started):
    """UTC heartbeat identifies a write. Consume before execution, even on failure."""
    file = core.admin.DATA/'received.json'
    if file.exists() and json.loads(file.read_text())['stamp'] >= row[0]:
        return False
    stamp = datetime.fromisoformat(row[0])
    require(stamp.tzinfo == timezone.utc and stamp.isoformat(timespec='seconds') == row[0])
    require(started <= row[0] and 0 <= (datetime.now(timezone.utc)-stamp).total_seconds() < 90)
    verify(core,row)
    require((datetime.now(timezone.utc)-stamp).total_seconds() < 90)
    core.save(file,dict(stamp=row[0]))
    return True
