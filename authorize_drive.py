"""Run once on the owner's laptop. Keep generated files outside Git."""
import json
import secrets
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import AuthorizedSession

if __name__ == '__main__':
    out = Path('vault.json')
    if out.exists():
        raise FileExistsError(out)
    flow = InstalledAppFlow.from_client_secrets_file(
        'desktop.json', ['https://www.googleapis.com/auth/drive.file'])
    creds = flow.run_local_server(host='127.0.0.1', port=0, prompt='consent')
    if not creds.refresh_token:
        raise RuntimeError('Brak tokenu odświeżania')
    marker = secrets.token_hex(16)
    with AuthorizedSession(creds) as drive:
        r = drive.post('https://www.googleapis.com/drive/v3/files', timeout=30,
                       json=dict(name='Franek Backup', appProperties=dict(bridge=marker),
                                 mimeType='application/vnd.google-apps.folder'))
        r.raise_for_status()
        cfg = dict(marker=marker, folder=r.json()['id'], password=secrets.token_urlsafe(32),
                   oauth=json.loads(creds.to_json()))
    with out.open('x', encoding='utf8') as file:
        out.chmod(0o600)
        json.dump(cfg, file)
    print('Zabezpiecz vault.json i zachowaj hasło poza HA. Nie wysyłaj pliku do czatu.')
