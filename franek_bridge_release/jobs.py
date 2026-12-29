"""One serial worker with explicit work boundaries, durable progress and no replay."""
import json
import re
import secrets
import threading
import time
from queue import Queue
import admin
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
            self.queue.put_nowait((self.generation,ticket,action,group,ops,time.monotonic()))
        return 'W KOLEJCE '+ticket

    def record(self,state,stage,final=False):
        state.update(stage=stage,utc=self.core.now())
        self.core.save(self.progress,state)
        if final:
            file = admin.DATA/'results.json'
            rows = json.loads(file.read_text()) if file.exists() else []
            self.core.save(file,([dict(state)]+rows)[:100])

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
        phase = 'SESJA'
        involved = False
        try:
            self.guard()
            require(generation==self.generation and time.monotonic()-queued<3600)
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
                phase = 'OPERACJA '+str(state['done']+1)+' '+e.split(':')[0][:32]
                self.record(state,phase)
                if e in ('host_reboot','restart_core','bridge_update'):
                    self.work['restart'] = e
                    self.persist()
                result = admin.perform(e,v,self.core)
                if e in ('restart_core','host_reboot','bridge_update'):
                    # Do not back up a machine in the middle of rebooting.
                    self.work['interrupted'] = True
                    self.persist()
                    self.record(state,'RESTART - SPRAWDŹ STAN I WZNÓW',True)
                    return
                state['outcomes'].append(result[:180])
                require('NIEPOTWIERDZONE' not in result.upper())
                state['done'] += 1
                if result.startswith(('ZLECONO','WYSŁANO','SERWIS')):
                    self.work['unverified'] = True
                self.work['count'] += 1
                self.persist()
            stage = 'SESJA OTWARTA'
            if action in ('end','single'):
                self.guard()
                phase = 'KONTROLA HA'
                self.record(state,phase)
                require(self.core.ha('config/core/check_config',{})['result']=='valid')
                self.core.snapshot()
                phase = 'KOPIA PO'
                self.record(state,phase)
                state['after'] = admin.backup(self.core.h)
                unverified = self.work.get('unverified')
                self.work = {}
                self.persist()
                stage = 'ZAKOŃCZONO'
                if unverified:
                    stage += ' - SPRAWDŹ EFEKT'
            self.record(state,stage,True)
        except Exception as exc:
            with self.mutex:
                if generation==self.generation:
                    self.generation += 1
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
            return json.dumps(rows[:10],ensure_ascii=False)
        if ticket=='current':
            return json.dumps(dict(work=dict(self.work),queued=self.queue.qsize(),
                last=json.loads(self.progress.read_text()) if self.progress.exists() else {}),ensure_ascii=False)
        require(re.fullmatch('[a-f0-9]{16}',ticket))
        for row in json.loads(path.read_text()) if path.exists() else []:
            if row['ticket']==ticket:
                return json.dumps(row,ensure_ascii=False)
        return 'BRAK WYNIKU'
