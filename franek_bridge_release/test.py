import os, time, json, re, secrets, math
import retry_read
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
L, C, A, G = ([], [], [], '')
import controls, admin, sys
VERSION = '2.0.3'
import channel, jobs
owner = ''
worker = None
expand = False
profile = {}
monitor = controls.Monitor()


def setup(p):
    global L, C, A, G, profile
    need(re.fullmatch('[a-zA-Z0-9_-]{20,100}', p['sheet']))
    for name, d in [('lights', 'light'), ('climate', 'climate'), ('automation', 'automation')]:
        items = p[name]
        need(1 <= len(items) <= 200 and len(set(items)) == len(items) and all((re.fullmatch(d + '[.][a-z0-9_]+', e) for e in items)))
    for field, domain in [('switches', 'switch'), ('covers', 'cover'), ('watch', '[a-z_]+')]:
        need(all(re.fullmatch(domain + '[.][a-z0-9_]+', e) for e in p.get(field, [])))
    profile = p
    L, C, A = (p['lights'], p['climate'], p['automation'])
    G = 'https://sheets.googleapis.com/v4/spreadsheets/' + p['sheet'] + '/values'
B = 'http://supervisor/core/api/'

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def need(x):
    if not x:
        raise ValueError('rejected')

def err(e):
    return admin.verify.status(e)

def ha(path, data=None, missing=False, raw=False, params=None):
    r = h.request('GET' if data is None else 'POST', B + path, json=data, params=params, timeout=(10, 180 if path=='services/update/install' else 30), allow_redirects=False)
    if missing and r.status_code == 404:
        return None
    r.raise_for_status()
    need(r.status_code in (200, 201, 204))
    if raw:
        return r.text
    return r.json() if r.content else {}

def put(parts):
    r = g.post(G + ':batchUpdate', json={'valueInputOption': 'RAW', 'data': [{'range': k, 'values': v} for k, v in parts.items()]}, timeout=15)
    r.raise_for_status()

def read():
    r = retry_read.get(g, G + '/Sterowanie!A2:C2', params={'valueRenderOption': 'FORMULA'}, timeout=8)
    r.raise_for_status()
    return (r.json().get('values') or [[]])[0]

def snapshot():
    return {x['entity_id']: x for x in ha('states') if keep(x)}

def bridge(e):
    return bool(re.fullmatch('update\\.franek_bridge_release(_update|_aktualizacja)?', e))

def update_rows(s):
    rows = []
    for e in sorted(s):
        if e.startswith('update.'):
            a = s[e]['attributes']
            rows.append([e, s[e]['state'], str(a.get('installed_version') or '')[:80],
                         str(a.get('latest_version') or '')[:80], a.get('supported_features') or 0])
    return rows

def status(s):
    ids = [e for e in s if bridge(e)]
    if len(ids) != 1:
        return ['BRAK' if not ids else 'WIELE', '', '', '', '']
    x = s[ids[0]]
    a = x['attributes']
    return [ids[0], x['state'], a.get('installed_version', ''), a.get('latest_version', ''), a.get('supported_features', 0)]

def upgrade(v, s):
    e, state, old, new, flags = status(s)
    need(bridge(e) and state == 'on' and (old == VERSION) and (new == v) and re.fullmatch('[0-9]+\\.[0-9]+\\.[0-9]+', v))
    need(tuple(map(int, v.split('.'))) > tuple(map(int, VERSION.split('.'))) and flags & 1 and flags & 8)
    need(s[e]['attributes'].get('in_progress') is False)
    need(ha('states/' + e)['attributes'].get('latest_version') == v)
    save(Path('/data/pending.json'), dict(target=v, previous=VERSION, requested=now()))
    ha('services/update/install', {'entity_id': e, 'backup': True, **({'version': v} if flags & 2 else {})})
    return 'ZLECONO - SPRAWDZ WERSJE'

