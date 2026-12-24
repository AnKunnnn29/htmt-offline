#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
svcmap.py - Ban do tu dong cho moi service cua client HTMT (dung capstone).

C#  : moi method *$$ProcessKEvent trong libil2cpp.so (ARM64)
      - theo doi thanh ghi eventId (w1 va cac ban mov cua no)
      - switch: CMP ev,#imm + B.EQ/B.NE, va jump-table (SUB/CMP/ADRP/ADR/LDRB/ADD/BR)
      - ParsePb<T>: giai T qua slot -> relocation -> ScriptMetadataMethod
      - get_Item(index) tren List<...>, lenh goi dang chu y, chuoi literal
Lua : `serviceId == GameServices.X` / `GS.X` -> doan code + truy cap aVector/aLong/aString
      va moi sendWrapProto(GameServices.X, ...)

Dung:  python -P svcmap.py <dumper_dir> <libil2cpp.so> <textassets_dir> <out_dir>
"""
import json, os, re, struct, sys
from collections import defaultdict
import capstone

DUMP, SO, TXT, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)

# --------------------------------------------------------------------------- ten service
def load_services():
    name2id, id2names = {}, defaultdict(list)
    def add(n, v):
        if n not in name2id:
            name2id[n] = v
            if n not in id2names[v]:
                id2names[v].append(n)
    # 1) enum C# trong dump.cs (lop chua ENTER_SERVER = 100)
    lines = open(os.path.join(DUMP, 'dump.cs'), encoding='utf-8', errors='replace').read().split('\n')
    anchor = next(i for i, l in enumerate(lines) if 'public const int ENTER_SERVER = 100;' in l)
    st = anchor
    while st > 0 and not re.match(r'^(public|internal)?\s*(sealed |static |abstract )*class ', lines[st]):
        st -= 1
    en = anchor
    while en < len(lines) and lines[en] != '}':
        en += 1
    for l in lines[st:en]:
        m = re.match(r'\s*public const int ([A-Z][A-Z0-9_]*) = (-?\d+);', l)
        if m:
            add(m.group(1), int(m.group(2)))
    # 2) GameServices.lua
    for l in open(os.path.join(TXT, 'GameServices.lua'), encoding='utf-8', errors='replace'):
        m = re.match(r'\s*([A-Z][A-Z0-9_]*)\s*=\s*(-?\d+)', l)
        if m:
            add(m.group(1), int(m.group(2)))
    return name2id, id2names, lines[st].strip()

NAME2ID, ID2NAMES, ENUM_CLASS = load_services()

# --------------------------------------------------------------------------- kieu chinh thuc (Lua)
def load_lua_types():
    """Doc GameServices.getDataTypeOfService: ten service -> kieu pbdson (None = raw).
    Service khong co trong bang -> 'CommonVector' (mac dinh cua dev), >10000 -> raw."""
    src = open(os.path.join(TXT, 'GameServices.lua'), encoding='utf-8', errors='replace').read().split('\n')
    st = next(i for i, l in enumerate(src) if 'getDataTypeOfService = function' in l)
    types, pending = {}, []
    raw = set()
    for l in src[st:]:
        pending += re.findall(r'GS\.([A-Z][A-Z0-9_]*)', l)
        m = re.search(r'typeData\s*=\s*typeof\(pbdson\.(\w+)\)', l)
        if m:
            for n in pending: types.setdefault(n, m.group(1))
            pending = []
            continue
        if re.search(r'typeData\s*=\s*nil', l):
            for n in pending: types.setdefault(n, None)
            pending = []
            continue
        if re.match(r'^end\b', l):
            break
    for l in src:
        for n in re.findall(r'listServicesGetRawData:add\(\s*(?:GameServices|GS)\.([A-Z][A-Z0-9_]*)', l):
            raw.add(n)
    return types, raw

LUA_TYPES, LUA_RAW = load_lua_types()

def official_type(sid, names):
    if sid > 10000:
        return 'raw(>10000)'
    for n in names:
        if n in LUA_RAW:
            return 'raw'
    for n in names:
        if n in LUA_TYPES:
            return LUA_TYPES[n] or 'raw'
    return 'CommonVector(default)'

# --------------------------------------------------------------------------- il2cpp
sj = json.load(open(os.path.join(DUMP, 'script.json'), encoding='utf-8'))
allm = sorted(sj['ScriptMethod'], key=lambda x: x['Address'])
addrs = [x['Address'] for x in allm]
mname = {m['Address']: m['Name'] for m in sj['ScriptMethod']}
smap = {s['Address']: s['Value'] for s in sj['ScriptString']}
meta = {}
for x in sj.get('ScriptMetadataMethod', []):
    meta[x['Address']] = x['Name']
for x in sj.get('ScriptMetadata', []):
    meta.setdefault(x['Address'], x['Name'])

so = open(SO, 'rb').read()
e_phoff = struct.unpack_from('<Q', so, 0x20)[0]
e_phnum = struct.unpack_from('<H', so, 0x38)[0]
e_phe = struct.unpack_from('<H', so, 0x36)[0]
segs = []
for k in range(e_phnum):
    o = e_phoff + k * e_phe
    if struct.unpack_from('<I', so, o)[0] != 1:
        continue
    p_off, p_va, _, p_fsz, _ = struct.unpack_from('<QQQQQ', so, o + 8)
    segs.append((p_va, p_off, p_fsz))

def v2o(va):
    for va0, off, fsz in segs:
        if va0 <= va < va0 + fsz:
            return off + (va - va0)
    return None

e_shoff = struct.unpack_from('<Q', so, 0x28)[0]
e_shn = struct.unpack_from('<H', so, 0x3c)[0]
e_she = struct.unpack_from('<H', so, 0x3a)[0]
relmap = {}
for i in range(e_shn):
    o = e_shoff + i * e_she
    typ, = struct.unpack_from('<I', so, o + 4)
    off, = struct.unpack_from('<Q', so, o + 24)
    size, = struct.unpack_from('<Q', so, o + 32)
    if typ == 4:
        for j in range(size // 24):
            r_off, r_info, r_add = struct.unpack_from('<QQq', so, off + j * 24)
            if (r_info & 0xffffffff) == 1027:
                relmap[r_off] = r_add

md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
INTEREST = re.compile(r'(DbManager|Model\$\$|Parse|ShowUp|SetData|LoadData|Popup|GameContext\$\$Set|PlayerInventory|Bonus|Battle|Formation)')
REGRE = re.compile(r'^[wx](\d+)$')

def regno(tok):
    tok = tok.strip()
    m = REGRE.match(tok)
    if m:
        return int(m.group(1))
    if tok in ('wzr', 'xzr'):
        return 'zr'
    return None

def imm(tok):
    tok = tok.strip().lstrip('#')
    try:
        return int(tok, 0)
    except ValueError:
        return None

def ops(x):
    # tach toan hang top-level (khong tach trong [])
    out, depth, cur = [], 0, ''
    for ch in x.op_str:
        if ch == '[': depth += 1
        if ch == ']': depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out

def short(n):
    return n.split('$$')[-1] if '$$' in n else n

def read_table(addr, size, signed, count):
    o = v2o(addr)
    if o is None:
        return None
    fmt = {1: 'b' if signed else 'B', 2: 'h' if signed else 'H', 4: 'i' if signed else 'I'}[size]
    return [struct.unpack_from('<' + fmt, so, o + i * size)[0] for i in range(count)]

def analyze(mi):
    m = allm[mi]
    s = m['Address']
    e = addrs[mi + 1] if mi + 1 < len(addrs) else s + 0x100
    o = v2o(s)
    if o is None:
        return None
    ins = list(md.disasm(so[o:o + (e - s)], s))
    ev = {1: 0}                 # reg -> offset (reg = eventId - offset)
    val = {}                    # reg -> ('imm',v) | ('page',p) | ('addr',a) | ('slot',target) | ('meta',name) | ('tbl',addr,size,signed,idxreg)
    blocks = []                 # (addr, svc)
    items = []
    last_cmp = None             # ('ev', value) | ('range', base, n, reg)
    jt_pending = None
    for x in ins:
        mn = x.mnemonic; op = ops(x)
        try:
            if mn in ('mov', 'orr') and len(op) >= 2 and mn == 'mov':
                d, sreg = regno(op[0]), regno(op[1])
                if sreg is not None and sreg != 'zr':
                    if sreg in ev: ev[d] = ev[sreg]
                    else: ev.pop(d, None)
                    if sreg in val: val[d] = val[sreg]
                    else: val.pop(d, None)
                else:
                    v = imm(op[1])
                    ev.pop(d, None)
                    if v is not None: val[d] = ('imm', v)
                    elif sreg == 'zr': val[d] = ('imm', 0)
                    else: val.pop(d, None)
                continue
            if mn == 'movz' or (mn == 'movn'):
                d = regno(op[0]); v = imm(op[1])
                sh = 0
                if len(op) > 2 and 'lsl' in op[2]: sh = imm(op[2].split()[-1]) or 0
                ev.pop(d, None)
                if v is not None: val[d] = ('imm', (v << sh) if mn == 'movz' else ~(v << sh))
                continue
            if mn == 'movk':
                d = regno(op[0]); v = imm(op[1]); sh = 0
                if len(op) > 2 and 'lsl' in op[2]: sh = imm(op[2].split()[-1]) or 0
                if d in val and val[d][0] == 'imm' and v is not None:
                    val[d] = ('imm', (val[d][1] & ~(0xffff << sh)) | (v << sh))
                continue
            if mn == 'adrp':
                d = regno(op[0]); ev.pop(d, None); val[d] = ('page', imm(op[1])); continue
            if mn == 'adr':
                d = regno(op[0]); ev.pop(d, None); val[d] = ('addr', imm(op[1])); continue
            if mn in ('add', 'sub') and len(op) >= 3:
                d, a = regno(op[0]), regno(op[1])
                b_imm = imm(op[2]) if op[2].startswith('#') else None
                sh = 0
                if b_imm is not None and len(op) > 3 and 'lsl' in op[3]:
                    sh = imm(op[3].split()[-1]) or 0
                    b_imm <<= sh
                if b_imm is not None:
                    if a in ev:
                        ev[d] = ev[a] + (b_imm if mn == 'sub' else -b_imm); val.pop(d, None); continue
                    if a in val and val[a][0] in ('page', 'addr') and mn == 'add':
                        val[d] = ('addr', val[a][1] + b_imm); ev.pop(d, None); continue
                    ev.pop(d, None); val.pop(d, None); continue
                # add reg, reg, reg{, lsl #n}  -> dich jump table
                bb = regno(op[2])
                if mn == 'add' and jt_pending and bb == jt_pending['entry_reg']:
                    shift = 0
                    if len(op) > 3:
                        mm = re.search(r'lsl #(\d+)', op[3])
                        if mm: shift = int(mm.group(1))
                    base_val = val.get(a)
                    if base_val and base_val[0] == 'addr':
                        jt_pending['anchor'] = base_val[1]; jt_pending['shift'] = shift
                        val[d] = ('jt',)
                        continue
                ev.pop(d, None); val.pop(d, None)
                continue
            if mn == 'cmp' and len(op) >= 2:
                a = regno(op[0]); b = imm(op[1]) if op[1].startswith('#') else None
                if b is not None and len(op) > 2 and 'lsl' in op[2]:
                    b <<= imm(op[2].split()[-1]) or 0
                if b is None:
                    rb = regno(op[1])
                    if rb in val and val[rb][0] == 'imm': b = val[rb][1]
                if a in ev and b is not None:
                    if ev[a] == 0: last_cmp = ('ev', b)
                    else: last_cmp = ('range', ev[a], b, a)
                else:
                    last_cmp = None
                continue
            if mn.startswith('b.') and last_cmp:
                tgt = imm(op[0])
                cond = mn[2:]
                if last_cmp[0] == 'ev':
                    if cond == 'eq': blocks.append((tgt, last_cmp[1]))
                    elif cond == 'ne': blocks.append((x.address + 4, last_cmp[1]))
                elif last_cmp[0] == 'range' and cond in ('hi', 'gt', 'hs', 'ge'):
                    base, n, r = last_cmp[1], last_cmp[2], last_cmp[3]
                    jt_pending = {'base': base, 'n': n + 1, 'idx': r, 'default': tgt, 'entry_reg': None}
                continue
            if mn in ('ldrb', 'ldrh', 'ldrsw', 'ldr', 'ldrsb', 'ldrsh') and len(op) >= 2 and op[1].startswith('['):
                d = regno(op[0])
                inner = op[1].strip('[]!').split(',')
                rn = regno(inner[0])
                # jump table load: [xT, xIdx ...]
                if jt_pending and len(inner) >= 2 and rn in val and val[rn][0] == 'addr' and regno(inner[1]) is not None:
                    size = {'ldrb': 1, 'ldrsb': 1, 'ldrh': 2, 'ldrsh': 2, 'ldrsw': 4, 'ldr': 4}[mn]
                    jt_pending['table'] = val[rn][1]; jt_pending['size'] = size
                    jt_pending['signed'] = mn in ('ldrsw', 'ldrsb', 'ldrsh')
                    jt_pending['entry_reg'] = d
                    val[d] = ('jtentry',); ev.pop(d, None)
                    continue
                # ldr x, [xpage, #off]
                if rn in val and len(inner) <= 2:
                    off = imm(inner[1]) if len(inner) == 2 else 0
                    kind = val[rn][0]
                    if kind == 'page' and off is not None:
                        slot = val[rn][1] + off
                        tgt = relmap.get(slot)
                        if tgt is not None and tgt in meta:
                            val[d] = ('meta', meta[tgt])
                        elif tgt is not None and tgt in smap and smap[tgt]:
                            items.append((x.address, 'str', smap[tgt])); val.pop(d, None)
                        elif tgt is not None:
                            val[d] = ('slot', tgt)
                        else:
                            val.pop(d, None)
                        ev.pop(d, None)
                        continue
                    if kind == 'slot' and off in (0, None):
                        t = val[rn][1]
                        if t in meta: val[d] = ('meta', meta[t])
                        else: val.pop(d, None)
                        ev.pop(d, None); continue
                    if kind == 'meta' and off in (0, None):
                        val[d] = val[rn]; ev.pop(d, None); continue
                if d is not None:
                    val.pop(d, None); ev.pop(d, None)
                continue
            if mn == 'br' and jt_pending and jt_pending.get('table') is not None and jt_pending.get('anchor') is not None:
                ent = read_table(jt_pending['table'], jt_pending['size'], jt_pending['signed'], jt_pending['n'])
                if ent:
                    for i, en in enumerate(ent):
                        tgt = jt_pending['anchor'] + (en << jt_pending['shift'])
                        if tgt != jt_pending['default']:
                            blocks.append((tgt, jt_pending['base'] + i))
                jt_pending = None
                continue
            if mn == 'bl':
                t = imm(op[0]); tn = mname.get(t, '')
                if 'ParsePb' in tn or 'ParseProtobuff' in tn:
                    tt = 'object'
                    for rr in (1, 2, 0):
                        r = val.get(rr)
                        if r and r[0] == 'meta' and 'ParsePb' in r[1]:
                            mm = re.search(r'ParsePb<([^>]+)>', r[1]); tt = mm.group(1) if mm else r[1]; break
                    items.append((x.address, 'parse', tt))
                elif 'get_Item' in tn:
                    r = val.get(1)
                    idx = r[1] if r and r[0] == 'imm' else '?'
                    lt = re.search(r'List<([^>]+)>', tn)
                    items.append((x.address, 'idx', '%s[%s]' % (lt.group(1) if lt else '?', idx)))
                elif tn and INTEREST.search(tn):
                    items.append((x.address, 'call', ('DbManager.' if tn.startswith('DbManager') else '') + short(tn) if not tn.startswith('DbManager') else 'DbManager.' + short(tn)))
                for rr in range(0, 19):
                    val.pop(rr, None); ev.pop(rr, None)
                continue
            # lenh khac ghi vao thanh ghi dich -> xoa trang thai
            if op and regno(op[0]) is not None and mn not in ('str', 'stp', 'stur', 'strb', 'strh', 'cbz', 'cbnz', 'tbz', 'tbnz', 'b', 'ret', 'tst', 'ccmp', 'fcmp'):
                d = regno(op[0]); val.pop(d, None); ev.pop(d, None)
        except Exception:
            continue
    return {'start': s, 'end': e, 'blocks': blocks, 'items': items, 'ins': ins}

# helper il2cpp_codegen khong tro ve (throw NRE / InvalidCast / IndexOutOfRange ...):
# phat hien = BL la lenh cuoi cung cua rat nhieu method (xem ghi chu trong service_map.md)
NORETURN = {0x1e66e80, 0x1e66d4c, 0x1b6d660, 0x1e66e88, 0x1e672d0, 0x46dc480, 0x1e66cfc, 0x1e66e74, 0x1e66ea4}

class Seen(dict):
    """dict giu thu tu duyet (Python 3.7+)."""
    def add(self, a): self[a] = True

def reachable(ins_by_addr, order_idx, ins, start, stop_set, limit=4000):
    """Dia chi lenh dat duoc tu `start` theo CFG (giu thu tu duyet, uu tien nhanh roi xuong),
    dung tai khoi service khac / ret / br / helper throw."""
    seen, stack = Seen(), [start]
    while stack and len(seen) < limit:
        a = stack.pop()
        while a in ins_by_addr and a not in seen:
            if a != start and a in stop_set:
                break
            seen.add(a)
            x = ins_by_addr[a]; mn = x.mnemonic
            if mn in ('ret', 'br', 'brk'):
                break
            if mn == 'bl' and imm(x.op_str) in NORETURN:
                break
            if mn == 'b':
                t = imm(x.op_str)
                if t is not None: a = t; continue
                break
            if mn.startswith('b.') or mn in ('cbz', 'cbnz', 'tbz', 'tbnz'):
                t = imm(x.op_str.split(',')[-1])
                if t is not None: stack.append(t)
            a = a + 4
    return seen

csharp = defaultdict(list)
pke = [i for i, m in enumerate(allm) if m['Name'].endswith('$$ProcessKEvent')]
for i in pke:
    r = analyze(i)
    if not r:
        continue
    cname = allm[i]['Name'].split('$$')[0]
    starts = defaultdict(set)
    for a, sv in r['blocks']:
        if r['start'] <= a < r['end'] and sv is not None and 0 <= sv < 200000:
            starts[a].add(sv)
    if not starts:
        continue
    ins_by_addr = {x.address: x for x in r['ins']}
    stop_set = set(starts)
    items_by_addr = defaultdict(list)
    for va, kind, det in r['items']:
        items_by_addr[va].append((kind, det))
    per = defaultdict(lambda: {'parse': [], 'idx': [], 'calls': [], 'strs': []})
    for a, svs in starts.items():
        seen = reachable(ins_by_addr, None, r['ins'], a, stop_set)
        for va in seen:          # thu tu duyet: parse dau tien = kieu cua service
            for kind, det in items_by_addr.get(va, []):
                key = {'parse': 'parse', 'idx': 'idx', 'call': 'calls', 'str': 'strs'}[kind]
                for sv in svs:
                    d = per[sv]
                    if kind == 'str' and len(d['strs']) >= 8:
                        continue
                    d[key].append(det)
    for sv in set().union(*starts.values()):
        d = per.get(sv, {'parse': [], 'idx': [], 'calls': [], 'strs': []})
        csharp[sv].append({'class': cname, **{k: v[:40] for k, v in d.items()}})

# --------------------------------------------------------------------------- Lua
lua_handlers = defaultdict(list)
lua_senders = defaultdict(list)
ACCESS = re.compile(r'(aVector\s*\[[^\]]+\]|aLong\s*\[[^\]]+\]|aString\s*\[[^\]]+\]|bigVector\s*\[[^\]]+\]|data\.[A-Za-z_]\w*|\.Count\b)')
SVCREF = re.compile(r'\b(?:GameServices|GS)\.([A-Z][A-Z0-9_]*)')
files = sorted(f for f in os.listdir(TXT) if f.endswith('.lua') and '__' not in f)
for fn in files:
    try:
        lines = open(os.path.join(TXT, fn), encoding='utf-8', errors='replace').read().split('\n')
    except Exception:
        continue
    for li, line in enumerate(lines):
        if 'GameServices.' not in line and 'GS.' not in line:
            continue
        if re.search(r'send\w*\s*\(', line):
            for sv in SVCREF.findall(line):
                lua_senders[sv].append({'file': fn, 'line': li + 1, 'code': line.strip()[:220]})
            continue
        if re.search(r'==\s*(GameServices|GS)\.', line):
            svs = SVCREF.findall(line)
            j = li
            while j + 1 < len(lines) and re.search(r'\bor\s*$', lines[j].rstrip()):
                j += 1
                svs += SVCREF.findall(lines[j])
            block = []
            for lj in range(j + 1, min(j + 70, len(lines))):
                t = lines[lj]
                if re.search(r'==\s*(GameServices|GS)\.', t):
                    break
                block.append(t)
            body = '\n'.join(block)
            acc = sorted(set(a.replace(' ', '') for a in ACCESS.findall(body)))
            for sv in svs:
                lua_handlers[sv].append({'file': fn, 'line': li + 1, 'access': acc[:50],
                                         'snippet': '\n'.join(b.rstrip() for b in block[:30])})

# --------------------------------------------------------------------------- hop nhat
result = {}
for sid in sorted(set(ID2NAMES) | set(csharp)):
    names = ID2NAMES.get(sid, [])
    lh, ls = [], []
    for n in names:
        lh += lua_handlers.get(n, [])
        ls += lua_senders.get(n, [])
    result[sid] = {'names': names, 'type': official_type(sid, names),
                   'csharp': csharp.get(sid, []), 'lua_handlers': lh, 'lua_senders': ls}

json.dump({'enum_class': ENUM_CLASS, 'services': result},
          open(os.path.join(OUT, 'service_map.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

md_lines = ['# Ban do service HTMT (tu dong, svcmap.py)\n',
            '- Enum: `%s` | ten: %d | ID co handler C#: %d | co handler Lua: %d | co sender Lua: %d\n' % (
                ENUM_CLASS, len(NAME2ID), sum(1 for v in result.values() if v['csharp']),
                sum(1 for v in result.values() if v['lua_handlers']),
                sum(1 for v in result.values() if v['lua_senders']))]
for sid, v in result.items():
    if not (v['csharp'] or v['lua_handlers'] or v['lua_senders']):
        continue
    md_lines.append('\n## %d %s  —  type: %s\n' % (sid, ' / '.join(v['names']) or '???', v['type']))
    for c in v['csharp']:
        md_lines.append('- C# `%s` parse=%s idx=%s calls=%s strs=%s\n' % (
            c['class'], c['parse'] or '-', c['idx'][:16] or '-', c['calls'][:8] or '-', c['strs'][:3] or '-'))
    for h in v['lua_handlers']:
        md_lines.append('- Lua `%s:%d` access=%s\n' % (h['file'], h['line'], h['access'] or '-'))
    for s_ in v['lua_senders'][:3]:
        md_lines.append('- gui: `%s:%d` %s\n' % (s_['file'], s_['line'], s_['code']))
open(os.path.join(OUT, 'service_map.md'), 'w', encoding='utf-8').write(''.join(md_lines))
print('ten:', len(NAME2ID), '| ID:', len(result),
      '| C#:', sum(1 for v in result.values() if v['csharp']),
      '| Lua handler:', sum(1 for v in result.values() if v['lua_handlers']),
      '| Lua sender:', sum(1 for v in result.values() if v['lua_senders']),
      '| parse resolved:', sum(1 for v in result.values() for c in v['csharp'] for p in c['parse'] if p != 'object'),
      '/', sum(1 for v in result.values() for c in v['csharp'] for p in c['parse']))
