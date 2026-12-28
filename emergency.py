"""Offline recovery helper for a previously downloaded Bridge backup."""
import hashlib
import json
import sys
import tarfile
from pathlib import Path


def inspect(path):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024**2), b''):
            digest.update(chunk)
    with tarfile.open(path, 'r:') as tar:
        manifest = tar.getmember('backup.json')
        if not manifest.isfile() or manifest.size > 2**20:
            raise ValueError('Nieprawidłowy opis kopii')
        meta = json.load(tar.extractfile(manifest))
        if meta.get('type') != 'full' or 'homeassistant.tar.gz' not in tar.getnames():
            raise ValueError('Brak pełnej kopii')
    return dict(sha256=digest.hexdigest(), slug=meta.get('slug'), date=meta.get('date'))


if __name__ == '__main__':
    result = inspect(Path(sys.argv[1]))
    if result['sha256'] != sys.argv[2].lower():
        raise ValueError('Niezgodna suma SHA-256')
    print(json.dumps(result))
    print('Zgodna suma i struktura. Odtworzenie wymaga hasła i natywnego narzędzia HA.')
