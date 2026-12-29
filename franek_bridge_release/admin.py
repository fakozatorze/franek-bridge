"""One reviewed local approval per exact change set. Never evaluate shell commands."""
import json
import re
import secrets
import time
from pathlib import Path
import yaml
import requests
import threading
lock = threading.RLock()
import registry
import management
import verify
import main_yaml
from vault import backup, supervisor, require

CONFIG = Path('/config')
DATA = Path('/data')
FILES = Path('/homeassistant/franek')
MUTATIONS = {'create', 'edit', 'undo', 'delete', 'enable', 'disable', 'run', 'stop', 'trigger'}


def propose(ops, save):
    with lock:
        return _propose(ops, save)

def _propose(ops, save):
    require(not (CONFIG / 'approved.json').exists())
    validate(ops)
    ticket = secrets.token_hex(8)
    req = dict(ticket=ticket, expires=int(time.time()) + 900, ops=ops)
    save(DATA / 'proposal.json', req)
    save(CONFIG / ('review_' + ticket + '.json'), req)
    for old in CONFIG.glob('review_*.json'):
        if re.fullmatch('review_[0-9a-f]{16}[.]json', old.name) and old.stat().st_mtime < time.time() - 900:
            old.unlink(missing_ok=True)
    return 'DO AKCEPTACJI ' + ticket


def write_file(name, content, ha, save, revision=None):
    require(re.fullmatch('[a-z][a-z0-9_]{0,40}[.]yaml', name))
    require(not FILES.is_symlink())
    FILES.mkdir(exist_ok=True)
    file = FILES / name
    require(not file.is_symlink())
    old = file.read_text() if file.exists() else None
    if revision is not None:
        require(management.digest(old)==revision)
    history = DATA / ('revision_' + name + '.json')
    if content is None:
        rev = json.loads(history.read_text())
        require(rev['after'] == old)
        content = rev['before']
    if content is not None:
        require(len(content) <= 65536 and isinstance(yaml.safe_load(content), (dict, list)))
    save(history, dict(before=old, after=content))

    def apply(value):
        if value is None:
            file.unlink(missing_ok=True)
        else:
            tmp = FILES / secrets.token_hex(16)
            with tmp.open('x') as out:
                out.write(value)
            tmp.replace(file)
    require((file.read_text() if file.exists() else None)==old)
    apply(content)
    try:
        require((file.read_text() if file.exists() else None)==content)
        require(ha('config/core/check_config', {})['result'] == 'valid')
    except Exception:
        if (file.read_text() if file.exists() else None)==content:
            apply(old)
        raise
    return 'PLIK OK'


def perform(e, v, core):
    s = core.snapshot() if e.split(':')[0] in MUTATIONS | {'update','bridge_update','maintenance','test'} else {}
    if e.split(":")[0] in management.OPS:
        return management.perform(e,v,core,DATA)
    if e=='registry:integration_reload':
        payload = json.loads(v)
        require(set(payload)=={'entry_id'})
        return management.perform('entry:'+payload['entry_id'],'reload',core,DATA)
    if e.startswith('registry:'):
        return registry.change(e[9:], v, DATA, core.save)
    if e == 'backup':
        return 'KOPIA OK'
    if e == 'bridge_update':
        return core.upgrade(v, s)
    if e == 'maintenance':
        return core.controls.pause(v, core.A, s, core.ha, core.save)
    if e == 'test':
        return core.controls.batch(v, s, core.profile, core.ha)
    if e.startswith('patch_yaml:'):
        name=e[11:]
        payload=json.loads(v)
        require(set(payload)=={'revision','content'} and isinstance(payload['content'],str))
        require(json.loads(file_info(name))['revision']==payload['revision'])
        return write_file(name,payload['content'],core.ha,core.save,payload['revision'])
    if e.startswith('file:'):
        return write_file(e[5:], v, core.ha, core.save)
    if e.startswith('restore_file:'):
        return write_file(e[13:], None, core.ha, core.save)
    if e == 'reload':
        require(v in ('automation', 'script', 'scene', 'template', 'input_boolean', 'input_number'))
        core.ha('services/' + v + '/reload', {})
        return 'WYKONANO RELOAD'
    elif e == 'restart_core':
        require(v == 'confirm' and core.ha('config/core/check_config', {})['result'] == 'valid')
        core.ha('services/homeassistant/restart', {})
    elif e.startswith('update:'):
        entity = e[7:]
        require(entity in s and entity.startswith('update.') and s[entity]['state'] == 'on'
                and not core.bridge(entity))
        a = s[entity]['attributes']
        require(a.get('in_progress') is False and a['latest_version'] == v and a['supported_features'] & 1)
        try:
            core.ha('services/update/install', dict(entity_id=entity, **({'version': v} if a['supported_features'] & 2 else {})))
        except requests.Timeout:
            pass  # The server may still be installing. Never resubmit.
        def completed():
            current = core.ha('states/'+entity)
            data = current['attributes']
            return (current['state'] in ('on','off') and data.get('installed_version')==v
                    and data.get('in_progress') is False)
        return observe(completed,120)+' '+entity+' '+v[:60]
    elif e.startswith('app:'):
        slug = e[4:]
        require(re.fullmatch('[a-z0-9_]+', slug) and not slug.endswith('franek_bridge_release')
                and slug != 'self')
        if v == 'install':
            item = supervisor(core.h,'store/addons/'+slug)
            require(item['slug']==slug and item['available'] is True and not item['installed']
                    and 'amd64' in item['arch'])
            try:
                supervisor(core.h, 'store/addons/' + slug + '/install', {})
            except requests.Timeout:
                pass
            return observe(lambda:installed(core.h,slug,v),120)
        elif v.startswith('{'):
            p = json.loads(v)
            require(p and set(p) <= {'boot', 'watchdog', 'auto_update'})
            for k, x in p.items():
                require(x in ('auto', 'manual') if k == 'boot' else type(x) is bool)
            supervisor(core.h, 'addons/' + slug + '/options', p)
            actual = supervisor(core.h,'addons/'+slug+'/info')
            require(all(actual.get(k)==x for k,x in p.items()))
            return 'ZWERYFIKOWANO'
        else:
            require(v in ('start', 'stop', 'restart', 'uninstall'))
            if v!='uninstall':
                return verify.app(lambda *args: supervisor(core.h,*args),slug,v,CONFIG/'STOP')
            try:
                supervisor(core.h, 'addons/' + slug + '/' + v, {})
            except requests.Timeout:
                pass
            return observe(lambda:installed(core.h,slug,v))
    else:
        require(e.split(':')[0] in MUTATIONS)
        return core.config(e, v, s)
    return 'ZLECONO'


