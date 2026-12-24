# -*- coding: utf-8 -*-
"""pet.py - Linh thu (Pet): danh sach, kich hoat, len cap, tien hoa, ky nang bi dong, di tich, tai sinh,
cong chi so cho doi hinh va ra don trong tran.

Giao thuc (doc tu libil2cpp: PanelInitData / MonsterScene / PanelPetLevel / PanelPetBuff / PanelPetRuin / PopupPet):
  360 PET_REQUEST_LIST  -> ListCommonVector, moi pet 2 vector lien tiep:
        v[i].aLong   = [petId, level, tier, sk1, sk2, sk3, sk4, ru1, ru2, ru3, power]
        v[i+1].aLong = point list (PetModel.ParsePoints): 0 cong 1 thu 2 mau 3 toc 4 no 5 ST ky nang 6 chinh xac
                       7 do don 8 chi mang 9 ST chi mang 10 pha giap 11 khang khong che 12 giam ST 13 ST chuan
                       30 cong pet 31 mau pet 32 toc pet
  361 PET_ACTIVATE [petId]            -> [petId, *RECEIVED]          (client goi lai 360)
  362 PET_UPGRADE_LEVEL [petId]       -> [petId, capMoi, *RECEIVED]
  363 PET_EVOLVE [petId]              -> [petId, bacMoi, *RECEIVED]  (client tu mo sk2/3/4 = 1 khi bac 1/2/3)
  364 PET_UPGRADE_PASSIVE_SKILL [petId, oKyNang 1..4] -> [petId, oKyNang, capMoi, *RECEIVED]
        (client: du 4 ky nang max -> mo 3 di tich cap 1)
  365 PET_REBIRTH [petId]             -> RECEIVED (hoan tra, client hien popup qua)
  366 PET_UPGRADE_RUIN [petId, oDiTich 0..2] -> [petId, oDiTich, capMoi, *RECEIVED]

Chi phi (db_pet_upgrade): len cap gold/stone theo cap, vat pham 11 (Ca = MONSTER_SOUL) duoi cap 180, 2091 tu 180;
tien hoa gold/soul (vat pham 11) khi dat cap toi da cua bac (30/60/90/240); ky nang bi dong gold/chaos
(vat pham 12 = CHAOS_STONE, toi da cap 30); di tich gold/chaos (12 duoi cap 60, 2090 tu 60, toi da 100).
Kich hoat ton fee_unlock Kim cuong.

Trong tran: pet trong doi hinh (aLong[6] cua yeu cau danh) cong hao quang cho ca doi (tong 4 ky nang bi dong +
di tich) va dung chieu (db_hero_skill id = active_skill + cap - 1, sat thuong co dinh theo mo ta) moi 2 hiep.
Di tich: tu dat - moi cap +0.2% cong / mau / thu cho ca doi (di tich 1/2/3), client khong co bang chi so rieng.
"""
import json
import re
import gamedata as gd
import econ

MAX_PASSIVE = 30
MAX_RUIN = 100
PET_POS = 6                     # position gui len client (+1 = PET_POSITION_ID 7)
RUIN_PCT = 0.002                # +0.2% moi cap di tich
_c = {}


def pets_db():
    if 'p' not in _c:
        out = {}
        for r in gd.table('db_pet'):
            out[int(r['id'])] = {
                'id': int(r['id']), 'name': r.get('name'), 'fee': int(r.get('fee_unlock') or 0),
                'skill': int(r['active_skill']),
                'sa': json.loads(r['scale_attack']), 'sh': json.loads(r['scale_hp']), 'ss': json.loads(r['scale_speed']),
                'pas': [json.loads(r['passive%d' % k]) for k in (1, 2, 3, 4)],
            }
        _c['p'] = out
    return _c['p']


