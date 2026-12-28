"""One reviewed local approval per exact change set. Never evaluate shell commands."""
import json
import re
import secrets
import time
from pathlib import Path
import yaml
import threading
lock = threading.RLock()
import registry
import management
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
    require(type(ops) is list and 1 <= len(ops) <= 20)
    for index, op in enumerate(ops):
        require(type(op) is list and len(op) == 2 and all(type(x) is str for x in op))
        require(op[0].split(':')[0] in MUTATIONS | management.OPS | {'backup', 'bridge_update', 'app', 'file',
                'restore_file', 'update', 'reload', 'restart_core', 'registry', 'maintenance', 'test'})
        if op[0].split(':')[0] in ('update','bridge_update','restart_core','host_reboot','maintenance'):
            require(index == len(ops)-1)
    ticket = secrets.token_hex(8)
    req = dict(ticket=ticket, expires=int(time.time()) + 900, ops=ops)
    save(DATA / 'proposal.json', req)
    save(CONFIG / ('review_' + ticket + '.json'), req)
    for old in CONFIG.glob('review_*.json'):
        if re.fullmatch('review_[0-9a-f]{16}[.]json', old.name) and old.stat().st_mtime < time.time() - 900:
            old.unlink(missing_ok=True)
    return 'DO AKCEPTACJI ' + ticket


def write_file(name, content, ha, save):
    require(re.fullmatch('[a-z][a-z0-9_]{0,40}[.]yaml', name))
    require(not FILES.is_symlink())
    FILES.mkdir(exist_ok=True)
    file = FILES / name
    require(not file.is_symlink())
    old = file.read_text() if file.exists() else None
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
    apply(content)
    try:
        require(ha('config/core/check_config', {})['result'] == 'valid')
    except Exception:
        apply(old)
        raise
    return 'PLIK OK'


def perform(e, v, core):
    s = core.snapshot()
    if e.split(":")[0] in management.OPS:
        return management.perform(e,v,core,DATA)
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
    if e.startswith('file:'):
        return write_file(e[5:], v, core.ha, core.save)
    if e.startswith('restore_file:'):
        return write_file(e[13:], None, core.ha, core.save)
    if e == 'reload':
        require(v in ('automation', 'script', 'scene', 'template', 'input_boolean', 'input_number'))
        core.ha('services/' + v + '/reload', {})
    elif e == 'restart_core':
        require(v == 'confirm' and core.ha('config/core/check_config', {})['result'] == 'valid')
        core.ha('services/homeassistant/restart', {})
    elif e.startswith('update:'):
        entity = e[7:]
        require(entity in s and entity.startswith('update.') and s[entity]['state'] == 'on'
                and not core.bridge(entity))
        a = s[entity]['attributes']
        require(a.get('in_progress') is False and a['latest_version'] == v and a['supported_features'] & 1)
        core.ha('services/update/install', dict(entity_id=entity, **({'version': v} if a['supported_features'] & 2 else {})))
    elif e.startswith('app:'):
        slug = e[4:]
        require(re.fullmatch('[a-z0-9_]+', slug) and not slug.endswith('franek_bridge_release')
                and slug != 'self')
        if v == 'install':
            supervisor(core.h, 'store/addons/' + slug + '/install', {})
        elif v.startswith('{'):
            p = json.loads(v)
            require(p and set(p) <= {'boot', 'watchdog', 'auto_update'})
            for k, x in p.items():
                require(x in ('auto', 'manual') if k == 'boot' else type(x) is bool)
            supervisor(core.h, 'addons/' + slug + '/options', p)
        else:
            require(v in ('start', 'stop', 'restart', 'uninstall'))
            supervisor(core.h, 'addons/' + slug + '/' + v, {})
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
