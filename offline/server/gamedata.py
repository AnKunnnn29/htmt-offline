# -*- coding: utf-8 -*-
"""
gamedata.py - Doc du lieu tinh db_* cua client (textassets) cho server offline.

Moi bang co the co nhieu ban (db_x, db_x__29077, ...): chon ban co NHIEU dong nhat
(ban moi nhat thuong bo sung them). Dong JSON -> list[dict]; gia tri giu nguyen chuoi,
dung helper num()/jlist() de doc so / mang.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
TXT = os.environ.get('HTMT_TEXTASSETS', os.path.normpath(os.path.join(HERE, '..', '..', 'textassets')))

_cache = {}

# Hashibira Inosuke 5/6/10 sao (avatar 540): du ky nang, hinh, set VIP, cong thuc ghep - db de release 0.
EXTRA_RELEASE = {'540', '541', '542'}


def _variants(name):
    out = []
    for f in os.listdir(TXT):
        if f == name or re.fullmatch(re.escape(name) + r'__\d+', f):
            out.append(os.path.join(TXT, f))
    return out

def table(name):
    """Bang db_<name> dang list[dict] (rong neu khong doc duoc JSON)."""
    if name in _cache:
        return _cache[name]
    best = []
    for p in _variants(name):
        try:
            raw = open(p, 'rb').read()
            if raw[:3] == b'\xef\xbb\xbf':
                raw = raw[3:]
            data = json.loads(raw.decode('utf-8'))
        except Exception:
            continue
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [data])
        if isinstance(data, list) and len(data) > len(best):
            best = data
    if name == 'db_heroes':                        # tuong da lam xong nhung chua cong bo -> mo khoa offline
        for r in best:
            if str(r.get('id')) in EXTRA_RELEASE:
                r['release'] = '1'
    _cache[name] = best
    return best

_by_id = {}

def by_id(name, key='id'):
    # cache: heroes() bi goi hang nghin lan khi dung chi so cho ca doi (207 voi 300 tuong)
    k = (name, key)
    if k not in _by_id:
        _by_id[k] = {str(r.get(key)): r for r in table(name) if isinstance(r, dict)}
    return _by_id[k]

def num(v, default=0):
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except Exception:
        return default

def jlist(v):
    if isinstance(v, list):
        return v
    try:
        x = json.loads(v)
        return x if isinstance(x, list) else [x]
    except Exception:
        return []

# ---------------------------------------------------------------- tien ich theo game
def heroes():
    return by_id('db_heroes')

def released_heroes():
    return [h for h in table('db_heroes') if str(h.get('release', '1')) not in ('0', '')]

def campaign_levels():
    return table('db_vuotai')
