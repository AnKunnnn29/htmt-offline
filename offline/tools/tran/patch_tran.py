# Va DbManager.addEffectToArtifact: doc them "hero_avatar" -> PointModel.hero_avatar (0x18)
# de PointModel.getPointDesc in "LBL_ACTIVE_POINT: <ten tuong>" cho dong TRAN cua bao vat.
import sys, keystone, capstone, so_util
src, dst = sys.argv[1], sys.argv[2]
so, segs, rel = so_util.load(src)
START, END, FAIL = 0x22b3868, 0x22b3974, 0x22b3b84
GOT_HA = 0x494bed8
assert rel[GOT_HA] == 0x4abbc28 and rel[0x4935ba0] == 0x4abae50 and rel[0x4935ba8] == 0x4ab8ff8
def field(got_page, got_off, out_off):
    return f"""
    adrp x9, {got_page:#x}
    ldr x9, [x9, #{got_off:#x}]
    ldr x1, [x9]
    mov x0, x25
    ldr x8, [x0]
    ldp x9, x2, [x8, #0x1a8]
    blr x9
    cbz x0, {FAIL:#x}
    ldr x8, [x0]
    ldr x9, [x8, #0x258]
    ldr x1, [x8, #0x260]
    blr x9
    str w0, [x24, #{out_off:#x}]"""
asm = f"""
    ldr x8, [x22]
    mov x0, x22
    mov w1, w23
    ldp x9, x2, [x8, #0x188]
    blr x9
    cbz x0, {FAIL:#x}
    mov x25, x0
    adrp x0, {GOT_HA & ~0xfff:#x}
    ldr x0, [x0, #{GOT_HA & 0xfff:#x}]
    bl 0x1e66c28
""" + field(0x4935000, 0xba8, 0x10) + field(0x4935000, 0xba0, 0x14) + field(GOT_HA & ~0xfff, GOT_HA & 0xfff, 0x18) + f"""
    ldr x1, [x19]
    mov x0, x25
    ldr x8, [x0]
    ldp x9, x2, [x8, #0x1a8]
    blr x9
    mov x26, x0
    mov x1, xzr
    mov x2, xzr
    bl 0x21c7ed4
    tbz w0, #0, {END:#x}
    cbz x26, {FAIL:#x}
    ldr x8, [x26]
    mov x0, x26
    ldr x9, [x8, #0x258]
    ldr x1, [x8, #0x260]
    blr x9
    str w0, [x24, #0x28]
    b {END:#x}
"""
ks = keystone.Ks(keystone.KS_ARCH_ARM64, keystone.KS_MODE_LITTLE_ENDIAN)
lines = [l.strip() for l in asm.strip().splitlines() if l.strip()]
code = b''
for l in lines:                       # tung lenh de dia chi dich nhanh chinh xac
    enc, _ = ks.asm(l, START + len(code)); code += bytes(enc)
size = END - START
assert len(code) <= size, (len(code), size)
code += b'\x1f\x20\x03\xd5' * ((size - len(code)) // 4)        # nop (khong bao gio chay toi)
off = so_util.v2o(segs, START)
orig = so[off:off + size]
assert orig[:4] == bytes.fromhex('c80240f9'), orig[:4].hex()     # ldr x8, [x22]
out = bytearray(so); out[off:off + size] = code
open(dst, 'wb').write(out)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
for i in md.disasm(code, START): print(hex(i.address), i.mnemonic, i.op_str)
print('used', len([l for l in lines]), 'of', size // 4, 'instr')
