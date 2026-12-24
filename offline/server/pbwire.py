"""Minimal protobuf wire-format decoder (no dependencies) + game envelope helpers.

RequestData  { 1: string session; 2: repeated PbAction actions }
ResponseData { 2: repeated PbAction aAction }
PbAction     { 1: int32 actionId; 2: bytes data }
"""
import os, re

def read_varint(b, i):
    r = 0; s = 0
    while True:
        if i >= len(b): raise ValueError('truncated varint')
        c = b[i]; i += 1
        r |= (c & 0x7F) << s
        if not c & 0x80: return r, i
        s += 7
        if s > 70: raise ValueError('varint too long')

def parse_fields(b):
    """Return list of (field_no, wire_type, value). Raises ValueError if not valid protobuf."""
    out = []; i = 0
    while i < len(b):
        key, i = read_varint(b, i)
        fn, wt = key >> 3, key & 7
        if fn == 0: raise ValueError('field 0')
        if wt == 0:
            v, i = read_varint(b, i)
        elif wt == 1:
            if i + 8 > len(b): raise ValueError('trunc64')
            v = int.from_bytes(b[i:i+8], 'little'); i += 8
        elif wt == 2:
            ln, i = read_varint(b, i)
            if i + ln > len(b): raise ValueError('trunc len')
            v = bytes(b[i:i+ln]); i += ln
        elif wt == 5:
            if i + 4 > len(b): raise ValueError('trunc32')
            v = int.from_bytes(b[i:i+4], 'little'); i += 4
        else:
            raise ValueError(f'wire type {wt}')
        out.append((fn, wt, v))
    return out

def _signed(v):
    return v - (1 << 64) if v >= 1 << 63 else v

def decode_generic(b, depth=0):
    """Best-effort decode into a JSON-friendly structure: {"<field>": value or [values]}."""
    try:
        fields = parse_fields(b)
    except ValueError:
        return None
    res = {}
    for fn, wt, v in fields:
        if wt == 0:
            val = _signed(v)
        elif wt == 2:
            sub = decode_generic(v, depth + 1) if depth < 12 and v else None
            txt = None
            try:
                t = v.decode('utf-8')
                if all(c.isprintable() or c in '\r\n\t' for c in t): txt = t
            except UnicodeDecodeError:
                pass
            if txt is not None and (sub is None or len(txt) > 0 and not v[:1] in (b'\x08', b'\x10', b'\x18', b'\x0a', b'\x12')):
                val = txt
            elif sub is not None:
                val = sub
            else:
                val = {'_hex': v.hex()}
        else:
            val = v
        k = str(fn)
        if k in res:
            if not isinstance(res[k], list) or not res.get('_rep_' + k):
                res[k] = [res[k]]; res['_rep_' + k] = True
            res[k].append(val)
        else:
            res[k] = val
    return {k: v for k, v in res.items() if not k.startswith('_rep_')}

def load_service_names(path):
    names = {}
    if os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            m = re.match(r'(-?\d+)\s+(\S+)', line)
            if m: names.setdefault(int(m.group(1)), []).append(m.group(2))
    return {k: '/'.join(v) for k, v in names.items()}

def decode_actions(fields, field_no):
    acts = []
    for fn, wt, v in fields:
        if fn == field_no and wt == 2:
            aid = None; data = b''
            for f2, w2, v2 in parse_fields(v):
                if f2 == 1 and w2 == 0: aid = _signed(v2)
                elif f2 == 2 and w2 == 2: data = v2
            acts.append((aid, data))
    return acts

def decode_request(body):
    f = parse_fields(body)
    session = next((v for fn, wt, v in f if fn == 1 and wt == 2), b'')
    return session, decode_actions(f, 2)

def decode_response(body):
    return decode_actions(parse_fields(body), 2)

# ---------------- ENCODER (them vao de dung cho server offline) ----------------

def w_varint(n):
    if n < 0: n += 1 << 64            # int32/int64 am -> twos complement 64-bit
    out = bytearray()
    while True:
        b = n & 0x7F; n >>= 7
        if n: out.append(b | 0x80)
        else: out.append(b); break
    return bytes(out)

def w_tag(field, wire): return w_varint((field << 3) | wire)

def w_len(field, payload):            # wiretype 2 (bytes/string/embedded)
    return w_tag(field, 2) + w_varint(len(payload)) + payload

def w_int(field, n):                  # wiretype 0 (varint)
    return w_tag(field, 0) + w_varint(n)

def enc_common_vector(a_long=None, a_string=None):
    """pbdson.CommonVector { 1: repeated int64 aLong; 2: repeated string aString }"""
    out = bytearray()
    for v in (a_long or []):
        out += w_int(1, int(v))
    for s in (a_string or []):
        out += w_len(2, s.encode('utf-8') if isinstance(s, str) else s)
    return bytes(out)

