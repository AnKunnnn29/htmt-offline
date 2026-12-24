#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vá classes.dex: doi URL server game (trong code Java) sang server offline.
DEX string = [uleb128 do_dai_utf16][bytes MUTF-8][\x00]. Ghi de tai cho (new <= old),
cap nhat byte do_dai, roi tinh lai signature (SHA-1) + checksum (Adler32) trong header.

Dung: python -I patch_dex.py <classes.dex vao> <classes.dex ra> <host:port>
"""
import sys, zlib, hashlib, struct

OLD = b'https://htmt.vusagaming.uk'

def uleb_len(n):
    # tra ve so byte cua uleb128 (du cho gia tri nho <128 la 1 byte)
    out = 0
    while True:
        out += 1; n >>= 7
        if not n: return out

def main():
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(1)
    inp, outp, hostport = sys.argv[1], sys.argv[2], sys.argv[3]
    new = ('http://' + hostport).encode('ascii')
    if len(new) > len(OLD):
        print(f'! URL moi {len(new)} byte > cu {len(OLD)} byte, khong vua'); sys.exit(2)
    data = bytearray(open(inp, 'rb').read())

    i = data.find(OLD)
    if i < 0:
        print('! Khong tim thay URL trong dex'); sys.exit(3)
    # byte do_dai utf16 nam ngay truoc chuoi; voi ASCII do_dai = so ky tu
    # 26 va 20 deu la uleb 1 byte nen khong xe dich
    if uleb_len(len(OLD)) != 1 or uleb_len(len(new)) != 1:
        print('! Do dai can uleb nhieu byte - can xu ly phuc tap hon'); sys.exit(4)
    data[i-1] = len(new)                 # cap nhat do_dai utf16
    for t in range(len(OLD)):
        data[i+t] = new[t] if t < len(new) else 0
    data[i+len(new)] = 0                  # null terminator moi
    print(f'  [OK] "{OLD.decode()}" -> "{new.decode()}" tai offset {i}')

    # Tinh lai signature (SHA-1 cua data[32:]) va checksum (Adler32 cua data[12:])
    sig = hashlib.sha1(bytes(data[32:])).digest()
    data[12:32] = sig
    chk = zlib.adler32(bytes(data[12:])) & 0xffffffff
    struct.pack_into('<I', data, 8, chk)
    print(f'  signature + checksum da cap nhat (checksum={chk:#010x})')

    open(outp, 'wb').write(data)
    print('Da ghi', outp)

if __name__ == '__main__':
    main()
