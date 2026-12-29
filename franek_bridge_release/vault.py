"""Private, local backup gate. No sheet data enters the Drive request."""
import retry_read
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = 'http://supervisor/'
API = 'https://www.googleapis.com/drive/v3/files'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'
SCOPE = 'https://www.googleapis.com/auth/drive.file'
FIELDS = 'id,parents,trashed,size,sha256Checksum,appProperties,createdTime,mimeType'


def require(ok):
    if not ok:
        raise ValueError('verification failed')


def checked(r):
    r.raise_for_status()
    require(200 <= r.status_code < 300)
    return r


def supervisor(client, path, body=None, method=None):
    timeout = 3600
    if re.fullmatch('addons/[a-z0-9_]+/(start|stop|restart|info)',path):
        timeout = 15 if path.endswith('/info') else 90
    r = checked(client.request(method or ('GET' if body is None else 'POST'),
                               ROOT + path, json=body, timeout=(10, timeout),
                               allow_redirects=False))
    result = r.json()
    require(result['result'] == 'ok')
    return result.get('data') or {}


def valid(f, folder, marker):
    p = f.get('appProperties', {})
    return (f.get('trashed') is False and f.get('parents') == [folder]
            and p.get('bridge') == marker and p.get('verified') == 'yes'
            and f.get('mimeType') == 'application/x-tar'
            and re.fullmatch('[a-f0-9]{64}', p.get('digest', ''))
            and f.get('sha256Checksum') == p['digest']
            and re.fullmatch('[a-zA-Z0-9_-]+', f['id']))


def rotate(drive, folder, marker, latest):
    params = dict(q=f"'{folder}' in parents and trashed=false",
                  fields=f'files({FIELDS}),nextPageToken,incompleteSearch', pageSize=100)
    items = {}
    while True:
        page = checked(retry_read.get(drive, API, params=params, timeout=30)).json()
        require(not page.get('incompleteSearch'))
        for f in page['files']:
            if valid(f, folder, marker):
                items[f['id']] = f
        if not page.get('nextPageToken'):
            break
        params['pageToken'] = page['nextPageToken']
    order = sorted(items, key=lambda i: items[i]['createdTime'], reverse=True)
    require(latest in order[:3])
    for i in order[3:]:
        url = API + '/' + i
        current = checked(retry_read.get(drive, url, params={'fields': FIELDS}, timeout=30))
        require(current.json() == items[i])
        checked(drive.delete(url, timeout=30, allow_redirects=False))


def transfer(drive, src, size, name, folder, marker):
    meta = dict(name=name, parents=[folder], appProperties={'bridge': marker},
                mimeType='application/x-tar')
    r = checked(drive.post(UPLOAD, params={'uploadType': 'resumable'},
                           headers={'X-Upload-Content-Length': str(size)},
                           json=meta, timeout=30, allow_redirects=False))
    url = r.headers['Location']
    require(urlsplit(url).scheme == 'https' and urlsplit(url).netloc == 'www.googleapis.com')
    sha = hashlib.sha256()
    pos = 0
    while pos < size:
        chunk = src.read(min(size - pos, 8 * 1024**2))
        require(chunk and pos + len(chunk) <= size)
        sha.update(chunk)
        end = pos + len(chunk)
        r = drive.put(url, data=chunk, timeout=150, allow_redirects=False,
                      headers={'Content-Range': f'bytes {pos}-{end-1}/{size}',
                               'Content-Type': 'application/x-tar'})
        if end < size:
            require(r.status_code == 308 and r.headers['Range'] == f'bytes=0-{end-1}')
        pos = end
    require(size > 0 and not src.read(1))
    i = checked(r).json()['id']
    require(re.fullmatch('[a-zA-Z0-9_-]+', i))
    url = API + '/' + i
    f = checked(retry_read.get(drive, url, params={'fields': FIELDS}, timeout=30)).json()
    require(f['sha256Checksum'] == sha.hexdigest() and int(f['size']) == size
            and f['parents'] == [folder] and f['appProperties']['bridge'] == marker)
    props = dict(bridge=marker, verified='yes', digest=sha.hexdigest())
    checked(drive.patch(url, json={'appProperties': props}, timeout=30))
    rotate(drive, folder, marker, i)
    return i


def backup(client):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import AuthorizedSession
    cfg = json.loads(Path('/config/vault.json').read_text(encoding='utf-8-sig'))
    folder, marker, password = (cfg[k] for k in ('folder', 'marker', 'password'))
    require(re.fullmatch('[A-Za-z0-9_-]{10,150}', folder)
            and re.fullmatch('[a-f0-9]{32}', marker) and len(password) >= 24)
    creds = Credentials.from_authorized_user_info(cfg['oauth'], scopes=[SCOPE])
    with AuthorizedSession(creds) as drive:
        f = checked(retry_read.get(drive, API + '/' + folder, params={'fields': FIELDS}, timeout=30)).json()
        require(f['mimeType'] == 'application/vnd.google-apps.folder'
                and not f['trashed'] and f['appProperties']['bridge'] == marker)
        slug = supervisor(client, 'backups/new/full',
                          dict(name='Franek Bridge', password=password))['slug']
        require(re.fullmatch('[a-z0-9_-]+', slug))
        base = 'backups/' + slug
        info = supervisor(client, base + '/info')
        local = info.get('location_attributes', {}).get('.local', {})
        require(info['type'] == 'full' and local.get('protected', info.get('protected')) is True)
        with checked(client.get(ROOT + base + '/download', stream=True,
                                timeout=180, allow_redirects=False)) as r:
            size = int(r.headers.get('Content-Length') or local['size_bytes'])
            require(size > 0 and size == local.get('size_bytes', size))
            file_id = transfer(drive, r.raw, size, 'Franek-' + slug + '.tar', folder, marker)
        meta = checked(retry_read.get(drive, API + '/' + file_id, params={'fields': FIELDS}, timeout=30)).json()
        require(valid(meta, folder, marker))
        with Path('/config/checksums.txt').open('a') as log:
            log.write(meta['sha256Checksum'] + '  Franek-' + slug + '.tar' + chr(10))
        return slug
