"""Small independent process. No cloud commands, file edits or system reboot."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request

DATA = Path('/data')
SWITCH = Path('/config/STOP')
PULSE = DATA / 'alive'
JOB = DATA / 'progress.json'
stop = False


def stale(age, phase):
    return age > (14400 if phase in ('KOPIA', 'REALIZACJA') else 300)


def notify():
    try:
        body = json.dumps(dict(notification_id='franek_guard',
                               message='Franek Bridge wstrzymany. Sprawdź log aplikacji i aktywne automatyzacje.')).encode()
        req = Request('http://supervisor/core/api/services/persistent_notification/create',
                      data=body,headers={'Content-Type':'application/json',
                      'Authorization':'Bearer '+os.environ['SUPERVISOR_TOKEN']})
        with build_opener(ProxyHandler({})).open(req, timeout=10):
            pass
    except Exception:
        print('Brak potwierdzenia alertu HA')


def shutdown(*args):
    global stop
    stop = True


def run():
    signal.signal(signal.SIGTERM,shutdown)
    signal.signal(signal.SIGINT,shutdown)
    failures = 0
    while not stop:
        if SWITCH.exists() or failures >= 3:
            print('WSTRZYMANO. Usuń przyczynę awarii i uruchom aplikację ponownie.')
            notify()
            while not stop:
                time.sleep(1)
            break
        PULSE.touch()
        started = time.monotonic()
        child = subprocess.Popen([sys.executable,'-u',str(Path(__file__).with_name('test.py'))])
        try:
            while not stop and child.poll() is None and not SWITCH.exists():
                try:
                    phase = json.loads(JOB.read_text())['stage'] if JOB.exists() else ''
                    if stale(time.time() - PULSE.stat().st_mtime,phase):
                        break
                except (OSError,ValueError,KeyError):
                    break
                time.sleep(1)
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
        failures = 1 if time.monotonic()-started > 1800 else failures+1
        for _ in range(2**failures):
            if stop or SWITCH.exists():
                break
            time.sleep(1)


if __name__ == '__main__':
    run()