def cfg():
    """db_pet_upgrade la 1 dict (gd.table chi doc list) -> tu doc ban lon nhat."""
    if 'u' not in _c:
        best, best_ver = {}, -1
        for p in gd._variants('db_pet_upgrade'):
            try:
                raw = open(p, 'rb').read()
                d = json.loads(raw[3:] if raw[:3] == b'\xef\xbb\xbf' else raw)
            except Exception:
                continue
            m = re.search(r'__(\d+)$', p)
            ver = int(m.group(1)) if m else 0
            if isinstance(d, dict) and d and ver >= best_ver:     # ban moi nhat (so phien ban lon nhat)
                best, best_ver = d, ver
        _c['u'] = best
    return _c['u']


def skill_texts():
    if 's' not in _c:
        _c['s'] = {int(r['id']): r.get('description') or '' for r in gd.table('db_hero_skill')
                   if str(r.get('id', '')).isdigit() and 15101 <= int(r['id']) < 46000}
    return _c['s']


# ------------------------------------------------------------------ luu tru
def state(pl):
    """player['pets'] = {petId: {'lv','tier','sk':[4],'ru':[3]}} ; player['pet_spent'][petId] = chi phi da tieu."""
    return pl.setdefault('pets', {})


def new_pet():
    return {'lv': 1, 'tier': 0, 'sk': [1, 0, 0, 0], 'ru': [0, 0, 0]}


def unlock_all(pl):
    """Mo khoa tat ca pet (khong ton phi). Tra ve so pet moi mo."""
    st = state(pl)
    n = 0
    for pid in pets_db():
        if str(pid) not in st:
            st[str(pid)] = new_pet(); n += 1
    return n


def max_level(tier):
    lv = cfg().get('evolve', {}).get('level', [30, 60, 90, 240])
    return int(lv[min(tier, len(lv) - 1)])


def _spend(pl, pid, gold=0, items=None):
    sp = pl.setdefault('pet_spent', {}).setdefault(str(pid), {'gold': 0, 'items': {}})
    sp['gold'] += int(gold)
    for k, v in (items or {}).items():
        sp['items'][str(k)] = sp['items'].get(str(k), 0) + int(v)


# ------------------------------------------------------------------ chi so
PASSIVE_MAP = {   # loai trong db_pet -> (thuoc tinh Unit, he so chia)
    'atk': ('atk', 0), 'hp': ('hp', 0), 'spd': ('speed', 0), 'armP': ('armor_pct', 1),
    'brk': ('pen', 1000), 'hit': ('accuracy', 1000), 'trueAtk': ('true_pct', 1000), 'miss': ('block', 1000),
    'sklP': ('skill_dmg', 1000), 'crit': ('crit', 1000), 'critTime': ('crit_dmg', 1000),
}
# chi so -> o trong point list cua client (PetModel.ParsePoints)
POINT_SLOT = {'atk': 0, 'armor': 1, 'hp': 2, 'speed': 3, 'skill_dmg': 5, 'accuracy': 6, 'block': 7, 'crit': 8,
              'crit_dmg': 9, 'pen': 10, 'true_pct': 13}


def passive_raw(pid, p):
    """Tong cac dong ky nang bi dong o cap hien tai: {loaiDb: gia tri db}."""
    d = pets_db().get(int(pid))
    out = {}
    if not d:
        return out
    for k in range(4):
        lv = int(p['sk'][k]) if k < len(p['sk']) else 0
        if lv <= 0:
            continue
        rows = d['pas'][k]
        for e in rows[min(lv, len(rows)) - 1]:
            out[e['type']] = out.get(e['type'], 0) + e['num']
    return out


def aura(pid, p):
    """Hao quang cho moi tuong trong doi: {'atk','hp','speed' (cong phang), cac % khac (ti le 0..1)}."""
    out = {}
    for t, v in passive_raw(pid, p).items():
        attr, div = PASSIVE_MAP.get(t, (None, 0))
        if not attr:
            continue
        out[attr] = out.get(attr, 0) + (v / div if div else v)
    ru = list(p.get('ru', [0, 0, 0])) + [0, 0, 0]
    for i, attr in enumerate(('atk_pct', 'hp_pct', 'armor_pct')):
        if ru[i]:
            out[attr] = out.get(attr, 0) + ru[i] * RUIN_PCT
    return out


