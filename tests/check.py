import tempfile, os, json, yaml, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1] / 'franek_bridge_release')
sys.path.insert(0, os.getcwd())
import test as t
t.setup({'sheet': 'x' * 25, **{n: [d + '.test_' + str(i) for i in range(count)] for n, d, count in [('lights', 'light', 5), ('automation', 'automation', 3), ('climate', 'climate', 3)]}})
from unittest.mock import Mock, patch
assert yaml.safe_load(open('config.yaml'))['version'] == '2.0.2'
l = t.L[0]
c = t.C[0]
a = t.A[0]
s = {l: dict(state='off', attributes={}), c: dict(state='heat', attributes={'temperature': 19}), a: dict(state='on', attributes={})}

def reject(f, *args):
    try:
        f(*args)
    except (ValueError, TypeError, KeyError):
        return
    raise AssertionError(args)
for k in ['scene', 'script', 'automation']:
    p = {'lights': {l: 'on'}}
    if k == 'automation':
        p.update(at='22:01', minutes=5)
    assert t.build(k, 'fb_test', p, s)
    reject(t.build, k, 'bad', p, s)
    reject(t.build, k, 'fb_test', dict(p, lights={'switch.grzejnik': 'on'}), s)
with patch.object(t, 'ha', return_value={'attributes': {'temperature': 20}, 'state': 'on'}) as m:
    for e, v in [(c, '25'), (c, 'nan'), (c, '14'), (l, 'toggle'), ('switch.test', 'on')]:
        reject(t.execute, e, v, s)
    assert not m.called
    assert t.execute(c, '20', s) == 'OK' and t.execute(l, 'on', s) == 'OK'
with tempfile.TemporaryDirectory() as d, patch.object(t, 'Path', lambda x: __import__('pathlib').Path(d)), patch.object(t, 'ha') as m:
    db = {}

    def api(p, data=None, **kw):
        if data:
            db[p] = data
        return db.get(p)
    m.side_effect = api
    for op, v in [('create', 'on'), ('edit', 'off'), ('undo', 'on')]:
        t.config(op + ':scene:fb_test', json.dumps({'lights': {l: v}}), s)
        assert list(db.values())[0]['entities'][l]['state'] == v
with tempfile.TemporaryDirectory() as d, patch.object(t, 'Path', lambda x: __import__('pathlib').Path(d) / 'audit'), patch.object(t, 'snapshot', return_value=s), patch.object(t, 'put') as put, patch.object(t, 'execute', return_value='OK') as ex, patch.object(t, 'read', side_effect=[[], ['foo', l, 'on'], ['foo', l, 'on'], KeyboardInterrupt()]), patch.object(t, 'nonce', side_effect=[('foo', 1000000000000.0), ('bar', 1000000000000.0)]), patch.object(t.time, 'sleep'):
    try:
        t.run()
    except KeyboardInterrupt:
        pass
    assert ex.call_count == 1 and put.call_count == 3
assert not t.fresh(['a', l, 'on'], 'a', 0)
print('OK')
p = {'steps': [[l, 'on'], ['wait', 120], [l, 'off'], [c, 20]]}
assert len(t.build('script', 'fb_abc', p, s)['sequence']) == 4
assert t.build('automation', 'fb_abc', dict(p, sun='sunset', days=['mon']), s)['conditions']
reject(t.build, 'script', 'fb_abc', {'steps': [[c, 32]]}, s)
reject(t.build, 'script', 'fb_abc', {'steps': [['shell_command.xxx', 'on']]}, s)
e = 'update.franek_bridge_release_update'
ss = {e: dict(state='on', attributes=dict(installed_version='2.0.2', latest_version='2.1.0', supported_features=9, in_progress=False))}
with patch.object(t, 'ha') as m:
    reject(t.upgrade, '2.1.0', {})
    reject(t.upgrade, '2.2.0', ss)
    assert not m.called
    m.return_value = ss[e]
    with patch.object(t, 'save'):
        t.upgrade('2.1.0', ss)
    m.assert_called_with('services/update/install', {'entity_id': e, 'backup': True})
print('1.2 OK')
ss[e]['attributes']['supported_features'] = 1
reject(t.upgrade, '2.1.0', ss)
assert not t.bridge('update.home_assistant_core_update')
assert t.execute('diagnostics', 'check', s).endswith(t.VERSION)
reject(t.setup, dict(sheet='bad'))
print('OK guardrails')

foreign = 'update.home_assistant_core_update'
other = {foreign: {'attributes': {}, 'state': 'unavailable','entity_id':foreign}}
assert t.keep(other[foreign])
assert t.status(other)[0]=='BRAK'
assert t.update_rows(other)==[[foreign,'unavailable','','',0]]
assert t.status({**ss,**other})[0]==e
assert t.status({**ss,'update.franek_bridge_release':ss[e]})[0]=='WIELE'
assert t.status({})[0]=='BRAK'
assert put.call_args_list[0].args[0]['Raport!A213:E300'][0][1]==0
assert len(put.call_args_list[0].args[0]['Raport!A213:E300'])==88
with patch.object(t,'ha') as m:
    reject(t.upgrade,'2.1.0',{foreign:ss[e]})
    assert not m.called
print('OK 2.0.2')
