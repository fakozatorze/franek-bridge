"""AUTO trusts the private file's writers. Drive metadata is not cell authorship."""
import retry_read
import json
from datetime import datetime, timezone
import requests
from vault import API, checked


class Denied(ValueError):
    """Only fixed messages and HTTP status codes may be shown to the operator."""


def check(ok, reason):
    if not ok:
        raise Denied(reason)


def fetch(core, url, params, step):
    try:
        response = retry_read.get(core.g, url, params=params, timeout=12, allow_redirects=False)
        if not 200 <= response.status_code < 300:
            raise Denied(f'{step}_HTTP_{response.status_code}')
        result = checked(response).json()
    except Denied:
        raise
    except requests.Timeout:
        raise Denied(step+'_TIMEOUT') from None
    except requests.RequestException:
        raise Denied(step+'_NETWORK') from None
    except ValueError:
        raise Denied(step+'_JSON') from None
    check(isinstance(result, dict), step+'_FORMAT')
    return result


def private(meta, owner, service):
    check(owner and service and owner != service, 'ACCOUNT_CONFIG')
    check(meta.get('trashed') is False, 'FILE_TRASHED_OR_UNKNOWN')
    check(meta.get('mimeType') == 'application/vnd.google-apps.spreadsheet', 'FILE_TYPE')
    check(not meta.get('driveId'), 'SHARED_DRIVE')
    permissions = meta.get('permissions')
    check(isinstance(permissions, list) and permissions, 'ACL_MISSING')
    owners, writers = [], []
    for p in permissions:
        check(isinstance(p, dict), 'ACL_FORMAT')
        check(p.get('type') == 'user', 'ACL_PUBLIC_GROUP_OR_DOMAIN')
        check(not p.get('deleted') and not p.get('pendingOwner'), 'ACL_INACTIVE_OR_TRANSFER')
        role = p.get('role')
        email = p.get('emailAddress')
        check(isinstance(email,str) and email.strip(), 'ACL_EMAIL_MISSING')
        if role == 'owner':
            owners.append(email.lower())
        elif role == 'writer':
            writers.append(email.lower())
        else:
            check(role in ('reader','commenter'), 'ACL_UNKNOWN_ROLE')
    check(owners == [owner], 'OWNER_MISMATCH')
    check(service in writers, 'SERVICE_NOT_EDITOR')
    check(set(writers) == {service}, 'UNTRUSTED_EDITOR')


def access(core):
    url = API+'/'+core.profile['sheet']
    meta = fetch(core,url,{'fields':'trashed,mimeType,driveId'},'FILE')
    params = {'fields':'nextPageToken,permissions(type,emailAddress,role,deleted,pendingOwner)',
              'pageSize':100, 'includePermissionsForView':'published'}
    entries = []
    seen = set()
    while True:
        page = fetch(core,url+'/permissions',params.copy(),'ACL')
        check(isinstance(page.get('permissions'),list), 'ACL_MISSING')
        entries.extend(page['permissions'])
        token = page.get('nextPageToken')
        if token is None:
            break
        check(isinstance(token,str) and token and token not in seen and len(seen)<20, 'ACL_INCOMPLETE')
        seen.add(token)
        params['pageToken'] = token
    private(dict(meta,permissions=entries),core.owner,core.service)


def verify(core,row):
    access(core)
    data = fetch(core,core.G.removesuffix('/values'),{
        'ranges':'Sterowanie!A2:C2',
        'fields':'sheets(data(rowData(values(userEnteredValue))))'},'CELLS')
    try:
        cells = data['sheets'][0]['data'][0]['rowData'][0]['values']
        literal = [c['userEnteredValue']['stringValue'] for c in cells]
    except (KeyError,IndexError,TypeError):
        raise Denied('CELLS_LITERAL_TEXT_REQUIRED') from None
    check(literal == row, 'COMMAND_CHANGED')


def timestamp(value):
    try:
        stamp = datetime.fromisoformat(value)
    except (ValueError,TypeError):
        raise Denied('UTC_FORMAT') from None
    check(stamp.tzinfo == timezone.utc and stamp.isoformat(timespec='seconds') == value,'UTC_FORMAT')
    return stamp


def fresh(stamp):
    age = (datetime.now(timezone.utc)-stamp).total_seconds()
    check(age >= 0,'UTC_FUTURE')
    check(age < 90,'UTC_EXPIRED')


def claim(core,row,started):
    check(len(row)==3 and all(isinstance(z,str) and z for z in row),'COMMAND_FORMAT')
    check(len(row[1])<=160 and len(row[2])<=40000,'COMMAND_SIZE')
    stamp = timestamp(row[0])
    check(row[0]>=started,'UTC_BEFORE_START')
    file = core.admin.DATA/'received.json'
    try:
        if file.exists():
            previous = timestamp(json.loads(file.read_text())['stamp'])
            if previous >= stamp:
                return False
    except (OSError,ValueError,KeyError,TypeError):
        raise Denied('REPLAY_STATE_READ') from None
    fresh(stamp)
    verify(core,row)
    fresh(stamp)
    try:
        core.save(file,dict(stamp=row[0]))
    except OSError:
        raise Denied('REPLAY_STATE_WRITE') from None
    return True
