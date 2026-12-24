#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ildis.py - Disassemble ham C# cua client (libil2cpp.so ARM64) kem chu thich:
chuoi literal (ScriptString), ham duoc goi (BL), metadata (kieu/phuong thuc) qua ADRP+LDR.

Dung:  python -X utf8 ildis.py <ten ham regex> [--so libil2cpp.so] [--dump E:/htmt_dump/Dumper] [--brief]
  vd:  python -X utf8 ildis.py "HttpEventLoader\\$\\$GetUrlListEvents"
--brief: chi in dong co chu thich (chuoi / call / so nguyen nho).
"""
import argparse, bisect, json, os, re, struct
import capstone

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('name')
LOCAL_SO = os.path.normpath(os.path.join(HERE, r'..\..\apk_extract\lib\arm64-v8a\libil2cpp.so'))
ap.add_argument('--so', default=LOCAL_SO)
ap.add_argument('--dump', default='E:/htmt_dump/Dumper')
ap.add_argument('--brief', action='store_true')
ap.add_argument('--max', type=int, default=20)
ap.add_argument('--xref', action='store_true', help='name = regex chuoi literal; liet ke ham dung chuoi do')
a = ap.parse_args()

sj = json.load(open(os.path.join(a.dump, 'script.json'), encoding='utf-8'))
meths = sorted((m['Address'], m['Name']) for m in sj['ScriptMethod'])
maddr = [x[0] for x in meths]
mname = dict(meths)
strs = {s['Address']: s['Value'] for s in sj['ScriptString']}
meta = {x['Address']: x['Name'] for x in sj.get('ScriptMetadataMethod', [])}
for x in sj.get('ScriptMetadata', []):
    meta.setdefault(x['Address'], x['Name'])

so = open(a.so, 'rb').read()
phoff = struct.unpack_from('<Q', so, 0x20)[0]; phn = struct.unpack_from('<H', so, 0x38)[0]
phe = struct.unpack_from('<H', so, 0x36)[0]
segs = []
for k in range(phn):
    o = phoff + k * phe
    if struct.unpack_from('<I', so, o)[0] == 1:
        p_off, p_va, _, p_fsz, _ = struct.unpack_from('<QQQQQ', so, o + 8)
        segs.append((p_va, p_off, p_fsz))
def v2o(va):
    for va0, off, fsz in segs:
        if va0 <= va < va0 + fsz:
            return off + va - va0

# relocation R_AARCH64_RELATIVE: slot -> gia tri
relmap = {}
shoff = struct.unpack_from('<Q', so, 0x28)[0]; shn = struct.unpack_from('<H', so, 0x3c)[0]
she = struct.unpack_from('<H', so, 0x3a)[0]
for i in range(shn):
    o = shoff + i * she
    if struct.unpack_from('<I', so, o + 4)[0] == 4:
        off = struct.unpack_from('<Q', so, o + 24)[0]; size = struct.unpack_from('<Q', so, o + 32)[0]
        for j in range(size // 24):
            r_off, r_info, r_add = struct.unpack_from('<QQq', so, off + j * 24)
            if (r_info & 0xffffffff) == 1027:
                relmap[r_off] = r_add

md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)

if a.xref:
    rxs = re.compile(a.name)
    want = {ad for ad, v in strs.items() if rxs.search(v)} | {ad for ad, v in meta.items() if rxs.search(v)}
    slots = {sl for sl, v in relmap.items() if v in want} | want
    print('# khop:', [strs.get(x) or meta.get(x) for x in want][:20])
    lo, hi = meths[0][0], meths[-1][0]
    base = v2o(lo); words = struct.unpack_from('<%dI' % ((hi - lo) // 4), so, base)
    found = {}
    for k, w in enumerate(words):
        if (w & 0x9f000000) != 0x90000000:      # ADRP
            continue
        rd = w & 31
        immlo = (w >> 29) & 3; immhi = (w >> 5) & 0x7ffff
        imm = ((immhi << 2) | immlo) << 12
        if imm & (1 << 32): imm -= 1 << 33
        pc = lo + 4 * k
        pg = (pc & ~0xfff) + imm
        for j in range(1, 10):
            if k + j >= len(words): break
            w2 = words[k + j]
            if (w2 & 0xffc00000) == 0xf9400000 and ((w2 >> 5) & 31) == rd:   # LDR Xt,[Xn,#imm]
                tgt = pg + ((w2 >> 10) & 0xfff) * 8
                if tgt in slots:
                    i = bisect.bisect_right(maddr, pc + 4 * j) - 1
                    t3 = relmap.get(tgt, tgt); found.setdefault(meths[i][1], set()).add(strs.get(t3) or meta.get(t3, '?'))
                break
    for n, v in sorted(found.items()):
        print(n, sorted(v))
    raise SystemExit
rx = re.compile(a.name)
hits = [(ad, n) for ad, n in meths if rx.search(n)]
print(f'# {len(hits)} ham khop')
for ad, n in hits[:a.max]:
    i = bisect.bisect_right(maddr, ad)
    end = maddr[i] if i < len(maddr) else ad + 0x400
    code = so[v2o(ad):v2o(ad) + (end - ad)]
    print(f'\n===== {n} @ {ad:#x} ({end - ad} bytes)')
    page = {}
    for ins in md.disasm(code, ad):
        note = ''
        ops = ins.op_str
        if ins.mnemonic == 'adrp':
            r, imm = ops.split(', ')
            page[r] = int(imm.replace('#', ''), 16)
        elif ins.mnemonic in ('ldr', 'add') and '#' in ops:
            m = re.match(r'(\w+), \[?(\w+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\]?', ops)
            if m and m.group(2) in page:
                tgt = page[m.group(2)] + int(m.group(3) or '0', 0)
                for t2 in (tgt, relmap.get(tgt)):
                    if t2 in strs: note = 'STR ' + repr(strs[t2][:100]); break
                    if t2 in meta: note = 'META ' + meta[t2]; break
                    if t2 in mname: note = 'PTR ' + mname[t2]; break
        elif ins.mnemonic == 'bl' or ins.mnemonic == 'b':
            try:
                t = int(ops.replace('#', ''), 16)
                if t in mname: note = 'CALL ' + mname[t]
            except ValueError:
                pass
        elif ins.mnemonic in ('mov', 'movz', 'cmp', 'movn') and '#' in ops:
            note = ''
            if a.brief:
                note = 'IMM'
        if ins.mnemonic not in ('adrp', 'str', 'stp', 'strb', 'strh', 'cmp', 'cmn', 'tst', 'tbnz', 'tbz',
                                'cbz', 'cbnz', 'b', 'bl', 'ret', 'br', 'blr') and not ins.mnemonic.startswith('b.'):
            page.pop(ops.split(',')[0].strip(), None)
        line = f'{ins.address:#x}: {ins.mnemonic:6} {ops}'
        if note and note != 'IMM':
            line += '    ; ' + note
        if not a.brief or note:
            print(line)