def own_stats(pid, p):
    """Chi so rieng cua pet (cong/mau/toc) = cap x he so (noi suy theo bac)."""
    d = pets_db().get(int(pid))
    if not d:
        return 0, 0, 0
    f = min(int(p['tier']), 3) / 3.0
    sc = lambda s: s[0] + (s[1] - s[0]) * f
    lv = int(p['lv'])
    return int(sc(d['sa']) * lv), int(sc(d['sh']) * lv), int(sc(d['ss']) * lv)


def power(pid, p):
    a, h, s = own_stats(pid, p)
    raw = passive_raw(pid, p)
    return int(a * 3 + h / 6 + s * 50 + raw.get('atk', 0) * 30 + raw.get('hp', 0) * 5 + sum(p.get('ru', [])) * 500)


def point_list(pid, p):
    pts = [0] * 33
    au = aura(pid, p)
    for k, v in au.items():
        if k in ('atk', 'hp', 'speed'):
            pts[POINT_SLOT[k]] += int(v)
        elif k in POINT_SLOT:
            pts[POINT_SLOT[k]] += int(round(v * 1000))      # don vi db (0.1%)
    a, h, s = own_stats(pid, p)
    pts[30], pts[31], pts[32] = a, h, s
    return pts


# ------------------------------------------------------------------ handler
def _info(pid, p):
    sk = (list(p['sk']) + [0, 0, 0, 0])[:4]
    ru = (list(p.get('ru', [])) + [0, 0, 0])[:3]
    return [int(pid), int(p['lv']), int(p['tier'])] + sk + ru + [power(pid, p)]


def h_list(g, pl, a, s):
    rows = []
    for pid in sorted(state(pl), key=int):
        p = state(pl)[pid]
        rows.append((_info(pid, p), []))
        rows.append((point_list(pid, p), []))
    return g._lcv(*rows) if rows else g.pb.enc_list_common_vector([])


def _err(g, msg):
    g.log(f'     pet: {msg}')
    return g.pb.enc_common_vector(a_long=[])


def _get(pl, a):
    pid = int(a[0]) if a else 0
    return pid, state(pl).get(str(pid))


def h_activate(g, pl, a, s):
    pid = int(a[0]) if a else 0
    d = pets_db().get(pid)
    if not d:
        return _err(g, f'khong co pet {pid}')
    if str(pid) in state(pl):
        return g.pb.enc_common_vector(a_long=[pid])
    if not econ.can_pay(pl, gem=d['fee']):
        return _err(g, f'thieu KC kich hoat pet {pid}')
    rec = econ.pay(pl, gem=d['fee'])
    state(pl)[str(pid)] = new_pet()
    g.log(f'     pet: kich hoat {pid} {d["name"]} (-{d["fee"]} KC)')
    return g.pb.enc_common_vector(a_long=[pid] + rec)


def level_cost(lv):
    c = cfg()
    pl_ = c.get('petLevel', {})
    i = lv - 1
    gold = pl_.get('gold', [])[i] if i < len(pl_.get('gold', [])) else -1
    stone = pl_.get('stone', [])[i] if i < len(pl_.get('stone', [])) else -1
    lvc = c.get('level', {'level': [180, 240], 'item': [11, 2091]})
    item = lvc['item'][0] if lv < lvc['level'][0] else lvc['item'][-1]
    return int(gold), int(stone), int(item)


def h_level(g, pl, a, s):
    pid, p = _get(pl, a)
    if not p:
        return _err(g, 'pet chua kich hoat')
    lv = int(p['lv'])
    if lv >= max_level(int(p['tier'])):
        return _err(g, f'pet {pid} dat cap toi da cua bac {p["tier"]}')
    gold, stone, item = level_cost(lv)
    if gold < 0 or stone < 0:
        return _err(g, 'het bang chi phi')
    items = {item: stone} if stone else {}
    if not econ.can_pay(pl, gold=gold, items=items):
        return _err(g, f'thieu tai nguyen len cap pet {pid} ({gold} vang, {stone} x{item})')
    rec = econ.pay(pl, gold=gold, items=items)
    _spend(pl, pid, gold, items)
    p['lv'] = lv + 1
    return g.pb.enc_common_vector(a_long=[pid, p['lv']] + rec)


