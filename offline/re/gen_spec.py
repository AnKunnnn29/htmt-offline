#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_spec.py - Tu service_map.json sinh svcspec.json cho server:
  sid -> {name, type, nvec, nlong, nstr, src}
  type  : kieu container client se ParsePb (bo phieu C# + Lua)
  nvec  : so aVector toi thieu (ListCommonVector) / bigVector
  nlong : do dai aLong toi thieu cho moi CommonVector
  nstr  : do dai aString toi thieu
Dung: python -I gen_spec.py <service_map.json> <out svcspec.json>
"""
import json, re, sys
from collections import Counter

src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src, encoding='utf-8'))['services']
NUM = re.compile(r'\[(\d+)\]')
spec = {}
for sid, v in d.items():
    sid = int(sid)
    votes = Counter()
    nvec = nlong = nstr = 0
    loop_long = loop_vec = False
    for c in v['csharp']:
        if any(it.startswith('long[?]') for it in c['idx']): loop_long = True
        if any(it.startswith('object[?]') for it in c['idx']): loop_vec = True
        # phieu: kieu parse dau tien cua lop (gan diem vao nhat) nang hon
        for k, t in enumerate(c['parse']):
            if t == 'object':
                continue
            votes[t] += 2 if k == 0 else 1
        for it in c['idx']:
            m = re.match(r'(\w+)\[(\d+)\]', it)
            if not m:
                continue
            kind, i = m.group(1), int(m.group(2))
            if i > 40:
                continue
            if kind == 'object': nvec = max(nvec, i + 1)
            elif kind == 'long': nlong = max(nlong, i + 1)
            elif kind == 'string': nstr = max(nstr, i + 1)
    lua_t = v['type']
    if v['lua_handlers']:
        if lua_t.startswith('CommonVector(default)'):
            votes['CommonVector'] += 1
        elif not lua_t.startswith('raw'):
            votes[lua_t] += 3
        for h in v['lua_handlers']:
            for a in h['access']:
                for i in NUM.findall(a):
                    i = int(i)
                    if i > 40:
                        continue
                    if a.startswith('aVector') or a.startswith('bigVector'): nvec = max(nvec, i + 1)
                    elif a.startswith('aLong'): nlong = max(nlong, i + 1)
                    elif a.startswith('aString'): nstr = max(nstr, i + 1)
                if 'aVector' in a and 'ListCommonVector' not in votes:
                    votes['ListCommonVector'] += 1
    if not votes:
        t = 'CommonVector' if lua_t.startswith('CommonVector') else (lua_t if not lua_t.startswith('raw') else 'raw')
        srcv = 'lua-default'
    else:
        t = votes.most_common(1)[0][0]
        srcv = 'vote:' + ','.join('%s=%d' % kv for kv in votes.most_common())
    # danh sach doc theo vong lap (index bien) -> de rong, dem 0 se lech buoc (stride) va crash
    if loop_long: nlong = 0
    if loop_vec: nvec = 0
    spec[sid] = {'loop_long': loop_long, 'loop_vec': loop_vec, 'name': (v['names'] or ['???'])[0], 'names': v['names'], 'type': t,
                 'nvec': nvec, 'nlong': nlong, 'nstr': nstr, 'src': srcv,
                 'cs': sorted({c['class'] for c in v['csharp']}),
                 'lua': sorted({h['file'] for h in v['lua_handlers']})}
json.dump(spec, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('spec:', len(spec), Counter(s['type'] for s in spec.values()).most_common())
