"""Reviewed management operations, with fixed API paths and redacted reports."""
import hashlib
import json
import re
import registry
from vault import require, supervisor, ROOT

OPS = {'card', 'repository', 'entry', 'setup', 'rule', 'rollback', 'mobile', 'account', 'app_options',
       'dashboard_undo', 'helper', 'host_reboot', 'schedule'}
SLUG = '[a-z0-9_]+'
ID = '[A-Za-z0-9_-]+'

def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, allow_nan=False).encode()).hexdigest()


def rule_path(target):
    domain, key = target.split(':')
    require(domain in ('script','automation','scene') and re.fullmatch(ID, key)
            and not key.startswith('fb_'))
    return f'config/{domain}/config/{key}'


def report(e, v, core):
    if e == 'dashboard':
        require(re.fullmatch('fb-[a-z0-9-]+',v))
        panel = registry.command('lovelace/config',url_path=v)
        return json.dumps(dict(revision=digest(panel),views=[[c.get('type') for c in x.get('cards',[])]
                                                          for x in panel.get('views',[])]))
    if e == 'inspect':
        data = core.ha(rule_path(v))
        return json.dumps(dict(revision=digest(data), mode=data.get('mode'),
                               actions=len(data.get('actions',data.get('sequence',data.get('action',[])))),
                               triggers=len(data.get('triggers',data.get('trigger',[]))),
                               conditions=len(data.get('conditions', data.get('condition',[])))))
    if e == 'trace':
        domain, key = v.split(':')
        require(domain in ('script','automation') and re.fullmatch(ID,key))
        rows = registry.command('trace/list', domain=domain, item_id=key)
        return json.dumps([{k:r.get(k) for k in ('state','script_execution','last_step','timestamp')}
                           for r in rows[-10:]])
    if e == 'repositories' and v == 'list':
        rows = supervisor(core.h,'store/repositories')
        if type(rows) is dict:
            rows = rows['repositories']
        return json.dumps([x['slug'] for x in rows])
    if e == 'logs':
        require(v == 'supervisor' or re.fullmatch('app:' + SLUG,v))
        path = 'supervisor/logs' if v == 'supervisor' else 'addons/' + v[4:] + '/logs'
        with core.h.get(ROOT+path, stream=True, timeout=15, allow_redirects=False) as response:
            require(response.status_code == 200)
            lines = response.raw.read(512000).decode(errors='replace').upper().splitlines()
            return json.dumps({k:sum(k in l for l in lines) for k in
                               ['WARNING','ERROR','CRITICAL','TIMEOUT','FAILED']})
    if e == 'integrations' and v == 'list':
        return json.dumps([[x['domain'], x['entry_id'], x.get('state')]
                           for x in registry.command('config_entries/get')][:250])
    if e == 'hacs' and v == 'list':
        entries = {x['entry_id'] for x in registry.command('config_entries/get') if x['domain']=='hacs'}
        return json.dumps([x['entity_id'] for x in registry.command('config/entity_registry/list')
                           if x.get('config_entry_id') in entries and x['entity_id'].startswith('update.')])
    raise ValueError()


def edit(target, payload, undo, core, folder):
    path = rule_path(target)
    current = core.ha(path)
    rev = folder / ('rule_' + target.replace(':','_') + '.json')
    if undo:
        record = json.loads(rev.read_text())
        require(payload == 'confirm' and digest(current) == record['after'])
        new = record['old']
    else:
        p = json.loads(payload)
        require(digest(current) == p['revision'] and type(p['changes']) is dict and p['changes'])
        require(set(p['changes']) <= {'alias','name','mode','description','trigger','triggers',
                'condition','conditions','action','actions','sequence','entities','icon'})
        new = dict(current, **p['changes'])
        for short in ['action','condition','trigger']:
            require(not (short in new and short+'s' in new))
    require(core.ha(path) == current)
    core.save(rev,dict(old=current, after=digest(new)))
    core.ha(path,new)
    actual = core.ha(path)
    require(all(actual.get(k) == x for k,x in new.items()))
    core.save(rev,dict(old=current, after=digest(actual)))
    return 'ZAPIS ZWERYFIKOWANY'