def h_evolve(g, pl, a, s):
    pid, p = _get(pl, a)
    if not p:
        return _err(g, 'pet chua kich hoat')
    t = int(p['tier'])
    ev = cfg().get('evolve', {})
    if t >= len(ev.get('gold', [])):
        return _err(g, f'pet {pid} da bac toi da')
    if int(p['lv']) < max_level(t):
        return _err(g, f'pet {pid} chua dat cap {max_level(t)}')
    gold, soul = int(ev['gold'][t]), int(ev['soul'][t])
    items = {11: soul}
    if not econ.can_pay(pl, gold=gold, items=items):
        return _err(g, f'thieu tai nguyen tien hoa pet {pid}')
    rec = econ.pay(pl, gold=gold, items=items)
    _spend(pl, pid, gold, items)
    p['tier'] = t + 1
    k = p['tier']                    # bac 1/2/3 mo ky nang 2/3/4
    if k < 4 and int(p['sk'][k]) == 0:
        p['sk'][k] = 1
    g.log(f'     pet: tien hoa {pid} -> bac {p["tier"]}')
    return g.pb.enc_common_vector(a_long=[pid, p['tier']] + rec)


def h_passive(g, pl, a, s):
    pid, p = _get(pl, a)
    if not p or len(a) < 2:
        return _err(g, 'yeu cau ky nang pet sai')
    idx = int(a[1])
    k = idx - 1 if idx >= 1 else idx
    if not 0 <= k < 4:
        return _err(g, f'o ky nang {idx} sai')
    lv = int(p['sk'][k])
    if lv <= 0:
        return _err(g, f'ky nang {idx} chua mo (can tien hoa)')
    if lv >= MAX_PASSIVE:
        return _err(g, f'ky nang {idx} da toi da')
    up = cfg().get('passive%dUpgrade' % (k + 1), {})
    gold, chaos = int(up['gold'][lv - 1]), int(up['chaos'][lv - 1])
    if gold < 0:
        return _err(g, f'ky nang {idx} da toi da')
    items = {12: chaos}
    if not econ.can_pay(pl, gold=gold, items=items):
        return _err(g, f'thieu tai nguyen nang ky nang pet {pid}')
    rec = econ.pay(pl, gold=gold, items=items)
    _spend(pl, pid, gold, items)
    p['sk'][k] = lv + 1
    if all(int(x) >= MAX_PASSIVE for x in p['sk']):
        p['ru'] = [max(1, int(x)) for x in (list(p.get('ru', [])) + [0, 0, 0])[:3]]
    return g.pb.enc_common_vector(a_long=[pid, k + 1, p['sk'][k]] + rec)


def ruin_cost(lv):
    c = cfg()
    up = c.get('runeUpgrade', {})
    i = lv - 1
    if i >= len(up.get('gold', [])):
        return -1, -1, 0
    rc = c.get('rune', {'level': [60, 100], 'item': [12, 2090]})
    item = rc['item'][0] if lv < rc['level'][0] else rc['item'][-1]
    return int(up['gold'][i]), int(up['chaos'][i]), int(item)


def h_ruin(g, pl, a, s):
    pid, p = _get(pl, a)
    if not p or len(a) < 2:
        return _err(g, 'yeu cau di tich sai')
    k = int(a[1])
    if not 0 <= k < 3:
        k = k - 1
    if not 0 <= k < 3:
        return _err(g, f'o di tich {a[1]} sai')
    ru = (list(p.get('ru', [])) + [0, 0, 0])[:3]
    lv = int(ru[k])
    if lv <= 0:
        return _err(g, 'di tich chua mo (can 4 ky nang toi da)')
    if lv >= MAX_RUIN:
        return _err(g, 'di tich da toi da')
    gold, chaos, item = ruin_cost(lv)
    if gold < 0:
        return _err(g, 'het bang chi phi di tich')
    items = {item: chaos}
    if not econ.can_pay(pl, gold=gold, items=items):
        return _err(g, f'thieu tai nguyen nang di tich pet {pid}')
    rec = econ.pay(pl, gold=gold, items=items)
    _spend(pl, pid, gold, items)
    ru[k] = lv + 1
    p['ru'] = ru
    return g.pb.enc_common_vector(a_long=[pid, k, ru[k]] + rec)


