"""Constrained Core WebSocket commands. Registry contents stay local."""
import json
import os
import re
from vault import require

LISTS = {
    'areas': 'config/area_registry/list',
    'floors': 'config/floor_registry/list',
    'entities': 'config/entity_registry/list',
    'devices': 'config/device_registry/list',
    'users': 'config/auth/list',
    'dashboards': 'lovelace/dashboards/list',
    'integrations': 'config_entries/get',
}


def command(kind, **fields):
    from websockets.sync.client import connect
    with connect('ws://supervisor/core/websocket', open_timeout=10,
                 close_timeout=5, max_size=8*1024**2, proxy=None) as sock:
        require(json.loads(sock.recv(timeout=10))['type'] == 'auth_required')
        sock.send(json.dumps(dict(type='auth', access_token=os.environ['SUPERVISOR_TOKEN'])))
        require(json.loads(sock.recv(timeout=10))['type'] == 'auth_ok')
        sock.send(json.dumps(dict(type=kind, id=1, **fields)))
        r = json.loads(sock.recv(timeout=30))
        require(r.get('id') == 1 and r.get('success') is True)
        return r.get('result')


def summary():
    totals = {}
    for key, op in LISTS.items():
        try:
            rows = command(op)
            require(isinstance(rows, list))
            totals[key] = len(rows)
            if key == 'integrations':
                totals['attention'] = sorted(set(x['domain'] for x in rows if x.get('state') != 'loaded'))
            if key == 'users':
                totals['inactive'] = sum(not x['is_active'] for x in rows)
        except Exception:
            totals[key] = None
    return json.dumps(totals)


def change(op, payload, data, save):
    p = json.loads(payload)
    if op == 'dashboard':
        require(set(p) == {'path','title','entities'} and re.fullmatch('fb-[a-z0-9-]+', p['path']))
        require(type(p['title']) is str and 0 < len(p['title']) < 80)
        require(1 <= len(p['entities']) <= 80 and all(re.fullmatch(
            '(light|sensor|binary_sensor|climate|switch|cover)[.][a-z0-9_]+', e) for e in p['entities']))
        args = dict(url_path=p['path'])
        old = command('lovelace/config', **args)
        new = dict(views=[dict(title=p['title'], cards=[dict(type='entities', entities=p['entities'])])])
        save(data / (p["path"] + ".json"), dict(old=old, new=new))
        command('lovelace/config/save', config=new, **args)
        require(command('lovelace/config', **args) == new)
        return 'PANEL OK'
    if op == 'integration_reload':
        require(set(p) == {'entry_id'} and re.fullmatch('[a-zA-Z0-9_-]+',p['entry_id']))
        command('config_entries/reload', **p)
        return 'ZLECONO'
    allowed = {
        'entities': ('entity_id', {'name','area_id'}),
        'devices': ('id', {'name_by_user','area_id'}),
        'areas': ('area_id', {'name','floor_id'}),
        'floors': ('floor_id', {'name'}),
        'users': ('id', {'name'}),
    }
    key, changes = allowed[op]
    require(set(p) <= changes | {key} and len(p) >= 2 and key in p)
    require(all(type(x) is str and 1 <= len(x) <= 120 and x.isprintable() for x in p.values()))

    def current():
        return next(x for x in command(LISTS[op]) if x[key] == p[key])
    old = current()
    if op == 'users':
        require(not old.get('system_generated') and not old.get('is_owner'))
        method = 'config/auth/update'
        args = dict(user_id=p[key], name=p['name'])
    else:
        method = LISTS[op].removesuffix('list') + 'update'
        args = dict(p)
        if op == 'devices':
            args['device_id'] = args.pop('id')
    save(data / ('last_' + op + '.json'), {k: old.get(k) for k in p})
    command(method, **args)
    result = current()
    require(all(result.get(k) == v for k,v in p.items()))
    return 'REJESTR OK'
