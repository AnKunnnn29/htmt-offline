#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Server offline cho game "Hoi Tho Mat Troi" (ban x7 / com.satquydoan.game.mobile 4.0.2).
Chi dung de 1 minh ban choi offline voi client da patch tro ve may nay.

Luong:
  GET  /sub?os=...        -> danh sach server (tro ve chinh server nay)
  GET  /pack5?os=...      -> danh sach asset hot-update (rong)
  GET/POST /loginById     -> dang nhap bang Game ID (tab "Gosu" trong man dang nhap)
  GET/POST /login         -> dang nhap username/password
  GET/POST /register      -> dang ky
  PUT  /  (body protobuf) -> server game chinh: RequestData -> ResponseData

Chay:  python server.py            (lang nghe 0.0.0.0:5000)
Dia chi/port phai khop voi cai da nhung vao APK (mac dinh 192.168.1.115:5000).

Day la KHUNG server: transport + dang nhap + log that ky. Moi service chua co handler
rieng se tra ve CommonVector rong va duoc GHI LOG ro rang de bo sung dan theo loi thuc te.
"""
import json, os, re, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# log co tieng Viet: tranh UnicodeEncodeError khi stdout la pipe/file (cp1258...)
for _st in (sys.stdout, sys.stderr):
    try: _st.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
import pbwire as pb
import gamedata as gd

HOST = os.environ.get('HTMT_HOST', '0.0.0.0')
PORT = 5000
PUBLIC_URL = os.environ.get('HTMT_PUBLIC_URL', 'http://10.0.2.2:5000')           # BlueStacks NAT: host = 10.0.2.2 (phai khop URL nhung vao APK)
STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'state')
import importlib
_MODS = ['pbwire', 'gamedata', 'econ', 'skills', 'engine', 'battle', 'shop', 'mail', 'events', 'quests', 'tower', 'arena', 'lucky', 'fusion', 'bloodspell', 'demonseal', 'germa', 'eskill', 'talent', 'equip', 'hstone', 'artifact', 'gem', 'origin', 'breath', 'badge', 'itemuse', 'skinstar', 'kiemsi', 'baovat', 'pet', 'fishing', 'game']
_mtimes = {}
import game
def reload_if_changed():
    global game
    for m in _MODS:
        mod = sys.modules.get(m)
        if not mod: continue
        t = os.path.getmtime(mod.__file__)
        if _mtimes.setdefault(m, t) != t:
            _mtimes[m] = t
            try:
                importlib.reload(mod); log('** reload', m)
            except Exception as e:
                log('!! reload loi', m, e)
    for m in _MODS:
        mm = sys.modules.get(m)
        if mm: _mtimes.setdefault(m, os.path.getmtime(mm.__file__))
    game = sys.modules['game']

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def _send(self, body, ctype='application/octet-stream', code=200):
        if isinstance(body, str): body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj):
        self._send(json.dumps(obj, ensure_ascii=False), 'application/json')

    def _params(self):
        u = urllib.parse.urlparse(self.path)
        # Ban APK co san server: tien to URL cua game = 'http://127.0.0.1:5000/x?' -> moi duong dan nam trong query
        # (ke ca ':443/eventInfoHomeScreen' - app Android khong mo duoc cong 443).
        # Game co the chen ':' / ':443' sau tien to: '/x?:/loginById', '/x?::443/eventInfoHomeScreen'.
        if u.path == '/x' and u.query[:1] in ('/', ':'):
            real = re.sub(r'^:+\d*', '', u.query)
            u = urllib.parse.urlparse(real if real.startswith('/') else '/' + real)
        q = dict(urllib.parse.parse_qsl(u.query))
        if 'Content-Length' in self.headers:
            n = int(self.headers['Content-Length'])
            raw = self.rfile.read(n) if n else b''
        else:
            raw = b''
        # body co the la form urlencoded hoac protobuf
        form = {}
        if raw and b'=' in raw and raw[:1] not in (b'\x08', b'\x0a', b'\x12'):
            try: form = dict(urllib.parse.parse_qsl(raw.decode('latin1')))
            except Exception: pass
        q.update(form)
        return u.path, q, raw

    # --- danh sach server + asset ---
    def do_GET(self):
        path, q, _ = self._params()
        log('GET', self.path)
        if path == '/sub':
            self._json({
                'servers': [{
                    'serverId': 1, 'ServerId': 1,
                    'serverName': 'Offline', 'ServerName': 'Offline',
                    'serverUrl': PUBLIC_URL + '/', 'ServerUrl': PUBLIC_URL + '/',
                    'isNew': False, 'IsNew': False, 'status': 1, 'Status': 1,
                }],
                'notices': [], 'notice': '',
                'latestVersion': '4.0.2', 'latestVersionUrl': '',
                'forceUpdate': False, 'showUpdate': False, 'status': 0,
            })
        elif path == '/eventInfoHomeScreen':
            # TwkEventsManagerHomeScene goi CUNG CONG ':443' (URL_GAME_PREFIX + ':443/...'). Khong co -> lstEventData
            # = nil -> xjson.decode(nil) loi o man Vuot ai. Tra danh sach nut su kien rong.
            try:
                reload_if_changed()
                icons = game.kiemsi.home_icons(game, q.get('userId'))
            except Exception as e:
                log('  !! eventInfoHomeScreen:', e); icons = []
            self._json({'icons': icons})
        elif path == '/pack5':
            # danh sach bundle hot-update: tra rong (game da co data.unity3d san)
            self._json({'result': [], 'bundles': [], 'list': []})
        elif path in ('/login', '/loginById', '/register', '/funtap/login'):
            self._login(q)
        elif self._event(path, q):
            pass
        else:
            self._json({'status': 0, 'result': 'ok'})

    def do_POST(self):
        path, q, _ = self._params()
        log('POST', path, {k: q[k] for k in list(q)[:6]})
        if path in ('/login', '/loginById', '/register', '/funtap/login'):
            self._login(q)
        elif self._event(path, q):
            pass
        else:
            self._json({'status': 0})

    def _event(self, path, q):
        """API su kien (HTTP JSON) - xem events.py."""
        reload_if_changed()
        res = game.events.handle_http(game, path, q)
        if res is None:
            return False
        log('  EVENT', path, '->', json.dumps(res, ensure_ascii=False)[:160])
        self._json(res)
        return True

    def _login(self, q):
        uid = q.get('id') or q.get('username') or q.get('udid') or '100001'
        try: uid = int(''.join(ch for ch in str(uid) if ch.isdigit()) or '100001')
        except Exception: uid = 100001
        player = game.load_player(uid)
        host = PUBLIC_URL.split('//', 1)[-1]            # vd 10.0.2.2:5000
        ws = 'ws://' + host + '/ws'
        # Cau truc CHUAN tu LoginScene.ProcessLoginAccount (giai ma binary).
        # servers = MANG that; moi phan tu -> ServerInfo(id,name,address,new,avatar,level,avatarFrame,avatarType,screenName,status)
        server = {
            'id': player['serverId'], 'name': 'Offline', 'address': PUBLIC_URL,
            'new': False, 'status': 1, 'lastLogin': True,
            'avatar': 0, 'avatarType': 0, 'avatarFrame': 0, 'level': 1,
            'screenName': player['name'],
        }
        # notices = CHUOI chua JSON array (client JSON.Parse lan 2). Rong = "[]".
        resp = {
            'status': 0,
            'id': uid, 'username': str(uid), 'screenName': player['name'],
            'sessionId': player['session'],
            'avatar': 0, 'avatarType': 0, 'avatarFrame': 0, 'level': 1,
            'wsEndpoint': ws,
            'apiEventRoot': PUBLIC_URL,
            # URL day du (client chi thay {serverId} {userId} {type}, khong ghep apiEventRoot)
            'apiEventListUrl': PUBLIC_URL + '/events/type/{type}/serverId/{serverId}/userId/{userId}',
            'servers': [server],
            'notices': '[]',                 # CHUOI (nested JSON)
            'notice': '',
            'topUrls': [],
            'showUpdate': False, 'forceUpdate': False,
            'latestVersion': '4.0.2', 'latestVersionUrl': '',
        }
        log(f'  LOGIN userId={uid} session={player["session"]} -> status=0, 1 server, notices="[]"')
        self._json(resp)

    # --- server game chinh (protobuf PUT) ---
    def do_PUT(self):
        path, q, raw = self._params()
        try:
            session, actions = pb.decode_request(raw)
        except Exception as e:
            log('PUT khong giai ma duoc RequestData:', e, 'len=', len(raw))
            self._send(pb.enc_response([]))
            return
        try: sess = session.decode('utf-8', 'replace')
        except Exception: sess = str(session)
        reload_if_changed()
        log(f'PUT session="{sess}" | {len(actions)} action(s)')
        # userId tu session neu co dang sess_<uid>
        uid = 100001
        if sess.startswith('sess_'):
            try: uid = int(sess[5:])
            except Exception: pass
        player = game.load_player(uid)
        out = []
        for aid, data in actions:
            rdata = game.dispatch_action(player, aid, data)
            out.append((aid, rdata))
            # action "day kem" (vd 207 cap nhat tuong sau 205) - client xu ly moi action trong response
            out += getattr(game, 'take_pushes', lambda: [])()
        self._send(pb.enc_response(out))

    def log_message(self, *a):   # tat log mac dinh cua http.server
        pass

# Client co the ban hang tram request cung luc (vd hotfix Quy Hoa An gui 750 lien tuc khi co nhieu tuong).
# Xu ly TUAN TU de khong doc file save luc luong khac dang ghi (JSONDecodeError -> client bao "Ma loi").
_LOCK = threading.RLock()
for _m in ('do_GET', 'do_POST', 'do_PUT'):
    if hasattr(H, _m):
        def _wrap(f):
            def w(self, *a, **k):
                with _LOCK:
                    return f(self, *a, **k)
            return w
        setattr(H, _m, _wrap(getattr(H, _m)))

def main():
    global PORT
    if len(sys.argv) > 1:
        PORT = int(sys.argv[1])
    log(f'== Server offline HTMT dang chay tai {HOST}:{PORT} ==')
    log(f'   URL cong khai (phai khop APK): {PUBLIC_URL}')
    log(f'   Service da biet ten: {len(game.SVC)} | state: {game.STATE_DIR}')
    ThreadingHTTPServer.request_queue_size = 1024          # chiu duoc ca tram request ban cung luc
    try:                                                   # cong phu 443 cho eventInfoHomeScreen (client ghi cung)
        srv443 = ThreadingHTTPServer((HOST, 443), H)
        threading.Thread(target=srv443.serve_forever, daemon=True).start()
        log('   Cong phu 443 (eventInfoHomeScreen) da mo')
    except OSError as e:
        log(f'   Khong mo duoc cong 443: {e}')
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()

if __name__ == '__main__':
    main()
