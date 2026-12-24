#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Patch IL2CPP global-metadata.dat: doi dia chi server cua game sang server offline cuc bo.

Tim moi string-literal co chua 'vusagaming' va thay bang URL cuc bo (http, cleartext).
Chi ghi de tai cho (new_len <= old_len) va cap nhat truong length trong bang literal,
nen KHONG lam xe dich offset cua cac chuoi khac -> an toan.

Cach dung:
    python -I patch_metadata.py <global-metadata.dat> <out.dat> <host:port>
Vi du:
    python -I patch_metadata.py global-metadata.dat global-metadata.patched.dat 192.168.1.115:5000
"""
import sys, struct

SANITY = 0xFAB11BAF

def u32(b, o): return struct.unpack_from('<I', b, o)[0]

def main():
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(1)
    inp, outp, hostport = sys.argv[1], sys.argv[2], sys.argv[3]
    base = ('http://' + hostport).encode('ascii')          # vd http://192.168.1.115:5000

    data = bytearray(open(inp, 'rb').read())
    if u32(data, 0) != SANITY:
        print('! Khong phai global-metadata.dat (sanity sai)'); sys.exit(2)
    ver = u32(data, 4)
    strlit_off  = u32(data, 0x08)   # Il2CppStringLiteral[]  {uint32 len; uint32 dataIndex;}
    strlit_size = u32(data, 0x0C)
    strdata_off = u32(data, 0x10)   # vung byte cua cac string literal
    strdata_size= u32(data, 0x14)
    count = strlit_size // 8
    print('metadata version =', ver, '| so string literal =', count)

    patched = 0
    for i in range(count):
        e = strlit_off + i*8
        ln = u32(data, e)
        di = u32(data, e+4)
        s = bytes(data[strdata_off+di : strdata_off+di+ln])
        if b'vusagaming' not in s:
            continue
        # Dung lai duong dan / query phia sau host:
        #   https://htmt.vusagaming.uk:443          -> http://<hostport>
        #   https://htmt.vusagaming.uk/sub?os=      -> http://<hostport>/sub?os=
        #   https://htmt.vusagaming.uk              -> http://<hostport>
        try:
            txt = s.decode('ascii')
        except UnicodeDecodeError:
            continue
        # cat bo scheme://host[:port], giu phan duong dan con lai
        rest = txt
        for scheme in ('https://', 'http://'):
            if rest.startswith(scheme):
                rest = rest[len(scheme):]
                break
        slash = rest.find('/')
        tail = rest[slash:] if slash >= 0 else ''      # vd '/sub?os='
        newb = base + tail.encode('ascii')
        if len(newb) > ln:
            print(f'  [BO QUA] "{txt}" -> can {len(newb)} byte > {ln}, khong vua')
            continue
        # ghi de tai cho + pad khoang trong con lai bang \x00 (khong anh huong vi length moi ngan hon)
        for k in range(ln):
            data[strdata_off+di+k] = newb[k] if k < len(newb) else 0
        struct.pack_into('<I', data, e, len(newb))      # cap nhat length
        print(f'  [OK] "{txt}"  ->  "{newb.decode()}"  (len {ln} -> {len(newb)})')
        patched += 1

    # --- Pass 2: quet byte tho cho moi URL vusagaming con sot (vd ...:443 nam ngoai bang literal) ---
    # Ghi de tai cho, ket thuc bang \x00 (null-terminated), new_len <= old_len -> an toan.
    needle = b'https://htmt.vusagaming.uk'
    pos = 0
    while True:
        j = data.find(needle, pos)
        if j < 0: break
        # lay het chuoi URL cho den byte khong in duoc / null
        k = j
        while k < len(data) and 0x20 <= data[k] < 0x7f:
            k += 1
        old = bytes(data[j:k])
        pos = k
        # bo qua neu chinh la literal da xu ly o pass 1 (da bi doi roi se khong con 'vusagaming')
        rest = old.decode('ascii', 'ignore')
        for scheme in ('https://', 'http://'):
            if rest.startswith(scheme):
                rest = rest[len(scheme):]; break
        slash = rest.find('/')
        tail = rest[slash:] if slash >= 0 else ''
        newb = base + tail.encode('ascii')
        if len(newb) > len(old):
            print(f'  [BO QUA raw] "{old.decode(errors="replace")}" qua dai'); continue
        for t in range(len(old)):
            data[j+t] = newb[t] if t < len(newb) else 0   # pad \x00
        print(f'  [OK raw] "{old.decode(errors="replace")}" -> "{newb.decode()}" (ghi de + null)')
        patched += 1

    if patched == 0:
        print('! Khong tim thay literal nao chua vusagaming'); sys.exit(3)
    open(outp, 'wb').write(data)
    print(f'Da ghi {outp}  ({patched} literal duoc sua)')

if __name__ == '__main__':
    main()
