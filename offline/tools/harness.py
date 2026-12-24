#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
harness.py - Test tu dong client HTMT tren BlueStacks qua adb.

  python harness.py login            # mo game -> GrepID -> Dang nhap -> Vao (toi Home)
  python harness.py tap X Y [wait]   # cham 1 diem roi doi
  python harness.py back [wait]
  python harness.py shot NAME        # chup man hinh -> out/NAME.png
  python harness.py errors [clear]   # tom tat exception Unity tu logcat (nhom theo loai + frame)
  python harness.py run SCRIPT       # chay kich ban: moi dong "tap x y w" / "back w" / "shot n" / "wait s" / "login"

Moi lenh ngan (< 40s) de khong vuot gioi han thoi gian cua tool goi.
"""
import os, re, subprocess, sys, time
from collections import OrderedDict

ADB = r'C:\Program Files\BlueStacks_nxt\HD-Adb.exe'
DEV = os.environ.get('HTMT_DEV', 'emulator-5554')
PKG = 'com.satquydoan.game.mobile'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
os.makedirs(OUT, exist_ok=True)

def adb(*args, timeout=30, check=False):
    r = subprocess.run([ADB, '-s', DEV] + list(args), capture_output=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(r.stderr.decode('utf-8', 'replace'))
    return r.stdout.decode('utf-8', 'replace')

def ensure_dev():
    out = subprocess.run([ADB, 'devices'], capture_output=True, timeout=15).stdout.decode()
    if DEV not in out:
        subprocess.run([ADB, 'connect', '127.0.0.1:5555'], capture_output=True, timeout=15)

def tap(x, y, wait=1.5):
    adb('shell', 'input', 'tap', str(x), str(y)); time.sleep(float(wait))

def back(wait=1.5):
    adb('shell', 'input', 'keyevent', '4'); time.sleep(float(wait))

def shot(name):
    adb('shell', 'screencap', '-p', '/sdcard/htmt_shot.png')
    dst = os.path.join(OUT, name + '.png')
    adb('pull', '/sdcard/htmt_shot.png', dst)
    print('shot ->', dst)

def login():
    adb('shell', 'am', 'force-stop', PKG); time.sleep(1)
    adb('logcat', '-c')
    adb('shell', 'monkey', '-p', PKG, '-c', 'android.intent.category.LAUNCHER', '1')
    time.sleep(14)
    tap(940, 245, 1.5)      # tab GrepID
    tap(790, 745, 6)        # Dang nhap
    tap(1140, 790, 12)      # Vao (chon server)
    print('login xong (Home?)')

EXC = re.compile(r'(\w+(?:\.\w+)*Exception|LuaException|Error)[: ](.*)')
def errors(clear=False):
    log = adb('logcat', '-d', '-t', '6000', '-v', 'brief', 'Unity:*', '*:S', timeout=60)
    groups = OrderedDict()
    lines = log.split('\n')
    i = 0
    while i < len(lines):
        l = lines[i]
        m = EXC.search(l)
        if m and ('Exception' in l or 'LuaException' in l or 'error' in l.lower()):
            frames = []
            j = i + 1
            while j < len(lines) and len(frames) < 4:
                t = lines[j].split(':', 1)[-1].strip()
                if t and not EXC.search(lines[j]):
                    if re.search(r'[A-Za-z_]+[\.:][A-Za-z_]+', t):
                        frames.append(t[:120])
                    j += 1
                else:
                    break
            key = (m.group(1), m.group(2)[:140].strip(), tuple(frames[:3]))
            groups[key] = groups.get(key, 0) + 1
            i = j
        else:
            i += 1
    svc = re.findall(r'(?:Service|service|serviceId)[^0-9]{0,12}(\d{2,5})', log)
    print('== %d nhom loi (tong %d)' % (len(groups), sum(groups.values())))
    for (k, msg, fr), n in sorted(groups.items(), key=lambda kv: -kv[1])[:40]:
        print('[%dx] %s: %s' % (n, k, msg))
        for f in fr:
            print('       ', f)
    if clear:
        adb('logcat', '-c')

def run(path):
    for raw in open(path, encoding='utf-8'):
        p = raw.split('#')[0].split()
        if not p:
            continue
        c = p[0]
        if c == 'login': login()
        elif c == 'tap': tap(p[1], p[2], p[3] if len(p) > 3 else 1.5)
        elif c == 'back': back(p[1] if len(p) > 1 else 1.5)
        elif c == 'shot': shot(p[1])
        elif c == 'wait': time.sleep(float(p[1]))
        elif c == 'errors': errors('clear' in p)

if __name__ == '__main__':
    ensure_dev()
    a = sys.argv[1:]
    cmd = a[0]
    if cmd == 'login': login()
    elif cmd == 'tap': tap(a[1], a[2], a[3] if len(a) > 3 else 1.5)
    elif cmd == 'back': back(a[1] if len(a) > 1 else 1.5)
    elif cmd == 'shot': shot(a[1])
    elif cmd == 'errors': errors(len(a) > 1 and a[1] == 'clear')
    elif cmd == 'run': run(a[1])
