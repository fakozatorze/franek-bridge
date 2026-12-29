"""Revision-bound, local edits. Never export the document or expand HA tags."""
from pathlib import Path
import hashlib
import json
import os
import re
import secrets
import yaml
from verify import Failure
from vault import require

ROOT = Path('/homeassistant')
NAMES = {'configuration.yaml','automations.yaml','scripts.yaml','scenes.yaml'}
ALLOWED = {'input_boolean','input_number','timer','input_datetime','input_select',
           'input_text','counter','schedule','script','automation','scene'}


def read(name):
    require(name in NAMES)
    p = ROOT/name
    require(not p.is_symlink() and p.is_file() and p.stat().st_size<=2**20)
    return p.read_bytes().decode('utf-8')


def revision(text):
    return hashlib.sha256(text.encode()).hexdigest()


def info(name):
    text = read(name)
    return dict(revision=revision(text),lines=len(text.splitlines()))


def tree(text,name):
    node = yaml.compose(text,Loader=yaml.SafeLoader)
    kind = yaml.MappingNode if name in ('configuration.yaml','scripts.yaml') else yaml.SequenceNode
    if not isinstance(node,kind):
        raise Failure('YAML – niezgodny typ dokumentu')
    if kind is yaml.MappingNode:
        keys = [k.value for k,v in node.value]
        require(len(keys)==len(set(keys)))
    return node


def changed(name,old,fields):
    node = tree(old,name)
    require(set(fields)=={'revision','key','value'})
    key,value = fields['key'],fields['value']
    require(isinstance(value,dict) and value)
    if name=='configuration.yaml':
        require(key in ALLOWED and key not in ('automation','scene'))
        require(all(re.fullmatch('fb_[a-z0-9_]+',k) for k in value))
    else:
        require(re.fullmatch('fb_[a-z0-9_]+',key))
    if isinstance(node,yaml.MappingNode):
        require(all(k.value!=key for k,v in node.value))
        part = {key:value}
    else:
        require('id' not in value)
        for item in node.value:
            require(isinstance(item,yaml.MappingNode) and all(k.value!='id' or v.value!=key for k,v in item.value))
        part = [dict(value,id=key)]
    encoded = yaml.safe_dump(part,allow_unicode=True,sort_keys=False)
    require(not re.search(r'password|token|secret|api_key|shell_command|command_line|python_script|[{][{]|[}][}]|\{%|!include',encoded,re.I))
    if node.flow_style:
        require(not node.value)
        new = old[:node.start_mark.index]+encoded+old[node.end_mark.index:]
    else:
        new = old+'\n'+encoded
    require(len(new.encode())<=2**20)
    require(len(tree(new,name).value)==len(node.value)+1)
    return new


def replace(name,old,new):
    p = ROOT/name
    tmp = ROOT/('.fb-'+secrets.token_hex(16))
    with tmp.open('xb') as f:
        try:
            os.fchmod(f.fileno(),p.stat().st_mode & 0o777)
            f.write(new.encode())
            f.flush()
            os.fsync(f.fileno())
            if read(name)!=old:
                raise Failure('KONFLIKT REWIZJI YAML')
            tmp.replace(p)
        finally:
            tmp.unlink(missing_ok=True)


def edit(name,raw,core,data):
    fields = json.loads(raw)
    old = read(name)
    if fields['revision']!=revision(old):
        raise Failure('KONFLIKT REWIZJI YAML')
    file = data/('main_'+name+'.json')
    if fields.get('undo') is True:
        previous = json.loads(file.read_text())
        require(previous['after']==revision(old))
        new = previous['before']
    else:
        new = changed(name,old,fields)
    pending = file.with_suffix('.pending')
    core.save(pending,dict(before=old,after=revision(new)))
    replace(name,old,new)
    try:
        require(core.ha('config/core/check_config',{})['result']=='valid')
        require(read(name)==new)
        pending.replace(file)
    except Exception:
        if read(name)!=new:
            raise Failure('YAML – równoległa zmiana, sprawdź plik') from None
        replace(name,new,old)
        raise Failure('YAML – walidacja lub zapis nieudany, cofnięto') from None
    return 'ZWERYFIKOWANO YAML – zapis i kontrola HA'