def process(core):
    with lock:
        approve = CONFIG / 'approved.json'
        if not approve.exists():
            return
        proposal = DATA / 'proposal.json'
        claimed = CONFIG / 'processing.json'
        approve.replace(claimed)
        req = json.loads(claimed.read_text())
        claimed.unlink()
        require(req == json.loads(proposal.read_text()) and time.time() <= req['expires'])
        proposal.unlink()
    status = DATA / 'progress.json'
    state = dict(ticket=req['ticket'], stage='KOPIA', done=0)
    core.save(status, state)
    try:
        require(not core.controls.SERVICE.exists())
        state['backup'] = backup(core.h)
        state['outcomes'] = []
        for e, v in req['ops']:
            state['stage'] = 'REALIZACJA'
            core.save(status, state)
            result = perform(e, v, core)
            require('NIEPOTWIERDZONE' not in result.upper())
            state['outcomes'].append(result[:200])
            state['done'] += 1
        state['stage'] = 'OBSŁUŻONO'
    except Exception as exc:
        if isinstance(exc, FileNotFoundError) and state['stage'] == 'KOPIA':
            state['stage'] = 'STOP KOPIA - sprawdź vault.json'
        else:
            state['stage'] = 'STOP ' + state['stage'] + ' ' + core.err(exc)
    core.save(status, state)


def validate(ops):
    require(type(ops) is list and 1 <= len(ops) <= 20)
    for index, op in enumerate(ops):
        require(type(op) is list and len(op) == 2 and all(type(x) is str for x in op))
        require(op[0].split(':')[0] in MUTATIONS | management.OPS | {'backup', 'bridge_update', 'app', 'file',
                'patch_yaml', 'restore_file', 'update', 'reload', 'restart_core', 'registry', 'maintenance', 'test'})
        if op[0].split(':')[0] in ('update','bridge_update','restart_core','host_reboot','maintenance'):
            require(index == len(ops)-1)


def catalog(client, query):
    rows = supervisor(client,'store/addons')['addons']
    rows = sorted(rows,key=lambda a:a['slug'])
    if query=='list' or query.isdecimal():
        page = 0 if query=='list' else int(query)
        require(0<=page<=len(rows)//80)
        selected = rows[page*80:(page+1)*80]
    else:
        selected = [a for a in rows if a['slug']==query]
        require(len(selected)==1)
    return json.dumps(dict(total=len(rows),items=[
        {k:a.get(k) for k in ('slug','name','version','version_latest','arch','available','installed')}
        for a in selected]),ensure_ascii=False)


def file_info(name):
    require(not FILES.is_symlink())
    if name=='list':
        return json.dumps(sorted(f.name for f in FILES.glob('*.yaml') if not f.is_symlink()))
    require(re.fullmatch('[a-z][a-z0-9_]{0,40}[.]yaml',name))
    path = FILES/name
    require(not path.is_symlink() and path.stat().st_size<=65536)
    value = path.read_text()
    return json.dumps(dict(revision=management.digest(value),lines=len(value.splitlines()),
                           kind=type(yaml.safe_load(value)).__name__))


def observe(check, attempts=60):
    import requests
    for attempt in range(attempts):
        if (CONFIG/'STOP').exists():
            break
        try:
            if check():
                return 'ZWERYFIKOWANO'
        except (requests.RequestException,KeyError,ValueError):
            pass
        if attempt+1<attempts:
            time.sleep(5)
    return 'NIEPOTWIERDZONE'


def installed(client,slug,action):
    rows = supervisor(client,'addons')['addons']
    matches = [a for a in rows if a['slug']==slug]
    if action=='uninstall':
        return not matches
    if len(matches)!=1:
        return False
    if action=='install':
        return bool(matches[0].get('version'))
    return matches[0].get('state')==('stopped' if action=='stop' else 'started')
