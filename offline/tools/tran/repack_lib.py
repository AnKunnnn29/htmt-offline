# Thay libil2cpp.so trong APK da ky (giu kieu nen/thu tu entry), bo chu ky cu.
import sys, zipfile
src, lib, out = sys.argv[1:4]
ENTRY = 'lib/arm64-v8a/libil2cpp.so'
data = open(lib, 'rb').read()
zin = zipfile.ZipFile(src)
with zipfile.ZipFile(out, 'w', allowZip64=True) as zout:
    for info in zin.infolist():
        n = info.filename
        if n.startswith('META-INF/') and n.rsplit('.', 1)[-1].upper() in ('SF', 'RSA', 'DSA', 'EC', 'MF'):
            continue
        d = data if n == ENTRY else zin.read(n)
        ni = zipfile.ZipInfo(n, date_time=info.date_time)
        ni.compress_type = info.compress_type; ni.external_attr = info.external_attr
        ni.internal_attr = info.internal_attr; ni.create_system = info.create_system
        zout.writestr(ni, d)
print('ok', out)
