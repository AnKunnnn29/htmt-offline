# Va sap xep "theo luc chien" (CollectionHeroHelper.SortListHeroesByPower): tuong trong doi hinh Vuot ai
# (SettingManager.GetFormationCampaign) len dau, con lai theo luc chien giam dan.
#
# SortListHeroesByPower @0x206e300 (viet lai): lay doi hinh 1 lan / lan sap xep, tao Comparison<HeroModel>
#   MOI voi target = doi hinh (khong co doi hinh -> target = <>c.<>9 nhu goc), method = b__0_0, roi List.Sort.
# <>c.b__0_0 @0x20715d4: chi con lenh nhay sang CAVE.
# CAVE = PanelFormationTest.GetHeroesFormation @0x2236f54 (1200 byte, chi man test cua dev dung):
#   so sanh key = GetPower(h) + (doi hinh.GetIndexTeam(h.m_HeroId) >= 0 ? 2^50 : 0), giam dan
#   (giu quy uoc goc: k1 > k2 -> -1, k1 < k2 -> 1, bang -> 0).
import sys, keystone, capstone, so_util

src, dst = sys.argv[1], sys.argv[2]
so, segs, rel = so_util.load(src)

SORT, SORT_END = 0x206e300, 0x206e3f8
CMP, CMP_END = 0x20715d4, 0x207164c
CAVE, CAVE_END = 0x2236f54, 0x2236f54 + 1200

GET_POWER = 0x207164c
GET_INDEX_TEAM = 0x2112848
GET_FORM_CAMPAIGN = 0x22ec1f0
INIT_META = 0x1e66c28
CLASS_INIT = 0x1e66d5c
NEW_OBJ = 0x1e66e70
THROW_NRE = 0x1e66e80
CMP_CTOR = 0x2d4ba84          # System.Comparison<object>..ctor
LIST_SORT = 0x3264e0c         # List<object>.Sort(Comparison)
FLAG_PAGE, FLAG_OFF = 0x4c7d000, 0x902
G = 0x493a000                 # GOT page: 0x790 <>c_TypeInfo, 0x798 Comparison_TypeInfo, 0x7a0 Sort MI, 0x7a8 b__0_0 MI

def expect(addr, hexbytes):
    off = so_util.v2o(segs, addr)
    got = so[off:off + len(hexbytes) // 2].hex()
    assert got == hexbytes, (hex(addr), got, hexbytes)

def first_ins(addr):
    off = so_util.v2o(segs, addr)
    i = next(capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM).disasm(so[off:off + 4], addr))
    return f'{i.mnemonic} {i.op_str}'
# chi va tren ban goc / ban da va tran (chua va sap xep)
assert first_ins(SORT) == 'str x30, [sp, #-0x30]!', first_ins(SORT)
assert first_ins(CMP) == 'stp x30, x21, [sp, #-0x20]!', first_ins(CMP)
assert first_ins(CAVE).startswith(('stp', 'str', 'sub')), first_ins(CAVE)

