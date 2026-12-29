"""One serial worker with explicit work boundaries, durable progress and no replay."""
import json
import re
import secrets
import threading
import time
from queue import Queue
import admin
import verify
from vault import require

class Worker:
    def __init__(self, core):
        self.core = core
        self.queue = Queue(8)
        self.path = admin.DATA/'work.json'
        self.progress = admin.DATA/'progress.json'
        self.mutex = threading.RLock()
        self.generation = 0
        self.busy = False
        self.work = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.waiting = admin.DATA/'waiting.json'
        self.pending = {}
        if self.waiting.exists():
            previous = json.loads(self.waiting.read_text())
            last = json.loads(self.progress.read_text()) if self.progress.exists() else {}
            done = admin.DATA/'results.json'
            known = {x['ticket'] for x in json.loads(done.read_text())} if done.exists() else set()
            for key, row in previous.items():
                if key not in known:
                    if self.work and self.work.get('group')==row['group']:
                        self.work['unverified'] = True
                        if key not in self.work.setdefault('review',[]):
                            self.work['review'].append(key)
                    if last.get('ticket')==key:
                        row.update(last)
                    self.record(row,'PRZERWANO RESTART – sprawdź stan HA',True)
            self.core.save(self.waiting,{})
        if self.work:
            self.work['interrupted'] = True
            self.persist()

    def persist(self):
        self.core.save(self.path,self.work)

    def start(self):
        threading.Thread(target=self.loop,daemon=True,name='franek-worker').start()

    def loop(self):
        while True:
            item = self.queue.get()
            try:
                self.busy = True
                self.handle(item)
            except Exception as exc:
                print('AWARIA KOLEJKI',self.core.err(exc))
                self.alert('AWARIA KOLEJKI')
                (admin.CONFIG/'STOP').touch()
                return
            finally:
                self.busy = False
                self.queue.task_done()

    def submit(self, cmd, payload):
        action, _, group = cmd.partition(':')
        if action == 'session':
            require(not group)
            action,group = 'single',secrets.token_hex(8)
        else:
            require(action in ('begin','apply','end','resume_work') and re.fullmatch('[a-z0-9_-]{1,36}',group))
        if action in ('end','resume_work'):
            require(payload == 'ok')
            ops = []
        else:
            ops = json.loads(payload)
            admin.validate(ops)
            require(all(e != 'backup' for e,v in ops))
        ticket = secrets.token_hex(8)
        with self.mutex:
            if self.work.get('interrupted') and action!='resume_work':
                raise verify.Failure('SESJA PRZERWANA – użyj resume_work')
            if self.queue.full():
                raise verify.Failure('KOLEJKA PEŁNA')
            active = self.work.get('group')
            for job in self.pending.values():
                if job['action']=='begin':
                    active = job['group']
                elif job['action']=='end':
                    active = None
            if (action in ('begin','single') and active) or (action not in ('begin','single') and active!=group):
                raise verify.Failure('KONFLIKT SESJI')
            row = dict(ticket=ticket,action=action,group=group,accepted=self.core.now(),
                       stage='PRZYJĘTO',total=len(ops),done=0)
            self.core.save(self.waiting,{**self.pending,ticket:row})
            self.pending[ticket] = row
            self.queue.put_nowait((self.generation,ticket,action,group,ops,time.monotonic()))
        return 'W KOLEJCE '+ticket

    def record(self,state,stage,final=False):
        state.update(stage=stage,utc=self.core.now())
        state['percent'] = (100 if final and stage.startswith(('SESJA OTWARTA','ZAKOŃCZONO'))
                            else min(99,100*state['done']//max(1,state['total'])))
        if final:
            state['ended'] = state['utc']
        self.core.save(self.progress,state)
        if final:
            file = admin.DATA/'results.json'
            rows = json.loads(file.read_text()) if file.exists() else []
            self.core.save(file,([dict(state)]+rows)[:200])
            with self.mutex:
                self.pending.pop(state['ticket'],None)
                self.core.save(self.waiting,self.pending)

    def alert(self,text):
        try:
            self.core.ha('services/persistent_notification/create',
                         dict(title='Franek Bridge',message=text,notification_id='franek_error'))
        except Exception:
            print('Brak potwierdzenia powiadomienia')

    def guard(self):
        require(not (admin.CONFIG/'STOP').exists())

    def handle(self,item):
        generation,ticket,action,group,ops,queued = item
        state = dict(ticket=ticket,group=group,done=0,total=len(ops),outcomes=[])
        state.update(started=self.core.now(),accepted=self.pending.get(ticket,{}).get('accepted'),action=action)
        phase = 'SESJA'
        involved = False
        try:
            self.guard()
            if generation!=self.generation or time.monotonic()-queued>=3600:
                raise verify.Failure('ANULOWANO – poprzedni błąd lub przekroczono czas')
            self.record(state,'ROZPOCZĘTO')
            if action in ('begin','single'):
                require(not self.work and not self.core.controls.SERVICE.exists())
                phase = 'KOPIA PRZED'
                self.record(state,phase)
                slug = admin.backup(self.core.h)
                self.work = dict(group=group,before=slug,started=self.core.now(),count=0)
                involved = True
                self.persist()
            else:
                require(self.work.get('group')==group)
                if action=='resume_work':
                    require(self.work.get('interrupted'))
                    self.core.snapshot()
                    if self.work.get('restart')=='bridge_update':
                        require(json.loads((admin.DATA/'pending.json').read_text())['target']==self.core.VERSION)
                    self.work.pop('restart',None)
                    self.work.pop('interrupted')
                    self.persist()
                require(not self.work.get('interrupted'))
                involved = True
            state['backup'] = self.work['before']
            for e,v in ops:
                self.guard()
                state['operation'] = state['done']+1
                phase = f"OPERACJA {state['operation']}/{len(ops)} "+e.split(':')[0][:32]
                if e.startswith('app:') and v in ('install','start','stop','restart','uninstall'):
                    phase += ' '+v
                self.record(state,phase)
                if e in ('host_reboot','restart_core','bridge_update'):
                    self.work.setdefault('review',[]).append(ticket)
                    self.work['unverified'] = True
                    self.work['restart'] = e
                    self.persist()
                try:
                    result = admin.perform(e,v,self.core)
                except Exception:
                    state.setdefault('verification',[]).append('NIEPOTWIERDZONE')
                    raise
                if e in ('restart_core','host_reboot','bridge_update'):
                    # Do not back up a machine in the middle of rebooting.
                    self.work['interrupted'] = True
                    self.persist()
                    self.record(state,'RESTART - SPRAWDŹ STAN I WZNÓW',True)
                    return
                state['outcomes'].append(result[:180])
                if 'NIEPOTWIERDZONE' in result.upper():
                    self.work['unverified'] = True
                    self.work.setdefault('review',[]).append(ticket)
                    state.setdefault('verification',[]).append('NIEPOTWIERDZONE')
                    raise verify.Failure('NIEPOTWIERDZONE')
                remember(self.work,e,v,result,self.core)
                grade = classify(result)
                state.setdefault('verification',[]).append(grade)
                state['done'] += 1
                if grade!='ZWERYFIKOWANO':
                    self.work['unverified'] = True
                    if ticket not in self.work.setdefault('review',[]):
                        self.work['review'].append(ticket)
                self.work['count'] += 1
                self.persist()
            stage = 'SESJA OTWARTA'
            if action in ('end','single'):
                self.guard()
                phase = 'KONTROLA HA'
                self.record(state,phase)
                require(self.core.ha('config/core/check_config',{})['result']=='valid')
                snapshot = self.core.snapshot()
                state['checks'] = final_checks(self.work,self.core,snapshot)
                state['review'] = self.work.get('review',[])[-50:]
                phase = 'KOPIA PO'
                self.record(state,phase)
                state['after'] = admin.backup(self.core.h)
                state['operations'] = self.work['count']
                unverified = self.work.get('unverified')
                self.work = {}
                self.persist()
                stage = 'ZAKOŃCZONO'
                if unverified or state['checks']['issues']:
                    stage += ' - SPRAWDŹ EFEKT'
            self.record(state,stage,True)
        except Exception as exc:
            with self.mutex:
                if generation==self.generation:
                    self.generation += 1
            if involved and phase.startswith('OPERACJA'):
                self.work['unverified'] = True
                if ticket not in self.work.setdefault('review',[]):
                    self.work['review'].append(ticket)
            if involved:
                self.work['interrupted'] = True
                self.persist()
            message = 'STOP '+phase+' '+self.core.err(exc)
            self.record(state,message,True)
            self.alert(message)

    def status(self, ticket):
        path = admin.DATA/'results.json'
        if ticket=='list':
            rows = json.loads(path.read_text()) if path.exists() else []
            return json.dumps([{k:v for k,v in x.items() if k not in ('checks','outcomes','review')} for x in rows[:10]],ensure_ascii=False)
        with self.mutex:
            pending = dict(self.pending)
        if ticket=='queue':
            last = json.loads(self.progress.read_text()) if self.progress.exists() else {}
            return json.dumps([last if x['ticket']==last.get('ticket') else x
                               for x in pending.values()],ensure_ascii=False)
        if ticket=='current':
            work = {k:v for k,v in self.work.items() if k not in ('goals','review')}
            work['review_count'] = len(self.work.get('review',[]))
            return json.dumps(dict(work=work,queued=self.queue.qsize(),
                last=json.loads(self.progress.read_text()) if self.progress.exists() else {}),ensure_ascii=False)
        require(re.fullmatch('[a-f0-9]{16}',ticket))
        for row in json.loads(path.read_text()) if path.exists() else []:
            if row['ticket']==ticket:
                return json.dumps(row,ensure_ascii=False)
        if ticket in pending:
            last = json.loads(self.progress.read_text()) if self.progress.exists() else {}
            return json.dumps(last if last.get('ticket')==ticket else pending[ticket],ensure_ascii=False)
        return 'BRAK WYNIKU'


def remember(work,e,v,result,core):
    """Last desired state per resource, never retain the request body."""
    op,_,key = e.partition(':')
    goals = work.setdefault('goals',{})
    if op in ('file','restore_file','patch_yaml'):
        goals['file:'+key] = admin.management.digest((admin.FILES/key).read_text()) if (admin.FILES/key).exists() else None
    elif op=='main_yaml':
        goals[e] = admin.main_yaml.info(key)['revision']
    elif op=='app' and v in ('install','uninstall','start','stop','restart'):
        goals[e] = v
    elif op=='update':
        goals[e] = v
    elif op=='registry' and key=='integration_reload':
        goals['entry:'+json.loads(v)['entry_id']] = 'loaded'
    elif op=='configure_entry':
        goals['entry:'+key] = 'loaded'
    elif op in ('setup','setup_flow') and result.startswith('ZWERYFIKOWANO '):
        goals['entry:'+result.split()[-1]] = 'loaded'
    elif op=='entry':
        goals[e] = 'remove' if result.startswith('USUNIĘTO') else 'loaded'
    elif op in ('create','edit','undo','delete','rule','rollback'):
        domain,name = key.split(':')
        path = 'config/'+domain+'/config/'+name
        goals['rule:'+key] = None if op=='delete' else admin.management.digest(core.ha(path))


def final_checks(work,core,snapshot):
    goals = work.get('goals',{})
    issues = []
    apps = entries = None
    for target,value in goals.items():
        op,_,key = target.partition(':')
        ok = False
        try:
            if op=='file':
                p = admin.FILES/key
                ok = not p.is_symlink() and (admin.management.digest(p.read_text()) if p.exists() else None)==value
            elif op=='main_yaml':
                ok = admin.main_yaml.info(key)['revision']==value
            elif op=='rule':
                domain,name = key.split(':')
                live = core.ha('config/'+domain+'/config/'+name,missing=True)
                ok = (None if live is None else admin.management.digest(live))==value
            elif op=='update':
                a = snapshot[key]['attributes']
                ok = a['installed_version']==value and a['in_progress'] is False
            elif op=='entry':
                if entries is None:
                    entries = verify.entries()
                ok = key not in entries if value=='remove' else entries[key]['state']=='loaded'
            elif op=='app':
                if apps is None:
                    apps = {x['slug']:x for x in admin.supervisor(core.h,'addons')['addons']}
                if value=='uninstall':
                    ok = key not in apps
                elif value=='install':
                    ok = bool(apps[key].get('version'))
                else:
                    ok = apps[key]['state']==('stopped' if value=='stop' else 'started')
        except Exception:
            pass
        if not ok:
            issues.append(target[:100])
    return dict(total=len(goals),verified=len(goals)-len(issues),issues=issues[:50])


def classify(result):
    if result.startswith(('ZLECONO','WYSŁANO','SERWIS')):
        return 'ZLECONO'
    if result.startswith(('ZWERYFIKOWANO','USUNIĘTO','PLIK OK','ZAPIS ZWERYFIKOWANY')) or result=='OK':
        return 'ZWERYFIKOWANO'
    return 'WYKONANO'
