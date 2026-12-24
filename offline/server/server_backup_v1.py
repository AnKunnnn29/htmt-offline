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
import json, os, sys, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pbwire as pb
import gamedata as gd

HOST = '0.0.0.0'
PORT = 5000
PUBLIC_URL = 'http://10.0.2.2:5000'           # BlueStacks NAT: host = 10.0.2.2 (phai khop URL nhung vao APK)
STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'state')
HERE = os.path.dirname(os.path.abspath(__file__))
# svcspec.json sinh tu dong (offline/re/svcmap.py + gen_spec.py): ten, kieu container, kich thuoc toi thieu
SPEC = {int(k): v for k, v in json.load(open(os.path.join(HERE, 'svcspec.json'), encoding='utf-8')).items()}
SVC = {k: v['name'] for k, v in SPEC.items()}

os.makedirs(STATE_DIR, exist_ok=True)

def svc_name(aid):
    return SVC.get(aid, '???')


def generic_response(aid):
    """Response 'an toan' theo spec: dung kieu container, du phan tu de client khong IndexOutOfRange."""
    s = SPEC.get(aid)
    if not s:
        return pb.enc_common_vector(), 'CV(unknown)'
    t = s['type']
    nl = max(s['nlong'], 0); ns = max(s['nstr'], 0)
    cv = pb.enc_common_vector(a_long=[0] * nl, a_string=[''] * ns)
    if t == 'CommonVector':
        return cv, 'CV[%d,%d]' % (nl, ns)
    if t == 'ListCommonVector':
        n = s['nvec'] if s.get('loop_vec') else max(s['nvec'], 1)
        return pb.enc_list_common_vector([cv] * n), 'LCV[%dx(%d,%d)]' % (n, nl, ns)
    if t == 'BigListCommonVector':
        lcv = pb.enc_list_common_vector([cv] * max(s['nvec'], 1))
        return pb.w_len(1, lcv), 'BLCV'
    # PbListUser / PbListBattleResult / PbListHero / ... : message rong hop le (list rong)
    return b'', t + '(empty)'

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

# ----------------------------------------------------------------------------
# Trang thai nguoi choi (luu ra file JSON de giu qua cac lan choi)
# ----------------------------------------------------------------------------
STARTER_HEROES = [38, 3, 63, 4, 8]   # Tanjiro (luyen tap), Zenitsu, Inosuke, Nezuko nho, Giyu

def new_hero(pl, hero_id, level=1, star=None):
    db = gd.heroes().get(str(hero_id), {})
    pl['next_hero_uid'] = pl.get('next_hero_uid', 1000) + 1
    return {'id': pl['next_hero_uid'], 'heroId': int(hero_id), 'level': level,
            'star': star if star is not None else gd.num(db.get('star'), 1), 'tier': 0,
            'position': 0, 'exp': 0}

def migrate_player(pl):
    """Bo sung truong moi cho file save cu (khong mat du lieu)."""
    changed = False
    if 'heroes' not in pl:
        pl['heroes'] = [new_hero(pl, h) for h in STARTER_HEROES]; changed = True
    if 'campaign' not in pl:
        pl['campaign'] = {'cur': 1, 'auto': 1, 'afk_start': int(time.time())}; changed = True
    if 'items' not in pl:
        pl['items'] = {}; changed = True
    return changed

def load_player(uid):
    p = os.path.join(STATE_DIR, f'player_{uid}.json')
    if os.path.exists(p):
        pl = json.load(open(p, encoding='utf-8'))
    else:
        pl = {
            'userId': uid, 'session': f'sess_{uid}', 'serverId': 1,
            'name': 'NguoiChoi', 'level': 1, 'vip': 15, 'gold': 999999999,
            'diamond': 999999, 'created': False,
        }
        migrate_player(pl); save_player(pl)
        return pl
    if migrate_player(pl):
        save_player(pl)
    return pl