sort_asm = f"""
    stp x30, x21, [sp, #-0x20]!
    stp x20, x19, [sp, #0x10]
    mov x19, x0
    adrp x20, #{FLAG_PAGE:#x}
    ldrb w8, [x20, #{FLAG_OFF:#x}]
    tbnz w8, #0, l_inited
    adrp x0, #{G:#x}
    ldr x0, [x0, #0x798]
    bl #{INIT_META:#x}
    adrp x0, #{G:#x}
    ldr x0, [x0, #0x7a0]
    bl #{INIT_META:#x}
    adrp x0, #{G:#x}
    ldr x0, [x0, #0x7a8]
    bl #{INIT_META:#x}
    adrp x0, #{G:#x}
    ldr x0, [x0, #0x790]
    bl #{INIT_META:#x}
    mov w8, #1
    strb w8, [x20, #{FLAG_OFF:#x}]
l_inited:
    adrp x8, #{G:#x}
    ldr x8, [x8, #0x790]
    ldr x0, [x8]
    ldr w8, [x0, #0xe0]
    cbnz w8, l_cls
    bl #{CLASS_INIT:#x}
    adrp x8, #{G:#x}
    ldr x8, [x8, #0x790]
    ldr x0, [x8]
l_cls:
    ldr x8, [x0, #0xb8]
    ldr x21, [x8]
    cbz x19, l_fail
    mov x0, xzr
    bl #{GET_FORM_CAMPAIGN:#x}
    cbz x0, l_target
    mov x21, x0
l_target:
    adrp x9, #{G:#x}
    ldr x9, [x9, #0x798]
    ldr x0, [x9]
    bl #{NEW_OBJ:#x}
    mov x20, x0
    adrp x8, #{G:#x}
    ldr x8, [x8, #0x7a8]
    ldr x2, [x8]
    mov x1, x21
    mov x3, xzr
    bl #{CMP_CTOR:#x}
    adrp x8, #{G:#x}
    ldr x8, [x8, #0x7a0]
    mov x0, x19
    mov x1, x20
    ldr x2, [x8]
    ldp x20, x19, [sp, #0x10]
    ldp x30, x21, [sp], #0x20
    b #{LIST_SORT:#x}
l_fail:
    bl #{THROW_NRE:#x}
"""

cmp_asm = f"""
    b #{CAVE:#x}
"""

cave_asm = f"""
    stp x30, x21, [sp, #-0x30]!
    stp x20, x19, [sp, #0x10]
    str x22, [sp, #0x20]
    mov x22, x0
    mov x20, x1
    mov x19, x2
    cbz x20, c_fail
    cbz x19, c_fail
    ldr x8, [x22]
    adrp x9, #{G:#x}
    ldr x9, [x9, #0x790]
    ldr x9, [x9]
    cmp x8, x9
    csel x22, xzr, x22, eq
    mov x0, x20
    bl c_key
    mov x21, x0
    mov x0, x19
    bl c_key
    cmp x21, x0
    mov w8, #-1
    cset w9, lt
    csel w0, w8, w9, gt
    ldr x22, [sp, #0x20]
    ldp x20, x19, [sp, #0x10]
    ldp x30, x21, [sp], #0x30
    ret
c_fail:
    bl #{THROW_NRE:#x}
c_key:
    stp x30, x23, [sp, #-0x20]!
    str x24, [sp, #0x10]
    mov x23, x0
    mov w1, #1
    bl #{GET_POWER:#x}
    mov x24, x0
    cbz x22, c_kend
    ldr x8, [x22, #0x20]
    cbz x8, c_kend
    ldr x1, [x23, #0x38]
    mov x0, x22
    mov x2, xzr
    bl #{GET_INDEX_TEAM:#x}
    tbnz w0, #31, c_kend
    movz x9, #0x4, lsl #48
    add x24, x24, x9
c_kend:
    mov x0, x24
    ldr x24, [sp, #0x10]
    ldp x30, x23, [sp], #0x20
    ret
"""

ks = keystone.Ks(keystone.KS_ARCH_ARM64, keystone.KS_MODE_LITTLE_ENDIAN)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
NOP = b'\x1f\x20\x03\xd5'
out = bytearray(so)
for name, start, end, asm in (('sort', SORT, SORT_END, sort_asm), ('cmp', CMP, CMP_END, cmp_asm),
                              ('cave', CAVE, CAVE_END, cave_asm)):
    enc, _ = ks.asm(asm, start)
    code = bytes(enc)
    size = end - start
    assert len(code) <= size, (name, len(code), size)
    code += NOP * ((size - len(code)) // 4)
    off = so_util.v2o(segs, start)
    out[off:off + size] = code
    print(f'== {name} @ {start:#x}: {len(enc) // 4}/{size // 4} lenh')
    for i in md.disasm(bytes(enc), start):
        print(f'  {i.address:#x}: {i.mnemonic} {i.op_str}')
open(dst, 'wb').write(out)
print('ok', dst)