def enc_list_common_vector(vectors=None):
    """pbdson.ListCommonVector { 1: repeated CommonVector aVector }.
    `vectors` la list cac bytes CommonVector (tu enc_common_vector)."""
    out = bytearray()
    for cv in (vectors or []):
        out += w_len(1, cv)
    return bytes(out)


def w_string(field, s):
    return w_len(field, s.encode('utf-8') if isinstance(s, str) else s)

def w_msg(field, payload):
    return w_len(field, payload)

def w_rep_int(field, values):             # repeated varint khong packed
    out = bytearray()
    for v in (values or []):
        out += w_int(field, int(v))
    return bytes(out)

def enc_pbuser(id=0, username='', name='', gold=0, gem=0, ruby=0, power=0, exp=0,
               level=1, avatar=None, vipInfo=None, team=None, clanInfo=None, info=None,
               teamPet=None, facebook='', userInfo=None):
    """pbdson.PbUser (ENTER_SERVER). Int=varint (DataFormat 2), string/message=len.
    clanInfo/info/userInfo la CommonVector { aLong[], aString[] }."""
    out = bytearray()
    out += w_int(1, id)
    out += w_string(2, str(username))
    out += w_string(3, str(name))
    out += w_int(4, int(gold))
    out += w_int(5, int(gem))
    out += w_int(6, int(ruby))
    out += w_int(7, int(power))
    out += w_int(8, int(exp))
    out += w_int(9, int(level))
    out += w_rep_int(10, avatar)
    out += w_rep_int(11, vipInfo)
    for t in (team or []):
        out += w_msg(12, t)
    if clanInfo is not None:
        out += w_msg(13, clanInfo)
    if info is not None:
        out += w_msg(14, info)
    out += w_rep_int(15, teamPet)
    if facebook:
        out += w_string(16, facebook)
    if userInfo is not None:
        out += w_msg(17, userInfo)
    return bytes(out)

def enc_login(session='', user=b'', a_hero_id=None, a_msg=None, a_hero=None):
    """pbdson.Login { 1:session 2:user(PbUser) 3:aHeroId[] 4:aMsg[] 5:aHero[] }"""
    out = bytearray()
    out += w_string(1, session)
    if user:
        out += w_msg(2, user)
    out += w_rep_int(3, a_hero_id)
    for s in (a_msg or []):
        out += w_string(4, s)
    for h in (a_hero or []):
        out += w_msg(5, h)
    return bytes(out)

def w_rep_float(field, values):           # repeated float (DataFormat FixedSize) khong packed
    import struct as _st
    out = bytearray()
    for v in (values or []):
        out += w_tag(field, 5) + _st.pack('<f', float(v))
    return bytes(out)

_DBP = {}
def display_points(player, h):
    """Mang point DAY DU (>= 20 phan tu) de client ghi de chi so hien thi = db + bonus cac he
    (Bua/Da tuong, than khi, co ngu, khi thuat, huyet chu, quy hoa an, thien phu, trang bi...).
    Bonus = chi so tran dau co bonus - chi so goc cung cap/sao/pham (battle.team_from_player).
    Cac vi tri khac giu nguyen gia tri db nen khong doi."""
    pts = list(_db_points(h['heroId'], 120))
    try:
        import battle
        u = battle.team_from_player(player, [int(h['id'])])
        if not u:
            return pts
        u = u[0]
        u0 = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
        pts[0] += int(u.atk - u0.atk); pts[1] += int(u.armor - u0.armor)
        pts[2] += int(u.hp_max - u0.hp_max); pts[3] += int(u.speed - u0.speed)
        # chi so phu (bao vat/tran, bi dong khoi nguyen...): vi tri trong mang = PointModel id, cung don vi db
        for k, v in battle.extra_points(player, h).items():
            if 4 < k < len(pts):
                pts[k] += v
    except Exception:
        pass
    return pts

def _db_points(hero_key, n=19):
    """19 gia tri dau cua db_hero.point (chi so client dang hien thi cho tuong nay)."""
    k = int(hero_key)
    if k not in _DBP:
        vals = []
        try:
            import json, gamedata as gd
            vals = [float(x) for x in json.loads(gd.heroes().get(str(k), {}).get('point') or '[]')]
        except Exception:
            pass
        _DBP[k] = vals
    v = _DBP[k]
    return (v + [0.0] * n)[:n]