def h_rebirth(g, pl, a, s):
    pid, p = _get(pl, a)
    if not p:
        return _err(g, 'pet chua kich hoat')
    sp = pl.get('pet_spent', {}).pop(str(pid), {'gold': 0, 'items': {}})
    entries = []
    if sp['gold']:
        entries.append((econ.GOLD, int(sp['gold'])))
    for iid, n in sp['items'].items():
        if n:
            entries.append((econ.MAT, 1, int(iid), int(n)))
    state(pl)[str(pid)] = new_pet()
    g.log(f'     pet: tai sinh {pid}, hoan {sp["gold"]} vang + {sp["items"]}')
    rec = econ.grant(pl, entries) if entries else []
    return g.pb.enc_common_vector(a_long=rec)


# ------------------------------------------------------------------ trong tran
def battle_pet(pl, pid):
    """Thong tin pet cho tran dau (None neu chua mo)."""
    try:
        pid = int(pid)
    except Exception:
        return None
    p = state(pl).get(str(pid))
    if not p:
        return None
    d = pets_db()[pid]
    texts = skill_texts()
    sid = d['skill'] + int(p['lv']) - 1
    while sid > d['skill'] and sid not in texts:
        sid -= 1
    return {'key': pid, 'level': int(p['lv']), 'tier': int(p['tier']), 'aura': aura(pid, p),
            'skill': parse_skill(texts.get(sid, '')), 'sid': sid, 'energy': 50, 'dmg': 0, 'heal': 0}


def apply_aura(u, au):
    """Cong hao quang pet vao 1 Unit (truoc khi vao tran)."""
    u.atk += au.get('atk', 0)
    u.hp_max = int(u.hp_max + au.get('hp', 0)); u.hp = u.hp_max
    u.speed += au.get('speed', 0)
    if au.get('atk_pct'):
        u.atk *= 1 + au['atk_pct']
    if au.get('hp_pct'):
        u.hp_max = int(u.hp_max * (1 + au['hp_pct'])); u.hp = u.hp_max
    if au.get('armor_pct'):
        u.armor *= 1 + au['armor_pct']
    for k in ('pen', 'accuracy', 'true_pct', 'block', 'skill_dmg', 'crit', 'crit_dmg'):
        if au.get(k):
            setattr(u, k, getattr(u, k, 0.0) + au[k])


_NUM = r'(\d[\d\.]*)'
STAT_WORDS = [('sát thương chí mạng', 'crit_dmg'), ('sát thương chuẩn', 'true_pct'), ('chí mạng', 'crit'),
              ('thủ', 'armor'), ('công', 'atk'), ('tốc độ', 'speed')]