def perform(e,v,core,folder):
    op, _, target = e.partition(':')
    if op == 'card':
        return registry.cards(v, folder, core.save)
    if op in ('rule','rollback'):
        return edit(target,v,op=='rollback',core,folder)
    if op == 'repository':
        if target == 'add':
            require(re.fullmatch(r'https://github[.]com/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+',v)
                    and v.split('/')[-1] not in ('.','..'))
            supervisor(core.h,'store/repositories',{'repository':v})
        elif target == 'remove':
            require(re.fullmatch('[a-f0-9]{8}',v))
            require(not supervisor(core.h,'addons/self/info')['slug'].startswith(v+'_'))
            supervisor(core.h,'store/repositories/'+v, method='DELETE')
        else:
            require(target=='refresh' and v=='confirm')
            supervisor(core.h,'store/reload',{})
    elif op == 'mobile':
        require(target in core.profile.get('phones',[]) and re.fullmatch('mobile_app_[a-z0-9_]+',target))
        require(0 < len(v) <= 400 and '{' not in v and not v.lower().startswith('command_'))
        core.ha('services/notify/'+target,dict(message=v,title='Franek Bridge'))
    elif op == 'account':
        require(v in ('activate','deactivate') and re.fullmatch(ID,target))
        users = registry.command('config/auth/list')
        user = next(x for x in users if x['id']==target)
        require(not user['is_owner'] and not user['system_generated'] and target != core.profile.get('owner_id')
                and 'system-admin' not in user['group_ids'])
        registry.command('config/auth/update', user_id=target, is_active=v=='activate')
    elif op == 'entry':
        require(re.fullmatch(ID,target))
        if v == 'reload':
            core.ha('services/homeassistant/reload_config_entry', dict(entry_id=target))
        else:
            require(v=='remove')
            if target not in core.profile.get('removable_entries',[]):
                require(getattr(core,'owner','') and core.profile.get('allow_failed_entries') is True)
                entries = registry.command('config_entries/get')
                match = [x for x in entries if x['entry_id']==target]
                require(len(match)==1 and match[0]['state'] in ('setup_error','migration_error','setup_retry')
                        and match[0]['domain'] in core.profile.get('integrations',[]))
            r = core.h.delete(core.B+'config/config_entries/entry/'+target,timeout=45,allow_redirects=False)
            require(200 <= r.status_code < 300)
            require(all(x['entry_id']!=target for x in registry.command('config_entries/get')))
            return 'USUNIĘTO WPIS'
    elif op == 'setup':
        require(re.fullmatch(SLUG,target) and target in core.profile.get('integrations',[]))
        fields = json.loads(v)
        require(type(fields) is dict and not re.search('password|secret|token|key|auth',v,re.I))
        path = 'config/config_entries/flow'
        flow = core.ha(path,dict(handler=target,show_advanced_options=False))
        if flow['type']=='form':
            require(re.fullmatch(ID,flow['flow_id']))
            flow = core.ha(path+'/'+flow['flow_id'],fields)
        if flow['type']!='create_entry':
            return 'NIEPOTWIERDZONE - dokończ w HA'
    elif op == 'app_options':
        require(re.fullmatch(SLUG,target) and target not in ('self','supervisor')
                and not target.endswith('franek_bridge_release'))
        p = json.loads(v)
        allowed = core.profile.get('app_fields',{}).get(target,[])
        require(type(p) is dict and p and set(p) <= set(allowed))
        base = 'addons/'+target
        old = supervisor(core.h,base+'/info')['options']
        data = {'options':dict(old,**p)}
        supervisor(core.h,base+'/options/validate',data)
        supervisor(core.h,base+'/options',data)
        actual = supervisor(core.h,base+'/info')['options']
        if not all(actual.get(k)==x for k,x in p.items()):
            # Roll back only touched fields, and only on a stable read.
            require(supervisor(core.h,base+'/info')['options']==actual)
            require(all(actual.get(k)==x for k,x in old.items() if k not in p)
                    and set(actual)<=set(old)|set(p))
            supervisor(core.h,base+'/options/validate',{'options':old})
            supervisor(core.h,base+'/options',{'options':old})
            require(supervisor(core.h,base+'/info')['options']==old)
            return 'NIEPOTWIERDZONE - COFNIĘTO OPCJE'
        return 'ZWERYFIKOWANO'
    elif op == 'dashboard_undo':
        require(re.fullmatch('fb-[a-z0-9-]+',target) and v=='confirm')
        record = json.loads((folder/(target+'.json')).read_text())
        require(registry.command('lovelace/config',url_path=target)==record['new'])
        registry.command('lovelace/config/save',url_path=target,config=record['old'])
    elif op == 'helper':
        require(target in ('input_boolean','input_number','input_text','timer','input_datetime','schedule'))
        p=json.loads(v)
        require(p['name'].startswith('FB ') and not any(k in p for k in ('id','type')))
        registry.command(target+'/create',**p)
    elif op == 'schedule':
        require(re.fullmatch('fb_[a-z0-9_]+',target))
        p=json.loads(v)
        require(set(p) <= {'monday','tuesday','wednesday','thursday','friday','saturday','sunday'})
        registry.command('schedule/update',schedule_id=target,**p)
    elif op == 'host_reboot':
        require(v=='confirm')
        supervisor(core.h,'host/reboot',{})
    else:
        raise ValueError()
    return 'ZLECONO'