def enc_pbhero(h, player=None):
    """pbdson.PbHero tu dict trang thai tuong:
    1 id(long) 2 heroId 3 position 4 point[float] 5 level 6 tier 7 star 8 aItem[] 9 treasure
    10 locked[] 11 info[] 12 skills[] 13 skinUse 14 equipments[] 15 starPart 16 exp
    17 isShare 18 artifactId 19 energyCore 20 artifactStar 21 power 22 sigmaMark[] 23 skins[]
    24 vector(ListCommonVector) 25 maxLevel 26 addPercent[float]"""
    out = bytearray()
    out += w_int(1, int(h['id']))
    out += w_int(2, int(h['heroId']))
    out += w_int(3, int(h.get('position', 0)))
    # point: PanelHeroInfo.CheckForPointChange doc point[0..13] KHONG kiem tra do dai -> mang rong = ArgumentOutOfRange
    # trong ProcessKEvent(207) -> client xu ly lai goi moi khung hinh (ket nut, ban 750 60 lan/giay).
    # Client hien thi chi so = truong `point` CO DINH trong db hero (DbManager.GetHeroModel), khong tinh theo cap.
    # Gui 19 gia tri dau cua chinh mang do: CheckForPointChange thay chenh = 0 -> khong hien popup
    # (AddPointChangeToList chi bo qua khi chenh == 0; gui so 0 -> hien "Cong -47065..."), va Count < 20 nen
    # HeroModel.ImportFromPbHero (chi dung point khi Count >= 20) khong ghi de chi so.
    # Co player: gui mang day du (Count >= 20) -> ImportFromPbHero ghi de chi so = db + bonus (display_points).
    out += w_rep_float(4, h.get('point') or (display_points(player, h) if player else _db_points(h['heroId'])))
    out += w_int(5, int(h.get('level', 1)))
    out += w_int(6, int(h.get('tier', 0)))
    out += w_int(7, int(h.get('star', 1)))
    out += w_rep_int(8, h.get('aItem', [0, 0, 0, 0, 0, 0]))
    out += w_int(9, int(h.get('treasure', 0)))
    out += w_rep_int(10, h.get('locked'))
    # info: [m_CanGerma, 16 cap Quy Hoa An] (HeroModel.ImportFromPbHero). De trong -> m_ListLevelGerma rong,
    # HfxGermaSkillOfHero.showGermaStatus doc [3] truoc khi 750 ve -> LuaException. Mac dinh 'chua mo' (-1).
    out += w_rep_int(11, h.get('info') or [0] + [-1] * 16)
    # skills: lua chon sao canh; tuong du sao ma chua chon -> tu mo voi lua chon mac dinh (eskill.effective)
    try:
        import eskill
        sk = eskill.effective(h) if int(h.get('star', 1)) >= eskill.FIRST_STAR else h.get('skills')
    except Exception:
        sk = h.get('skills')
    out += w_rep_int(12, sk)
    out += w_int(13, int(h.get('skinUse', 0)))
    out += w_int(15, int(h.get('starPart', 0)))
    out += w_int(16, int(h.get('exp', 0)))
    out += w_int(18, int(h.get('artifactId', 0)))
    out += w_int(19, int(h.get('energyCore', 0)))
    out += w_int(20, int(h.get('artifactStar', 0)))
    out += w_int(21, int(h.get('power', 0)))
    # skins (23) -> HeroModel.m_ListSkinIdUnlock: skin da so huu (the skin co mau, HESHeroEffectSkinView hien nut nang sao)
    sk = h.get('skins')
    if player is not None:
        try:
            import skinstar
            sk = skinstar.hero_owned(player, h['heroId']) or sk
        except Exception:
            pass
    out += w_rep_int(23, sk)
    # maxLevel -> HeroModel.m_MaxLevel (cap toi da theo SAO). Gui 0 lam client tuong tuong da max cap.
    import econ
    out += w_int(25, int(h.get('maxLevel') or econ.hero_max_level(h)))
    # addPercent (26) -> HeroModel.addPercent, gan VO DIEU KIEN. HeroesFormation.GetPower (doi co pet) doc
    # addPercent[0..3] = he so nhan chi so pet cho tuong (<=1: cong chi so pet binh thuong, (1,100]: nhan, >100: x2).
    # Khong gui -> list rong -> ArgumentOutOfRange -> man Xep tran Vuot ai hong (ten 1234567, tuong khoa).
    out += w_rep_float(26, h.get('addPercent') or [1.0, 1.0, 1.0, 1.0])
    return bytes(out)

def enc_list_hero(heroes, player=None):
    """pbdson.PbListHero { 1: repeated PbHero aHero }"""
    out = bytearray()
    for h in heroes:
        out += w_msg(1, enc_pbhero(h, player))
    return bytes(out)

def enc_pb_action(action_id, data=b''):
    """pbdson.PbAction { 1: int32 actionId; 2: bytes data }
    LUON gui field data (ke ca rong) -> client ParsePb(data) nhan message rong hop le,
    khong bi null -> tranh NullReferenceException."""
    out = bytearray()
    out += w_int(1, action_id)
    out += w_len(2, data if data is not None else b'')
    return bytes(out)

def enc_response(actions):
    """pbdson.ResponseData { 2: repeated PbAction aAction }. actions = [(actionId, data_bytes), ...]"""
    out = bytearray()
    for aid, data in actions:
        out += w_len(2, enc_pb_action(aid, data))
    return bytes(out)
