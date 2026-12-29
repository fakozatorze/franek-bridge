"""Diagnostic excerpts from fixed vocabulary only."""
import json
import re
from datetime import datetime
from vault import ROOT, require

WORDS = re.compile(r'\b(?:error|warning|critical|failed|timeout|exception|invalid|unavailable|connection|refused|reset|authentication|permission|denied|retry|quota|limit|config|setup|migration|loading|loaded|start|started|stopping|stopped|restart|install|update|backup|upload|not|found|response|service|unknown|device|entity|integration|http|400|401|403|404|409|429|500|502|503|504)\b',re.I)


def report(core,raw):
    p = json.loads(raw)
    require(set(p)<={'source','level','since','until','integration'})
    source = p['source']
    path = {'core':'core/logs','supervisor':'supervisor/logs'}.get(source)
    if not path:
        require(re.fullmatch('app:[a-z0-9_]+',source))
        path = 'addons/'+source[4:]+'/logs'
    level = p.get('level','all').upper()
    require(level in ('ALL','WARNING','ERROR','CRITICAL'))
    domain = p.get('integration')
    require(not domain or re.fullmatch('[a-z0-9_]+',domain))
    start,end = [datetime.fromisoformat(p[k]) if k in p else None for k in ('since','until')]
    require(all(x is None or x.tzinfo is None for x in (start,end)))
    with core.h.get(ROOT+path,stream=True,timeout=15,allow_redirects=False) as r:
        r.raise_for_status()
        data = r.raw.read(1024001)
    matches = []
    for line in data[:1024000].decode(errors='replace').splitlines():
        line = re.sub(r'\x1b\[[0-9;]*m','',line)
        if domain and not re.search(r'\b(?:homeassistant[.]components|custom_components)\.'+domain+r'\b',line):
            continue
        severity = re.search(r'\b(WARNING|ERROR|CRITICAL|FAILED|TIMEOUT)\b',line.upper())
        if not severity or level not in ('ALL',severity[1]):
            continue
        match = re.search(r'\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d',line)
        try:
            stamp = datetime.fromisoformat(match[0]) if match else None
        except ValueError:
            stamp = None
        if (start and (not stamp or stamp<start)) or (end and (not stamp or stamp>end)):
            continue
        matches.append([str(stamp) if stamp else None,severity[1],' '.join(WORDS.findall(line.lower())[:18])])
    return json.dumps(dict(truncated=len(data)>1024000,count=len(matches),rows=matches[-40:]))
