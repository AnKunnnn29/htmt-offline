#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dong goi lai APK: thay global-metadata.dat bang ban da patch, bo chu ky cu (META-INF).
Giu nguyen kieu nen va thu tu cua moi entry khac. KHONG can zipalign vi native lib trong
APK goc von khong can chinh (duoc giai nen khi cai).

Cach dung:
    python -I repack_apk.py <apk_goc> <metadata_da_patch> <apk_out_chua_ky> [classes.dex_da_patch]
"""
import sys, zipfile, shutil, os

META_ENTRY = 'assets/bin/Data/Managed/Metadata/global-metadata.dat'
DEX_ENTRY  = 'classes.dex'

def main():
    if len(sys.argv) not in (4, 5):
        print(__doc__); sys.exit(1)
    src, meta, out = sys.argv[1], sys.argv[2], sys.argv[3]
    repl = {META_ENTRY: open(meta, 'rb').read()}
    if len(sys.argv) == 5:
        repl[DEX_ENTRY] = open(sys.argv[4], 'rb').read()
    zin = zipfile.ZipFile(src, 'r')
    with zipfile.ZipFile(out, 'w') as zout:
        for info in zin.infolist():
            name = info.filename
            if name.startswith('META-INF/') and name.rsplit('.',1)[-1].upper() in ('SF','RSA','DSA','EC','MF'):
                continue  # bo chu ky cu
            data = repl.get(name) if name in repl else zin.read(name)
            # giu nguyen kieu nen va cac thuoc tinh entry
            ni = zipfile.ZipInfo(name, date_time=info.date_time)
            ni.compress_type = info.compress_type
            ni.external_attr = info.external_attr
            ni.internal_attr = info.internal_attr
            ni.create_system = info.create_system
            zout.writestr(ni, data)
    zin.close()
    print('Da tao APK chua ky:', out)
    print('  (da thay:', ', '.join(repl.keys()), '; da bo META-INF cu)')

if __name__ == '__main__':
    main()
