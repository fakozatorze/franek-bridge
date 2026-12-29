"""Owner-only Ingress review, with per-process request binding."""
import hashlib
import hmac
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
from threading import Thread
import time
from urllib.parse import parse_qs

import admin

KEY = secrets.token_bytes(32)


def token(user, proposal):
    blob = json.dumps([user, proposal], sort_keys=True).encode()
    return hmac.new(KEY, blob, hashlib.sha256).hexdigest()


def current():
    path = admin.DATA / 'proposal.json'
    if path.exists() and not (admin.CONFIG / 'approved.json').exists():
        p = json.loads(path.read_text())
        if time.time() < p['expires']:
            return p


def decide(user, sig, decision, save):
    with admin.lock:
        p = current()
        if not p or not hmac.compare_digest(token(user, p), sig):
            return False
        if decision == 'approve':
            save(admin.CONFIG / 'approved.json', p)
        elif decision == 'reject':
            (admin.DATA / 'proposal.json').unlink()
        else:
            return False
        return True


def page(user, profile=None):
    content = """<!doctype html><html lang="pl"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Franek Bridge</title><style>body{font:17px/1.5 system-ui;max-width:680px;margin:auto;
    padding:20px;color:#15304a;background:#edf4fa}pre{white-space:pre-wrap;overflow-wrap:anywhere;
    background:white;padding:16px;border-radius:12px}button{padding:14px;border:0;border-radius:10px;
    margin:4px;background:#075e61;color:white;font:inherit}button+button{background:#923426}</style>
    <h1>Franek Bridge 2.0</h1>"""
    p = current()
    if profile and profile.get('_automatic'):
        content += '<p>Automatyczne sesje • polecenia z prywatnego arkusza</p>'
    elif p:
        content += '<h2>Wniosek ' + escape(p['ticket']) + '</h2>'
        content += '<p>Sprawdź wszystkie polecenia. Zatwierdzenie uruchamia kopię i cały pakiet. Po błędzie wcześniejsze zmiany mogą pozostać.</p>'
        content += '<pre>' + escape(json.dumps(p['ops'], indent=2, ensure_ascii=True)) + '</pre>'
        content += f"""<form method="post"><input type="hidden" name="sig" value="{token(user,p)}">
        <button name="choice" value="approve">Zatwierdź i wykonaj</button>
        <button name="choice" value="reject">Odrzuć</button></form>"""
    else:
        content += '<p>Brak wniosku do zatwierdzenia.</p>'
    path = admin.DATA / 'progress.json'
    if path.exists():
        content += '<h2>Ostatnia sesja</h2><pre>' + escape(json.dumps(json.loads(path.read_text()), indent=2, ensure_ascii=False)) + '</pre>'
    if profile:
        import chat_access
        ready = (admin.CONFIG / 'vault.json').is_file()
        content += '<h2>Kopie Google Drive</h2><p>' + (
            'Plik autoryzacji jest obecny. Sprawdź wynik ostatniej kopii.' if ready else
            'Brak pliku vault.json. Zmiany administracyjne są zablokowane.') + '</p>'
        content += ('<details><summary>Obsługa w innych czatach</summary>'
                    '<p>Skopiuj poniższy tekst do instrukcji niestandardowych w ChatGPT. '
                    'Wymaga dostępu do edycji Arkuszy Google w danej rozmowie. Zachowaj tekst prywatnie.</p><pre>'
                    + escape(chat_access.instructions(profile['sheet'],profile.get('_automatic',False))) + '</pre></details>')
    return content + '<p><a href="./">Odśwież</a></p></html>'


class Review(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.serve(False)

    def do_POST(self):
        self.serve(True)

    def serve(self, post):
        user = self.headers.get('X-Remote-User-Id')
        if self.client_address[0] != '172.30.32.2' or not user or user != self.server.owner:
            return self.send_error(403)
        if self.path != '/':
            return self.send_error(404)
        if post:
            try:
                length = int(self.headers['Content-Length'])
                if not 0 < length < 256 or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                    raise ValueError()
                form = parse_qs(self.rfile.read(length).decode('ascii'), strict_parsing=True)
                if not decide(user, form['sig'][0], form['choice'][0], self.server.save):
                    raise ValueError()
            except (TypeError, ValueError, KeyError):
                return self.send_error(409)
        data = page(user, self.server.profile).encode()
        self.send_response(200)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start(profile, save):
    server = ThreadingHTTPServer(('0.0.0.0', 8099), Review)
    server.profile = profile
    server.owner = profile.get('owner_id')
    if not server.owner:
        def resolve_owner():
            import registry
            for _ in range(10):
                try:
                    owners = [x['id'] for x in registry.command('config/auth/list')
                              if x.get('is_owner') and x.get('is_active') and not x.get('system_generated')]
                    if len(owners) == 1 and owners[0]:
                        server.owner = owners[0]
                        return
                except Exception:
                    pass
                time.sleep(15)
            print('Panel wymaga owner_id w profile.json')
        Thread(target=resolve_owner,daemon=True).start()
    server.save = save
    Thread(target=server.serve_forever, daemon=True).start()
    return server