def save_player(pl):
    json.dump(pl, open(os.path.join(STATE_DIR, f'player_{pl["userId"]}.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

# ----------------------------------------------------------------------------
# Handler cho tung service protobuf. Nhan (player, a_long, a_string) -> list[str] JSON/aString
# Tra ve: data bytes cho PbAction (thuong la CommonVector). None = CommonVector rong.
# ----------------------------------------------------------------------------
HANDLERS = {}
def handler(aid):
    def deco(fn): HANDLERS[aid] = fn; return fn
    return deco

# 100 ENTER_SERVER: client gui [username,version,os,cp,lang,udid] + aLong[serverId]
@handler(100)
def h_enter(player, a_long, a_string):
    # Response = pbdson.Login { session, user(PbUser), aHeroId[], aMsg[], aHero[] }
    player['created'] = True; save_player(player)
    # avatar/vipInfo: client doc theo index (toi index 1) -> can >=2 phan tu
    # clanInfo (CommonVector.aLong): client doc index 4 -> can >=5 phan tu
    cv_clan = pb.enc_common_vector(a_long=[0] * 8, a_string=[''] * 4)
    cv_info = pb.enc_common_vector(a_long=[0] * 8, a_string=[''] * 4)
    cv_uinfo = pb.enc_common_vector(a_long=[0] * 8, a_string=[''] * 4)
    user = pb.enc_pbuser(
        id=player['userId'], username=player['userId'], name=player['name'],
        gold=player['gold'], gem=player['diamond'], ruby=0, power=0, exp=0,
        level=player['level'],
        avatar=[1, 0, 0, 0], vipInfo=[player['vip'], 0, 0, 0],
        team=[], clanInfo=cv_clan, info=cv_info, teamPet=[], userInfo=cv_uinfo,
    )
    return pb.enc_login(session=player['session'], user=user, a_hero_id=[], a_msg=[], a_hero=[])

# 113 REQUEST_CONFIG_DATA: config = CommonVector{ aLong[chi phi/cau hinh], aString[clientConfig JSON,...] }
@handler(113)
def h_config(player, a_long, a_string):
    client_config = {
        'home_theme': '', 'refresh_home_chat': 0, 'time_hide_home_chat': 0,
        'pet_ruin_on': 0, 'tower2_unlock': 0, 'hero_mastering_on': 0, 'funny_quiz_on': 0,
        'epic_equipment_on': 0, 'hero_regression_on': 0, 'fb_fanpage': '', 'msg_invalid_iap': '',
        'config_up_void': 0, 'discord_link': '', 'bravetrial1': 0,
    }
    cc = json.dumps(client_config, ensure_ascii=False)
    # 113 = ListCommonVector { aVector: [CommonVector,...] }.
    #   Lua TwkFixMaxHeroStar: aVector[0].aLong[8] = MaxStarHeroAllow
    #   C# PanelInitData: doc aVector[1], aLong[1] (cost/slot), List<object>[10]
    main_long = [0] * 20
    main_long[8] = 15          # max star hero
    def cv(along, astr):
        return pb.enc_common_vector(a_long=along, a_string=astr)
    vectors = [cv(main_long, [cc] + ['0'] * 15)]          # aVector[0]: config chinh + client_config JSON
    for _ in range(13):                                   # them nhieu vector de khong index-crash (toi [10]+)
        vectors.append(cv([0] * 20, [cc] + ['0'] * 15))
    return pb.enc_list_common_vector(vectors)


# 200 HERO_LIST = PbListHero (PanelInitData: GetHeroModelCopy(heroId) -> ImportFromPbHero -> GetPower)
@handler(200)
def h_hero_list(player, a_long, a_string):
    return pb.enc_list_hero(player['heroes'])


# 96 REQUEST_HELP_TEXT: aString[0]=key. 'client_config' -> rong (nhu truoc, da chay on).
@handler(96)
def h_help_text(player, a_long, a_string):
    key = a_string[0] if a_string else ''
    if key == 'client_config' or not key:
        return pb.enc_common_vector()
    return pb.enc_common_vector(a_long=[0, 0, 0, 0],
                                a_string=['Hướng dẫn', 'Bản offline: chưa có nội dung hướng dẫn cho mục này.'])


# 279 MODE_PLAY (req aLong=[mode, ?]) -> HeroesFormationRule(ListCommonVector) @0x211FD6C:
#   v0.aLong[0]=countTeam, [1]=countMaxHeroInTeam ; v1..v5: luat rieng (heroes/class/faction/village/...)
#   neu aLong.Count < 2 thi client dung mac dinh -> de rong.
MULTI_TEAM_MODES = {}   # mode -> so doi (bo sung khi gap che do 3 doi)
@handler(279)
def h_mode_play(player, a_long, a_string):
    mode = a_long[0] if a_long else 0
    teams = MULTI_TEAM_MODES.get(mode, 1)
    return _lcv(([teams, 5], []), *[([], []) for _ in range(5)])


# Cac service doc danh sach theo vong lap luc khoi tao: tra RONG (chua co du lieu)
for _sid in (250, 251, 253, 360, 448):
    HANDLERS[_sid] = lambda player, a_long, a_string: pb.enc_common_vector()


def _lcv(*rows):
    """ListCommonVector tu cac hang (along, astring)."""
    vs = []
    for along, astr in rows:
        vs.append(pb.enc_common_vector(a_long=along, a_string=astr))
    return pb.enc_list_common_vector(vs)


# ---- VUOT AI (CAMPAIGN) ----
# 300 CAMPAIGN_STATUS = ListCommonVector (CampaignScene$$ProcessKEvent @0x2299804):
#   v0.aLong[1] = ai hien tai (m_curLevel @+0xd4) -> GetCampaignLevelInfo, LoadListStage(cur, aLong[3])
#   v0.aLong[2], [3] luu @+0xcc/+0xc8 ; aLong[3] = ai dang auto (khac cur -> client goi CampaignAutoLevel)
#   v0.aLong[4] >=1 -> co dong thuong ; aLong[7] = so giay AFK (moc 20s / 1800s -> hinh dong thuong)
#   phai co v1 (aVector[1]) neu khong client bo qua
@handler(300)
def h_campaign_status(player, a_long, a_string):
    c = player['campaign']
    afk = int(time.time()) - c.get('afk_start', int(time.time()))
    row0 = [0, c['cur'], 0, c['auto'], 1, 0, 0, afk, 0, 0]
    return _lcv((row0, []), ([0] * 4, []))


# 261 SV_QUEST_STATUS = CommonVector (PanelHome2Quest): aLong[0], aLong[1]. 0 = khong co quest.
@handler(261)
def h_quest_status(player, a_long, a_string):
    return pb.enc_common_vector(a_long=[0, 0], a_string=[])


# 354 CAMPAIGN_QUICK_BONUS_STATUS = ListCommonVector 4 vector (BoxFightAndCollect)
@handler(354)
def h_campaign_quick_bonus(player, a_long, a_string):
    return _lcv(*[([0] * 4, []) for _ in range(4)])


# 1001 CAMPAIGN_AUTO_FIGHT_STATUS = CommonVector: GetListValue[0..3], GetRange(4,..) -> bonus preview
@handler(1001)
def h_campaign_autofight(player, a_long, a_string):
    return pb.enc_common_vector(a_long=[0, 0, 0, 0], a_string=[])

def dispatch_action(player, aid, data):
    """Giai ma 1 PbAction request -> tra ve data bytes cho PbAction response."""
    a_long, a_string = [], []
    try:
        for fn, wt, v in pb.parse_fields(data):
            if fn == 1 and wt == 0: a_long.append(pb._signed(v))
            elif fn == 2 and wt == 2:
                try: a_string.append(v.decode('utf-8'))
                except UnicodeDecodeError: a_string.append(v.hex())
    except Exception:
        pass
    h = HANDLERS.get(aid)
    tag = svc_name(aid)
    if h:
        log(f'  -> service {aid} [{tag}] aLong={a_long} aString={a_string}  (CO handler)')
        try:
            return h(player, a_long, a_string) or pb.enc_common_vector()
        except Exception as e:
            log(f'  !! handler {aid} loi: {e}')
            return pb.enc_common_vector()
    else:
        data, desc = generic_response(aid)
        log(f'  -> service {aid} [{tag}] aLong={a_long} aString={[s[:60] for s in a_string]}  (GENERIC {desc})')
        return data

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
        elif path == '/pack5':
            # danh sach bundle hot-update: tra rong (game da co data.unity3d san)
            self._json({'result': [], 'bundles': [], 'list': []})
        elif path in ('/login', '/loginById', '/register', '/funtap/login'):
            self._login(q)
        else:
            self._json({'status': 0, 'result': 'ok'})

    def do_POST(self):
        path, q, _ = self._params()
        log('POST', path, {k: q[k] for k in list(q)[:6]})
        if path in ('/login', '/loginById', '/register', '/funtap/login'):
            self._login(q)
        else:
            self._json({'status': 0})

    def _login(self, q):
        uid = q.get('id') or q.get('username') or q.get('udid') or '100001'
        try: uid = int(''.join(ch for ch in str(uid) if ch.isdigit()) or '100001')
        except Exception: uid = 100001
        player = load_player(uid)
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
            'apiEventListUrl': PUBLIC_URL + '/events',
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
        log(f'PUT session="{sess}" | {len(actions)} action(s)')
        # userId tu session neu co dang sess_<uid>
        uid = 100001
        if sess.startswith('sess_'):
            try: uid = int(sess[5:])
            except Exception: pass
        player = load_player(uid)
        out = []
        for aid, data in actions:
            rdata = dispatch_action(player, aid, data)
            out.append((aid, rdata))
        self._send(pb.enc_response(out))

    def log_message(self, *a):   # tat log mac dinh cua http.server
        pass

def main():
    global PORT
    if len(sys.argv) > 1:
        PORT = int(sys.argv[1])
    log(f'== Server offline HTMT dang chay tai {HOST}:{PORT} ==')
    log(f'   URL cong khai (phai khop APK): {PUBLIC_URL}')
    log(f'   Service da biet ten: {len(SVC)} | state: {STATE_DIR}')
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()

if __name__ == '__main__':
    main()