def compile_steps(p, s, kind, key):
    need(kind in ('automation', 'script') and isinstance(p, dict) and (set(p) <= {'steps', 'at', 'motion', 'sun', 'days', 'dark','offset','mode','motion_seconds'}))
    need(re.fullmatch('fb_[a-z][a-z0-9_]{0,35}', key))
    steps = p['steps']
    need(type(steps) == list and 1 <= len(steps) <= 15)
    seq = []
    duration = 0
    for pair in steps:
        need(type(pair) == list and len(pair) == 2)
        e, v = pair
        if e == 'wait':
            need(type(v) == int and 1 <= v <= 10800)
            duration += v
            need(duration <= 10800)
            seq.append({'delay': {'seconds': v}})
        elif e in C:
            need(type(v) in (float, int) and math.isfinite(v) and (16 <= v <= 24))
            seq.append({'action': 'climate.set_temperature', 'target': {'entity_id': e}, 'data': {'temperature': v}})
        elif e in profile.get('switches',[])+profile.get('covers',[]) or (e in L and isinstance(v,dict)):
            path,data = controls.plan(e,v,s,profile)
            data.pop('entity_id')
            seq.append(dict(action=path.replace('/','.'),target=dict(entity_id=e),data=data))
        else:
            seq.append(action(e, v))
    name = 'FB ' + key[3:].replace('_', ' ')
    if kind == 'script':
        need(len(p) == 1)
        return dict(alias=name, mode='restart', sequence=seq)
    need(sum((k in p for k in ('at', 'motion', 'sun'))) == 1)
    if 'sun' in p:
        need(p['sun'] in ('sunrise', 'sunset'))
        trig = {'trigger': 'sun', 'event': p['sun']}
    else:
        if 'at' in p:
            need(re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',p['at']))
            trig = dict(trigger='time',at=p['at']+':00')
        else:
            e=p['motion']
            need(e in s and e.startswith('binary_sensor.') and s[e]['attributes'].get('device_class') in ('motion','occupancy'))
            trig={'trigger':'state','entity_id':e,'from':'off','to':'on'}
    if 'offset' in p:
        offset = p['offset']
        need('sun' in p and type(offset)==int and -720<=offset<=720)
        trig['offset'] = offset*60
    if 'motion_seconds' in p:
        n = p['motion_seconds']
        need('motion' in p and type(n)==int and 1<=n<=3600)
        trig['for'] = {'seconds':n}
    mode = p.get('mode','restart')
    need(mode in ('single','restart','queued','parallel'))
    cond = []
    if 'days' in p:
        days = p['days']
        need(type(days) == list and 1 <= len(days) <= 7 and all((x in ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun') for x in days)))
        cond.append({'condition': 'time', 'weekday': days})
    if 'dark' in p:
        need(p['dark'] is True)
        cond.append({'condition': 'state', 'entity_id': 'sun.sun', 'state': 'below_horizon'})
    return dict(alias=name, mode=mode, triggers=[trig], conditions=cond, actions=seq)

def keep(x):
    if x['entity_id'].startswith('update.'):
        return True
    d = x['entity_id'].split('.')[0]
    return d in ('light', 'climate', 'switch', 'cover', 'automation', 'script', 'scene') or (d == 'sensor' and x['attributes'].get('device_class') in ('temperature', 'power', 'energy')) or (d == 'binary_sensor' and x['attributes'].get('device_class') in ('motion', 'occupancy', 'connectivity'))

def table(s, stamp):
    rows = [['Typ', 'Nazwa', 'Entity ID', 'Stan', 'Temperatura aktualna', 'Nastawa', 'Odczyt UTC']]
    for e, x in sorted(s.items()):
        a = x['attributes']
        d = e.split('.')[0]
        rows.append([d, str(a.get('friendly_name', ''))[:150], e, x['state'][:90], x['state'] if d == 'sensor' else a.get('current_temperature', ''), a.get('temperature', ''), stamp])
    return rows[:3000]

def pad(rows, n, w):
    return rows[:n] + [[''] * w for _ in range(max(0, n - len(rows)))]

def diagnostic():
    log = ha('error_log', raw=True)[-500000:]
    counts = Counter()
    for line in log.splitlines():
        m = re.search('\\b(ERROR|WARNING|CRITICAL)\\b.*?\\[([a-zA-Z0-9_.]+)\\]', line)
        if m:
            label = next((x for x in ('timeout', 'authentication', 'unavailable', 'failed', 'connection') if x in line.lower()), 'inne')
            counts[m[1], m[2], label] += 1
    return [[now(), 'Poziom', 'Modul', 'Kategoria', 'Liczba']] + [['', *k, n] for k, n in counts.most_common(49)]

def history(e):
    need(e in L + C + A)
    start = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec='seconds')
    rows = ha('history/period/' + start, params={'filter_entity_id': e, 'minimal_response': '1'})
    return [[now(), e, 'Stan']] + [['', x.get('last_changed', ''), x['state']] for x in (rows[0] if rows else [])[-99:]]

def action(e, v):
    need(e in L and v in ('on', 'off'))
    return {'action': 'light.turn_' + v, 'target': {'entity_id': e}}

def build(kind, key, p, s):
    if isinstance(p, dict) and 'steps' in p:
        return compile_steps(p, s, kind, key)
    need(re.fullmatch('fb_[a-z][a-z0-9_]{0,35}', key))
    name = 'FB ' + key[3:].replace('_', ' ')
    need(isinstance(p, dict) and set(p) <= {'lights', 'at', 'motion', 'minutes'})
    ls = p['lights']
    need(isinstance(ls, dict) and 1 <= len(ls) <= 200)
    seq = [action(e, v) for e, v in ls.items()]
    if kind == 'scene':
        need(len(p) == 1)
        return {'name': name, 'entities': {e: {'state': v} for e, v in ls.items()}}
    n = p.get('minutes', 0)
    need(type(n) == int and 0 <= n <= 180)
    if n:
        need(set(ls.values()) == {'on'})
        seq += [{'delay': {'minutes': n}}] + [action(e, 'off') for e in ls]
    doc = {'alias': name, 'mode': 'restart'}
    if kind == 'script':
        need('at' not in p and 'motion' not in p)
        return dict(doc, sequence=seq)
    need(kind == 'automation' and ('at' in p) != ('motion' in p))
    if 'at' in p:
        need(re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]', p['at']))
        trig = {'trigger': 'time', 'at': p['at'] + ':00'}
    else:
        e = p['motion']
        need(e in s and e.startswith('binary_sensor.') and (s[e]['attributes'].get('device_class') in ('motion', 'occupancy')))
        trig = {'trigger': 'state', 'entity_id': e, 'from': 'off', 'to': 'on'}
    return dict(doc, triggers=[trig], conditions=[], actions=seq)

def save(file, x):
    tmp = file.with_name('.' + secrets.token_hex(16) + '.tmp')
    with tmp.open('x') as out:
        json.dump(x,out)
        out.flush()
        os.fsync(out.fileno())
    tmp.replace(file)

def config(cmd, payload, s):
    op, kind, key = cmd.split(':')
    need(kind in ('automation', 'script', 'scene') and re.fullmatch('fb_[a-z][a-z0-9_]{0,35}', key))
    path = 'config/' + kind + '/config/' + key
    file = Path('/data') / (kind + '_' + key + '.json')
    prior = json.loads(file.read_text()) if file.exists() else None
    live = ha(path, missing=True)
    if op == 'preview':
        return json.dumps(build(kind, key, json.loads(payload), s), ensure_ascii=False)
    if op in ('enable', 'disable'):
        need(kind == 'automation' and prior and (live == prior['live']) and (live is not None))
        ids = [i for i in s if i.startswith('automation.') and s[i]['attributes'].get('id') == key]
        need(len(ids) == 1)
        goal = 'on' if op == 'enable' else 'off'
        ha('services/automation/turn_' + goal, {'entity_id': ids[0]})
        return 'OK' if ha('states/' + ids[0])['state'] == goal else 'NIEPOTWIERDZONE'
    if op == 'delete':
        need(prior and live and live == prior['live'] and payload == 'confirm')
        save(file.with_suffix('.deleted'), prior)
        response = h.delete(B + path, timeout=30, allow_redirects=False)
        response.raise_for_status()
        need(ha(path, missing=True) is None)
        file.unlink()
        return 'USUNIĘTO ' + key
    if op in ('stop', 'trigger'):
        need(prior and live and live == prior['live'] and payload == 'confirm')
        if op == 'stop':
            need(kind == 'script' and 'script.' + key in s)
            ha('services/script/turn_off', {'entity_id': 'script.' + key})
        else:
            need(kind == 'automation')
            ids = [e for e in s if e.startswith('automation.') and s[e]['attributes'].get('id') == key]
            need(len(ids) == 1)
            ha('services/automation/trigger', {'entity_id': ids[0], 'skip_condition': False})
        return 'ZLECONO'
    if op == 'run':
        need(kind in ('script', 'scene') and prior and (live == prior['live']) and (live is not None))
        entity = kind + '.' + key
        if kind == 'scene':
            ids = [i for i in s if i.startswith('scene.') and s[i]['attributes'].get('id') == key]
            need(len(ids) == 1)
            entity = ids[0]
        need(entity in s and s[entity]['attributes'].get('friendly_name') == 'FB ' + key[3:].replace('_', ' '))
        if kind=='script':
            return admin.verify.script(ha,key,admin.CONFIG/'STOP')
        ha('services/' + kind + '/turn_on', {'entity_id': entity})
        return 'WYSŁANO ' + entity
    if op == 'check':
        need(live is not None and prior and (live == prior['live']))
        return json.dumps(prior['spec'])
    if op == 'create':
        need(live is None and prior is None)
    else:
        need(op in ('edit', 'undo') and prior and (live is not None) and (live == prior['live']))
    spec = prior['before'] if op == 'undo' else json.loads(payload)
    new = build(kind, key, spec, s)
    if prior:
        save(file.with_suffix('.bak'), prior)
    save(file.with_suffix('.pending'), {'old': prior, 'spec': spec, 'requested': now()})
    ha(path, new)
    actual = ha(path)
    need(isinstance(actual, dict) and actual.get('alias', actual.get('name')) == new.get('alias', new.get('name')))
    save(file, {'spec': spec, 'live': actual, 'before': prior['spec'] if prior else None})
    file.with_suffix('.pending').unlink(missing_ok=True)
    return 'ZAPIS HA ' + key

def execute(e, v, s):
    if e == 'jobs' and worker:
        return worker.status(v)
    if e == 'store':
        return admin.catalog(h,v)
    if e == 'yaml':
        return admin.file_info(v)
    if worker:
        if e == 'session' or e.partition(':')[0] in ('begin','apply','end','resume_work'):
            return worker.submit(e,v)
        if e.partition(':')[0] in admin.MUTATIONS | admin.management.OPS | {
                'bridge_update','maintenance','update','app','file','patch_yaml','restore_file','registry','reload','restart_core'}:
            return worker.submit('session',json.dumps([[e,v]]))
        need(e!='backup')
        if worker.busy and (e in ('resume','batch') or e in A):
            return 'ZAJĘTY - trwa sesja administracyjna'
    if e == 'access' and v == 'list':
        return json.dumps({k: profile.get(k,[]) for k in
                           ('lights','climate','automation','switches','covers')})
    if e == 'diagnostics' and v == 'check':
        return 'HA OK, ' + str(len(s)) + ' encji; ' + str(sum((i in s for i in L + C))) + '/' + str(len(L + C)) + '; ' + VERSION
    if e == 'simulate' or e == 'batch':
        return controls.batch(v, s, profile, ha, e == 'simulate')
    if e == 'report' and v == 'technical':
        return controls.report(s, profile)
    if e == 'energy' and v == 'cost':
        return controls.energy(s, profile)
    if e == 'system' and v == 'stats':
        return controls.system(h)
    if e == 'registry' and v == 'summary':
        return admin.registry.summary()
    if e == 'apps' and v == 'list':
        return controls.inventory(h)
    if e == 'notify' and v == 'dismiss':
        ha('services/persistent_notification/dismiss',dict(notification_id='franek_test'))
        return 'ZLECONO'
    if e == 'notify' and v == 'test':
        ha('services/persistent_notification/create', dict(title='Franek Bridge', message='Test powiadomienia', notification_id='franek_test'))
        return 'ZLECONO'
    if e == 'resume' and v == 'confirm':
        return controls.resume(ha, True)
    if e == 'session':
        return admin.propose(json.loads(v), save)
    if e.split(':')[0] in admin.MUTATIONS or e in ('bridge_update', 'backup', 'maintenance'):
        return admin.propose([[e, v]], save)
    if e in profile.get('switches', []) + profile.get('covers', []) or (e in L and v.startswith('{')):
        return controls.batch(json.dumps([[e, json.loads(v) if v.startswith('{') else v]]), s, profile, ha)

    if e == 'logs' and v == 'summary':
        put({'Raport!A1:E50': pad(diagnostic(), 50, 5)})
        return 'LOGI OK'
    if e in ('main_info','entry_info','dashboard','inspect','trace','repositories','logs','integrations','hacs'):
        return admin.management.report(e, v, sys.modules[__name__])
    if e == 'history':
        put({'Raport!A53:C152': pad(history(v), 100, 3)})
        return 'HISTORIA OK'
    if ':' in e:
        need(e.split(':')[0] in ('check','preview'))
        return config(e, v, s)
    need(e in s and s[e]['state'] not in ('unknown', 'unavailable'))
    if e in C:
        a = s[e]['attributes']
        t = float(v.replace(',', '.'))
        need(math.isfinite(t) and max(16, float(a.get('min_temp', 16))) <= t <= min(24, float(a.get('max_temp', 24))) and (s[e]['state'] == 'heat'))
        ha('services/climate/set_temperature', {'entity_id': e, 'temperature': t})
    else:
        need((e in L or e in A) and v in ('on', 'off'))
        if s[e]['state'] != v:
            ha('services/' + e.split('.')[0] + '/turn_' + v, {'entity_id': e})
    for i in range(5):
        x = ha('states/' + e)
        if e in C:
            if abs(float(x['attributes']['temperature']) - t) < 0.051:
                return 'OK'
        elif x['state'] == v:
            return 'OK'
        time.sleep(1)
    return 'NIEPOTWIERDZONE'

def fresh(a, key, end):
    return len(a) == 3 and all((isinstance(z, str) and 0 < len(z) <= 1500 for z in a)) and (a[0] == key) and (time.monotonic() < end)

def nonce():
    return ('fb1_' + secrets.token_hex(12), time.monotonic() + 120)

def extend_devices(s):
    for name,domain in [('lights','light'),('climate','climate'),('automation','automation'),
                        ('covers','cover'),('switches','switch')]:
        allowed = profile.setdefault(name,[])
        allowed[:] = sorted(e for e in s if e.startswith(domain+'.')
                           and e not in profile.get('excluded_entities',[]))

def run():
    started = now()
    previous_row = None
    key, end = ('AUTO',float('inf')) if owner else nonce()
    module = sys.modules[__name__]
    last = ['GOTOWY', '', '', '']
    next_sync = 0
    size = 3000
    audit = Path('/data/audit.json')
    events = json.loads(audit.read_text()) if audit.exists() else []
    print('Franek', VERSION, 'start')
    pending = Path('/data/pending.json')
    update = json.loads(pending.read_text()) if pending.exists() else {}
    result = 'START' if not update else 'ZAINSTALOWANO' if update.get('target') == VERSION else 'SPRAWDZ AKTUALIZACJE'
    failures = 0
    while True:
        try:
            if __name__ == '__main__':
                (admin.DATA / 'alive').touch()
            try:
                if not worker or not worker.busy:
                    controls.resume(ha)
                if not owner:
                    admin.process(module)
            except Exception as exc:
                print('SERWIS', err(exc))
            if time.monotonic() >= end:
                key, end = nonce()
            s = snapshot()
            try:
                monitor.tick(s, profile, ha)
            except Exception as exc:
                print('MONITOR', err(exc))
            if time.monotonic() >= end:
                key, end = nonce()
            a = read()
            accepted = False
            if owner:
                if expand:
                    extend_devices(s)
                # An old row normally survives a restart. Ignore it on first sync.
                if previous_row is None and a and isinstance(a[0],str) and (
                        a[0].startswith('fb1_') or (len(a[0])==25 and a[0]<started)):
                    previous_row = list(a)
                if previous_row is None:
                    previous_row = []
                if a and a != previous_row:
                    previous_row = list(a)
                    try:
                        accepted = channel.claim(module,a,started)
                        if not accepted:
                            raise channel.Denied('REPLAY')
                    except Exception as exc:
                        reason = str(exc) if isinstance(exc,channel.Denied) else 'INTERNAL '+err(exc)
                        print('AUTO ODMOWA',reason)
                        reference = a[0] if isinstance(a[0],str) and re.fullmatch(
                            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+]00:00',a[0]) else ''
                        last = ['ODMOWA '+reason, reference, '', '']
            elif fresh(a,key,end):
                accepted = True
                key,end = nonce()
            if accepted:
                old, e, v = a
                last = ['NIEPOTWIERDZONE', old, e[:100], v[:100] if e in L + C + A else '']
                try:
                    last[0] = execute(e, v, s)
                except Exception as ex:
                    last[0] = 'BLAD ' + err(ex)
                last[0] = last[0][:40000] if len(last[0]) <= 40000 else 'WYNIK ZA DŁUGI'
                events = ([[now(), e[:100], last[0][:200]]] + events)[:40]
                save(audit, events)
                if not owner or (e not in ('jobs','store','diagnostics','access','report') and
                                 not last[0].startswith('W KOLEJCE')):
                    next_sync = 0
                if not last[0].startswith('W KOLEJCE') and (e in L+C+A or e in ('batch','resume') or e in profile.get('switches',[])+profile.get('covers',[])):
                    s = snapshot()
            stamp = now()
            parts = {'Sterowanie!A4:F10': [[key, stamp] + last, ['Encja', 'Stan HA']] + [[e, s.get(e, {}).get('state', 'brak')] for e in L[:5]]}
            progress = admin.DATA / 'progress.json'
            job = {}
            if progress.exists():
                job = json.loads(progress.read_text())
                parts['Raport!A203:D203'] = [[job['ticket'], job['stage'], job['done'], job.get('backup', '')]]
            if worker:
                parts['Raport!A207:F207'] = [[job.get(k,'') for k in ('ticket','operation','total','percent','started','ended')]]
                parts['Raport!A204:D204'] = [[worker.work.get('group',''), worker.queue.qsize(),
                                              job.get('after',''), 'AUTO']]
            sync = time.monotonic() >= next_sync
            if sync:
                parts['Sterowanie!D5:F10'] = [
                    ['Franek Bridge', VERSION, 'UTC'],
                    ['Stan połączenia', 'diagnostics', 'check'],
                    ['Dozwolone encje', 'access', 'list'],
                    ['Oświetlenie', 'light.…', 'on / off'],
                    ['Ogrzewanie', 'climate.…', '16–24 °C'],
                    ['Potwierdzenie', 'D4 = wysłany kod', 'C4 = wynik']]
                if owner:
                    parts['Sterowanie!D5:F10'][-1] = ['AUTO', 'A2 = czas z B4', 'D4 = czas z A2']
                rows = table(s, stamp)
                if len(rows) > size:
                    size = len(rows)
                parts['Encje!A1:G' + str(size)] = pad(rows, size, 7)
                parts['Raport!A155:C195'] = pad([['UTC', 'Cel', 'Wynik']] + events, 41, 3)
                parts['Raport!A209:E210'] = [['Start', 'Wersja', 'Poprzednia', 'Cel', 'Zlecono'], [result, VERSION, update.get('previous', ''), update.get('target', ''), update.get('requested', '')]]
                updates = update_rows(s)
                parts['Raport!A213:E300'] = pad([
                    ['Widoczne encje update', len(updates), 'Pokazano', min(86, len(updates)), stamp],
                    ['Encja', 'Stan', 'Zainstalowana', 'Dostepna', 'Funkcje']
                ] + updates, 88, 5)
                parts['Raport!A205:E206'] = [['Aktualizacja', 'Stan', 'Zainstalowana', 'Dostepna', 'Funkcje'], status(s)]
                parts['Raport!A198:B202'] = [['Wersja', VERSION], ['UTC', stamp], ['Swiatla', sum((e in s for e in L))], ['Termostaty', sum((e in s for e in C))], ['Niedostepne', sum((x['state'] == 'unavailable' for x in s.values()))]]
            put(parts)
            if sync:
                if not next_sync:
                    print('Synchronizacja OK', len(rows) - 1)
                size = len(rows)
                next_sync = time.monotonic() + 60
            failures = 0
            time.sleep(10)
        except Exception as ex:
            failures += 1
            print('BLAD', err(ex))
            if worker and failures==3:
                worker.alert('Trzy błędy synchronizacji '+err(ex))
            time.sleep(min(60,5*2**min(4,failures)))
if __name__ == '__main__':
    setup(json.loads(Path('/config/profile.json').read_text(encoding='utf-8-sig')))
    import requests
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import AuthorizedSession
    h = requests.Session()
    h.trust_env = False
    h.headers['Authorization'] = 'Bearer ' + os.environ['SUPERVISOR_TOKEN']
    options = admin.DATA/'options.json'
    opts = json.loads(options.read_text()) if options.exists() else {}
    owner = (opts.get('automatic_owner') or '').strip().lower()
    scopes = ['https://www.googleapis.com/auth/spreadsheets']
    if owner:
        need(re.fullmatch(r'[^@\s]+@[^@\s]+[.][^@\s]+',owner))
        scopes.append('https://www.googleapis.com/auth/drive.metadata.readonly')
        expand = opts.get('all_supported_devices') is True
    creds = Credentials.from_service_account_file('/config/google.json',scopes=scopes)
    service = creds.service_account_email.lower()
    g = AuthorizedSession(creds)
    # Never replay an approval across a crash, restore or upgrade.
    for path in [admin.CONFIG/'approved.json', admin.DATA/'proposal.json']:
        path.unlink(missing_ok=True)
    job = admin.DATA/'progress.json'
    if job.exists():
        state = json.loads(job.read_text())
        if state['stage'].startswith(('KOPIA','REALIZACJA','OPERACJA','KONTROLA')):
            state['stage'] = 'PRZERWANO - SPRAWDŹ STAN HA'
            save(job, state)
    if owner:
        worker = jobs.Worker(sys.modules[__name__])
        worker.start()
        profile['_automatic'] = True
    import panel
    import chat_access
    try:
        snippet = admin.CONFIG / ('czaty-auto.txt' if owner else 'czaty.txt')
        if not snippet.exists():
            with snippet.open('x',encoding='utf-8-sig') as dst:
                dst.write(chat_access.instructions(profile['sheet'],bool(owner)))
    except OSError:
        print('Instrukcja czatów dostępna w panelu')
    panel.start(profile, save)
    run()
