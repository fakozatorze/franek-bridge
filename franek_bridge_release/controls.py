import json
import re
import time
from pathlib import Path
from collections import Counter
from vault import require, supervisor

SERVICE = Path('/data/service.json')


def plan(e, value, states, profile):
    domain = e.split('.')[0]
    require(e in states and states[e]['state'] not in ('unknown', 'unavailable'))
    require(domain in ('light', 'switch', 'cover', 'climate', 'automation'))
    require(e in profile.get({'light': 'lights', 'switch': 'switches',
                              'cover': 'covers'}.get(domain, domain), []))
    data = {'entity_id': e}
    attrs = states[e]['attributes']
    if domain == 'climate':
        t = float(str(value).replace(',', '.'))
        require(states[e]['state'] == 'heat' and
                max(16, float(attrs.get('min_temp', 16))) <= t <= min(24, float(attrs.get('max_temp', 24))))
        service = 'set_temperature'
        data['temperature'] = t
    elif domain == 'cover':
        require(value in ('open', 'close', 'stop'))
        service = value + '_cover'
    elif domain == 'light' and isinstance(value, dict):
        require(value and set(value) <= {'brightness_pct', 'color_temp_kelvin', 'rgb_color'})
        require(not ('color_temp_kelvin' in value and 'rgb_color' in value))
        for k, v in value.items():
            if k == 'rgb_color':
                require(type(v) is list and len(v) == 3 and all(type(n) is int and 0 <= n <= 255 for n in v))
            elif k == 'brightness_pct':
                require(type(v) is int and 1 <= v <= 100)
            else:
                require(type(v) is int and attrs['min_color_temp_kelvin'] <= v <= attrs['max_color_temp_kelvin'])
        data.update(value)
        service = 'turn_on'
    else:
        require(value in ('on', 'off'))
        service = 'turn_' + value
    return domain + '/' + service, data


def batch(raw, states, profile, ha, simulate=False):
    items = json.loads(raw)
    require(type(items) is list and 1 <= len(items) <= 20)
    calls = [plan(e, v, states, profile) for e, v in items]
    require(len({d['entity_id'] for _, d in calls}) == len(items))
    if simulate:
        return json.dumps(calls)
    result = []
    waiting = {}
    for path, data in calls:
        e = data['entity_id']
        record = [e, 'niepotwierdzone']
        result.append(record)
        try:
            ha('services/' + path, data)
            waiting[e] = path, data, record
        except Exception:
            break
    for attempt in range(5):
        if not waiting:
            break
        if attempt:
            time.sleep(1)
        try:
            live = {x['entity_id']:x for x in ha('states')}
        except Exception:
            break
        for e, (path, data, record) in list(waiting.items()):
            row = live.get(e, {})
            if matches(path, data, row):
                record[1] = 'OK'
                del waiting[e]
    return json.dumps(result, ensure_ascii=False)


def matches(path, data, row):
    state = row.get('state')
    attrs = row.get('attributes',{})
    if state in (None, 'unavailable','unknown'):
        return False
    if path.startswith('cover/'):
        return state == {'cover/open_cover':'open','cover/close_cover':'closed'}.get(path)
    try:
        if path == 'climate/set_temperature':
            return abs(float(attrs['temperature']) - data['temperature']) < .051
        if state != ('on' if path.endswith('/turn_on') else 'off'):
            return False
        if 'brightness_pct' in data and abs(attrs['brightness'] - data['brightness_pct']*2.55) > 2:
            return False
        if 'rgb_color' in data and list(attrs['rgb_color']) != data['rgb_color']:
            return False
        if 'color_temp_kelvin' in data and abs(attrs['color_temp_kelvin'] - data['color_temp_kelvin']) > 50:
            return False
        return True
    except (ValueError,TypeError,KeyError):
        return False


def report(states, profile):
    metrics = {}
    for e, row in states.items():
        a = row['attributes']
        if a.get('device_class') in ('energy', 'power'):
            metrics[e] = [row['state'], a.get('unit_of_measurement', '')]
    return json.dumps(dict(domains=Counter(e.split('.')[0] for e in states),
                           unavailable=[e for e in states if states[e]['state'] == 'unavailable'][:40],
                           energy=dict(list(metrics.items())[:50]),
                           service=SERVICE.exists()), ensure_ascii=False)


def pause(raw, allowed, states, ha, save):
    p = json.loads(raw)
    ids, minutes = p['ids'], p['minutes']
    require(not SERVICE.exists() and type(minutes) is int and 1 <= minutes <= 120)
    require(type(ids) is list and ids and len(set(ids)) == len(ids)
            and all(e in allowed and states[e]['state'] in ('on', 'off') for e in ids))
    active = [e for e in ids if states[e]['state'] == 'on']
    require(active)
    save(SERVICE, dict(until=time.time() + minutes * 60, active=active))
    ha('services/automation/turn_off', {'entity_id': active, 'stop_actions': False})
    return 'SERWIS ZLECONY'


def resume(ha, force=False):
    if SERVICE.exists():
        p = json.loads(SERVICE.read_text())
        if force or time.time() >= p['until']:
            for e in p['active']:
                require(re.fullmatch('automation[.][a-z0-9_]+', e))
                if ha('states/' + e)['state'] != 'on':
                    ha('services/automation/turn_on', {'entity_id': e})
                    require(ha('states/' + e)['state'] == 'on')
            SERVICE.unlink()
            return 'WZNOWIONO'
    return 'BEZ ZMIAN'


class Monitor:
    def __init__(self):
        self.last = None
        self.since = {}

    def tick(self, states, profile, ha):
        now = time.monotonic()
        self.since = {e: self.since.get(e, now) for e in profile.get('watch', [])
                      if states.get(e, {}).get('state', 'unavailable') in ('unknown', 'unavailable')}
        down = sorted(e for e, t in self.since.items() if now - t >= 180)
        if down != self.last:
            if down or self.last:
                ha('services/persistent_notification/create',
                   dict(notification_id='franek_health', title='Franek Bridge',
                        message='Niedostępne urządzenia: ' + ', '.join(down) if down else 'Łączność przywrócona'))
            self.last = down


def inventory(client):
    apps = supervisor(client, 'addons')['addons']
    return json.dumps([[a['slug'], a.get('state'), a.get('version'), a.get('version_latest')]
                       for a in apps][:120])


def energy(states, profile):
    results = {}
    for e, rate in profile.get('tariffs', {}).items():
        require(type(rate) in (int, float) and 0 <= rate <= 100)
        row = states.get(e)
        if not row or row['state'] in ('unknown', 'unavailable'):
            continue
        a = row['attributes']
        require(a.get('device_class') == 'energy')
        kwh = float(row['state']) * {'Wh': 0.001, 'kWh': 1, 'MWh': 1000}[a['unit_of_measurement']]
        results[e] = {'kWh': round(kwh, 3), 'PLN': round(kwh * rate, 2)}
    return json.dumps(results, allow_nan=False)


def system(client):
    result = {}
    for path in ['core/stats', 'supervisor/stats', 'host/info', 'os/info', 'supervisor/info', 'core/info']:
        try:
            values = supervisor(client, path)
            result[path] = {k: values[k] for k in ('cpu_percent','memory_percent','memory_usage',
                            'disk_total','disk_used','disk_free','boot_timestamp','version',
                            'version_latest','healthy','supported') if k in values}
        except Exception:
            result[path] = None
    return json.dumps(result)
