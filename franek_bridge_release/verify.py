"""Read-only checks. No retries of actions, no raw exception text."""
import time
import requests
import registry



class Failure(ValueError):
    """Only locally defined messages, never remote text."""


def status(exc):
    if isinstance(exc, Failure):
        return str(exc)
    code = getattr(getattr(exc, 'response', None), 'status_code', None)
    if type(code) is int:
        return 'HTTP '+str(code)
    if isinstance(exc, requests.Timeout):
        return 'TIMEOUT'
    if isinstance(exc, requests.ConnectionError):
        return 'POŁĄCZENIE'
    if isinstance(exc, ValueError):
        return 'NIEZGODNE DANE LUB WARUNKI'
    return type(exc).__name__


def poll(read, attempts, delay, stop):
    reason = 'BRAK DANYCH'
    for i in range(attempts):
        if stop.exists():
            raise Failure('STOP LOKALNY')
        try:
            reason = read()
            if reason is True:
                return 'ZWERYFIKOWANO'
        except Failure:
            raise
        except Exception as exc:
            reason = status(exc)
            if reason in ('HTTP 401','HTTP 403'):
                break
        if i+1 < attempts:
            time.sleep(delay)
    return 'NIEPOTWIERDZONE '+str(reason)


def app(api, slug, action, stop):
    path = 'addons/'+slug+'/'
    target = 'stopped' if action=='stop' else 'started'
    stable = 0
    def state():
        raw = api(path+'info')['state']
        return raw if raw in ('started','stopped','starting','stopping','error','unknown') else 'other'
    initial = state()
    if initial=='error' and action=='stop':
        raise Failure('STOP stan error – sprawdź log dodatku')
    transition = 'stopping' if action=='stop' else 'starting'
    if action=='restart' or initial not in (target,transition):
        try:
            api(path+action,{})
        except (requests.Timeout,requests.ConnectionError):
            if action=='restart':
                return 'NIEPOTWIERDZONE restart – brak odpowiedzi'
    def check():
        nonlocal stable
        try:
            current = state()
        except Exception:
            stable = 0
            raise
        if current=='error':
            raise Failure('DODATEK stan error – sprawdź log dodatku')
        stable = stable+1 if current==target else 0
        return True if stable>=2 else 'cel '+target+' stan '+current
    return poll(check,30,2,stop)


def script(ha,key,stop):
    args = dict(domain='script',item_id=key)
    def traces():
        return {r['run_id']:r for r in registry.command('trace/list',**args)}
    try:
        old = set(traces())
    except Exception:
        old = None
    entity = 'script.'+key
    response = ha('services/script/turn_on',dict(entity_id=entity))
    if old is None:
        return 'WYSŁANO – brak trace/list'
    contexts = {x.get('context',{}).get('id') for x in response if isinstance(x,dict)
                and x.get('entity_id')==entity} - {None}
    def check():
        rows = traces()
        new = set(rows)-old
        if len(new)>1:
            raise Failure('WIELE WYKONAŃ SKRYPTU')
        if not new:
            return 'BRAK NOWEGO ŚLADU'
        run = new.pop()
        if rows[run]['state']!='stopped':
            return 'SKRYPT W TOKU'
        detail = registry.command('trace/get',run_id=run,**args)
        if detail.get('run_id')!=run or detail.get('state')!='stopped':
            return 'ŚLAD NIESPÓJNY'
        if 'error' in detail or detail.get('script_execution')!='finished':
            raise Failure('SKRYPT – błąd lub przerwanie')
        ctx = detail.get('context') or {}
        if contexts and not contexts.intersection([ctx.get('id'),ctx.get('parent_id')]):
            raise Failure('SKRYPT – inny kontekst')
        return True if ha('states/'+entity)['state']=='off' else 'SKRYPT AKTYWNY'
    return poll(check,60,2,stop)


def entries():
    return {r['entry_id']:r for r in registry.command('config_entries/get')}


def entities(key):
    return {x['entity_id'] for x in registry.command('config/entity_registry/list')
            if x.get('config_entry_id')==key and not x.get('disabled_by')}


def loaded(core,key,stop,expected=()):
    def check():
        entry = entries().get(key)
        if not entry or entry.get('state')!='loaded':
            return 'WPIS NIEZAŁADOWANY'
        ids = entities(key)
        if not set(expected)<=ids:
            return 'BRAKUJE ENCJI'
        if ids:
            states = {x['entity_id']:x['state'] for x in core.ha('states')}
            missing = sum(states.get(i) in (None,'unavailable','unknown') for i in ids)
            if missing:
                return 'ENCJE NIEDOSTĘPNE '+str(missing)
        return True
    return poll(check,12,3,stop)
