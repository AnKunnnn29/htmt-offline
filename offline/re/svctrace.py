#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
svctrace.py - In "pseudo-trace" cua khoi xu ly 1 service trong 1 lop ProcessKEvent.
Chi in cac lenh co nghia: BL (kem ten), literal chuoi, metadata, cmp/b.cond, mov imm vao w1.

Dung: python -P svctrace.py <dumper_dir> <libil2cpp.so> <Class> <serviceId> [maxlines]
      python -P svctrace.py <dumper_dir> <libil2cpp.so> <Class$$Method> -     (ca method)
"""
import sys, os, re
sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2], '.', os.devnull] + sys.argv[3:]
DUMP, SO = sys.argv[1], sys.argv[2]
CLS, SVC = sys.argv[5], sys.argv[6]
MAXL = int(sys.argv[7]) if len(sys.argv) > 7 else 400

# tai lai phan dung chung tu svcmap (khong chay phan xuat)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'svcmap.py'), encoding='utf-8').read()
src = src.split('# --------------------------------------------------------------------------- ten service')[0] + \
      src.split('# --------------------------------------------------------------------------- il2cpp')[1].split('csharp = defaultdict(list)')[0]
src = src.replace('DUMP, SO, TXT, OUT = sys.argv[1:5]\nos.makedirs(OUT, exist_ok=True)', 'DUMP, SO = sys.argv[1], sys.argv[2]')
exec(compile('import json, os, re, struct, sys\nfrom collections import defaultdict\nimport capstone\n' +
             '# --------------------------------------------------------------------------- il2cpp' + src, 'svcmap_core', 'exec'))

def fmt(x, val_hint):
    mn = x.mnemonic
    if mn == 'bl':
        t = imm(x.op_str)
        return 'CALL %s' % mname.get(t, hex(t))
    return '%s %s' % (mn, x.op_str)

def trace(mi, start=None, stop=None):
    r = analyze(mi)
    ins_by_addr = {x.address: x for x in r['ins']}
    if start is None:
        seen = set(ins_by_addr)
    else:
        seen = reachable(ins_by_addr, None, r['ins'], start, stop)
    items = defaultdict(list)
    for va, k, d in r['items']:
        items[va].append((k, d))
    out = []
    w1 = None
    for a in sorted(seen):
        x = ins_by_addr[a]
        mn = x.mnemonic
        note = ''
        if a in items:
            note = '   ; ' + ' '.join('%s=%s' % kd for kd in items[a])
        if mn == 'bl':
            t = imm(x.op_str); n = mname.get(t, hex(t))
            if 'il2cpp_codegen' in n or n.startswith('0x') and False:
                continue
            out.append('%x  CALL %s%s' % (a, n, note))
        elif note:
            out.append('%x  %s %s%s' % (a, mn, x.op_str, note))
        elif mn in ('cmp', 'cbz', 'cbnz', 'tbz', 'tbnz') or mn.startswith('b.'):
            out.append('%x  %s %s' % (a, mn, x.op_str))
        elif mn in ('mov', 'movz', 'orr') and re.match(r'^w[0-9]', x.op_str) and '#' in x.op_str:
            out.append('%x  %s %s' % (a, mn, x.op_str))
        elif mn in ('ldr', 'ldrb', 'ldrsw') and re.search(r'\[x(19|20|21|22|23|24|25|26|27|28|0|8), #0x[0-9a-f]+\]', x.op_str):
            out.append('%x  %s %s' % (a, mn, x.op_str))
    return out

if SVC == '-':
    mi = next(i for i, m in enumerate(allm) if m['Name'] == CLS)
    lines = trace(mi)
else:
    mi = next(i for i, m in enumerate(allm) if m['Name'] == CLS + '$$ProcessKEvent')
    r = analyze(mi)
    starts = defaultdict(set)
    for a, sv in r['blocks']:
        if r['start'] <= a < r['end']:
            starts[a].add(sv)
    tg = [a for a, s in starts.items() if int(SVC) in s]
    if not tg:
        print('khong thay service', SVC, 'trong', CLS); sys.exit(1)
    lines = []
    for a in sorted(tg):
        lines.append('==== block @%x' % a)
        lines += trace(mi, a, set(starts))
print('\n'.join(lines[:MAXL]))
if len(lines) > MAXL:
    print('... (%d dong nua)' % (len(lines) - MAXL))