def parse_skill(text):
    """Mo ta chieu pet -> dict: dmg, n, row, ctrl, dot, heal, energy, buffs, debuffs."""
    t = ' '.join((text or '').lower().split())
    sk = {'dmg': 0, 'n': 1, 'row': None, 'ctrl': None, 'dot': None, 'heal': None, 'energy': None,
          'buffs': [], 'debuffs': [], 'cond': None}
    m = re.search(r'sát thương ' + _NUM, t) or re.search(_NUM + r' sát thương', t)
    if m:
        sk['dmg'] = int(m.group(1).replace('.', ''))
    m = re.search(r'(?<![\d])([1-6]) kẻ địch', t) or re.search(r'ngẫu nhiên ([1-6]) mục tiêu', t)
    if m:
        sk['n'] = int(m.group(1))
    elif 'hàng trước' in t:
        sk['row'] = 'front'; sk['n'] = 3
    m = re.search(r'(\d+)% cơ hội (?:để )?(?:gây )?(hóa đá|choáng|câm lặng)(?:[^.,]*?trong (\d+) lượt)?', t)
    if m:
        kind = {'hóa đá': 'stone', 'choáng': 'stun', 'câm lặng': 'silence'}[m.group(2)]
        sk['ctrl'] = (kind, int(m.group(1)) / 100.0, int(m.group(3) or 1))
    m = re.search(r'(chảy máu|độc)[^.]*?(?:sát thương )?(\d+)(?: sát thương)? mỗi vòng trong (\d+) lượt', t)
    if m:
        sk['dot'] = ('bleed' if 'máu' in m.group(1) else 'poison', int(m.group(2)), int(m.group(3)))
    m = re.search(r'hồi (?:phục )?(?:cho )?(?:(\d+) đồng (?:đội|minh)(?: ngẫu nhiên)? )?(\d+)% máu(?: cho (\d+) đồng)?', t)
    if m:
        sk['heal'] = (int(m.group(1) or m.group(3) or 3), int(m.group(2)) / 100.0)
    m = re.search(r'(\d+) đồng (?:đội|minh|mình)(?: ngẫu nhiên)? (\d+) nộ', t)
    if m:
        sk['energy'] = (int(m.group(1)), int(m.group(2)))
    m = re.search(r'tăng (?:cho )?(?:(\d+) đồng minh(?: ngẫu nhiên)? )?(?:với )?([^.]*?)trong (\d+) lượt', t)
    if m:
        n = int(m.group(1) or 4)
        rounds = int(m.group(3))
        seg = m.group(2)
        if 'mục tiêu' in seg or 'kẻ địch bị' in seg:
            pm = re.search(r'(\d+)%', seg)
            if pm:
                sk['cond'] = (n, 'bleed' if 'máu' in seg else 'poison', int(pm.group(1)) / 100.0, rounds)
        else:
            for pm in re.finditer(r'(\d+)% ([^,0-9]+)', seg):
                word = pm.group(2).strip()
                for w, attr in STAT_WORDS:
                    if word.startswith(w):
                        sk['buffs'].append((n, attr, int(pm.group(1)) / 100.0, rounds)); break
            m2 = re.search(r'(\d+)% (sát thương chí mạng|sát thương chuẩn|công|thủ)', seg)
            if not sk['buffs'] and m2:
                attr = dict(STAT_WORDS)[m2.group(2)]
                sk['buffs'].append((n, attr, int(m2.group(1)) / 100.0, rounds))
            if 'thủ' in seg and 'công' in seg and not any(b[1] == 'atk' for b in sk['buffs']):
                cm = re.search(r'công (\d+)%', seg)
                if cm:
                    sk['buffs'].append((n, 'atk', int(cm.group(1)) / 100.0, rounds))
    m = re.search(r'giảm (\d+)% thủ(?: ?,(\d+) tốc độ)? trong (\d+) lượt', t)
    if m:
        r_ = int(m.group(3))
        sk['debuffs'].append(('armor', -int(m.group(1)) / 100.0, r_))
        if m.group(2):
            sk['debuffs'].append(('speed', -int(m.group(2)), r_))
    return sk


def enc_pet_hero(pb, pet):
    """PbBattleHero cho atkPet/defPet (BattleDataModel.funcReadTeamPet): heroId = petKey, point[4] = no, cuoi = no max."""
    pts = [0.0] * 16
    pts[4] = float(pet.get('energy0', 50)); pts[15] = 100.0
    return (pb.w_int(1, pet['key']) + pb.w_int(2, PET_POS) + pb.w_rep_float(3, pts) + pb.w_int(4, pet['level']) +
            pb.w_int(5, 0) + pb.w_int(6, int(pet.get('dmg', 0))) + pb.w_int(7, int(pet.get('heal', 0))) +
            pb.w_int(8, 0) + pb.w_int(9, 0) + pb.w_int(10, pet['tier']) + pb.w_int(11, 0))


# ------------------------------------------------------------------ bonus cho he thong cu
def hero_bonus(player, h):
    return None     # hao quang pet chi ap khi pet duoc chon trong doi hinh (battle.team_from_player)


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((360, 'h_list'), (361, 'h_activate'), (362, 'h_level'), (363, 'h_evolve'),
                      (364, 'h_passive'), (365, 'h_rebirth'), (366, 'h_ruin')):
        g.HANDLERS[sid] = m(name)
