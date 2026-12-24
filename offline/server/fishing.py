# -*- coding: utf-8 -*-
"""fishing.py - Cau ca (Dao cau ca / ResIsland) + Be ca (Aquarium).

Vao tu Khu vuc dac biet (996, nut id 1 -> SCENE_RES_ISLAND). Giao thuc doc tu Lua client
(ILPanelHomeUI / ILPopup* / AquariumPopup, xem FINDINGS.md):
  950 IL_STATUS -> LCV v0 [capCau, exp, expCanLen, thuyen, dao, nangLuong, demNguoc, oTui, phiMoO, oTuiToiDa]
                       v1 cap 4 do (luoi, day, can, phao) v2 gia nang (Ngoc trai 1065, -1 = toi da) v3 diem (% thanh cong)
                       v4 10 hop qua tren ban do (1 do / 2 go chua nhan, 3 / 4 da nhan)
  951 IL_LIST_SHIP -> CV aLong bo ba [maThuyen, moKhoa, capMo], aString ten
  952 IL_LIST_FISH -> LCV moi con [id, ma, kichThuoc, be, *chiSo]
  955 IL_LIST_LAND -> LCV moi dao aLong [ma, capMo, mo], aString [ten]
  958 IL_FISHING [moi, oDacBiet, %thoiGianTrungKhung] -> LCV v0 [nangLuong, demNguoc, expThem, exp, moi?, kyLuc?]
                       v1 ca (aLong[0] = 0: truot) v2 RECEIVED
  947/948/949/957/960/963/964/1100-1106 xem tung ham. Cua hang ca = shop.py ma 16 (gia Xu Ca 1064).
  16 CLIENT_PACK 'ConfigFishing:aquarium' -> aString[0] JSON cau hinh be.
  953 IL_LIST_AQUARIUM / 959 / 961 / 962 / 1727-1729: be ca + bo (set) ca trong be.

Thiet ke rieng (khong co bang server goc): cap cau toi da 30, dao / thuyen mo theo cap, nang luong hoi theo
thoi gian, ca trong be (bo dang chon cua moi be) cong chi so main_point cho TAT CA tuong (battle.py EXTRA/POINT_MODS).
"""
import json
import random
import time

import gamedata as gd
import econ

FISH_COIN, PEARL = 1064, 1065
BAITS = [1053, 1054, 1055, 1056, 1057, 1058, 1059, 1060, 1061, 1062, 1063]
MAX_LEVEL = 30
ENERGY_MAX = 300
ENERGY_SEC = 12                   # +1 nang luong moi 12 giay (10 nang luong / 2 phut)
ENERGY_COST = 10                  # ILFishingConfig.energyNeedPerFishing
BAG_DEFAULT, BAG_MAX, BAG_FEE = 200, 2000, 10      # o tui; phi Kim cuong / o
GEAR_MAX = 20                     # cap toi da moi do; moi cap +1% thanh cong
AUTO_CAST_SEC = 20
AUTO_MAX_SEC = 8 * 3600
LAND_LEVEL = [1, 3, 6, 10, 15, 20]
LAND_NAMES = ['Đảo Bình Minh', 'Đảo San Hô', 'Đảo Sương Mù', 'Đảo Băng Giá', 'Đảo Núi Lửa', 'Đảo Huyền Bí']
SHIP_NAMES = ['Thuyền Gỗ', 'Thuyền Buồm', 'Thuyền Câu', 'Thuyền Rồng', 'Thuyền Sóng Bạc', 'Thuyền Hải Âu',
              'Thuyền Bão Táp', 'Thuyền Trăng Khuyết', 'Thuyền Mặt Trời', 'Thuyền Băng', 'Thuyền Lửa',
              'Thuyền Thần Biển', 'Thuyền Hoàng Kim']
QUALITY_DEFAULT = [55, 28, 12, 4, 1]     # % pham chat 1..5 khi khong co moi co bang rate
TANK_CFG = {'defaultSlot': 5, 'priceUnlockSlot': [1000, 2000, 4000, 7000, 10000],
            'unlockAquariumLevel': [10], 'unlockAquariumPrice': [50000]}
TANK_SETS = 3
AQUA_MAX_KEY = 150                # AquariumPopup.FishMaxKey: rac (151-170) khong tha be


# ------------------------------------------------------------------ du lieu
_C = {}

def fish_db():
    if 'fish' not in _C:
        out = {}
        for r in gd.table('db_fishing_fish'):
            mp = json.loads(r.get('main_point') or '[]')
            rng = json.loads(r.get('fish_long') or '[10,20]')
            out[int(r['id'])] = {'id': int(r['id']), 'name': r.get('name', ''), 'island': int(r['island']),
                                 'star': int(r['star']), 'type': int(r['type']), 'q': int(r['quality']),
                                 'limit': int(r.get('aquarium_limit') or 1), 'points': mp,
                                 'size': (int(rng[0]), int(rng[-1]))}
        _C['fish'] = out
    return _C['fish']

def bait_db():
    if 'bait' not in _C:
        out = {}
        for r in gd.table('db_fishing_bait'):
            out[int(r['id'])] = {'rate': json.loads(r.get('rate') or '[]'), 'win': int(r.get('rate_win') or 0),
                                 'record': json.loads(r.get('record_rate') or '[]')}
        _C['bait'] = out
    return _C['bait']

def albums():
    """Moi dao 3 bo suu tap: ca nho/vua (loai 1-2), ca lon/thuy sinh (3-4), rac (0)."""
    if 'alb' not in _C:
        out = []
        groups = [((1, 2), 1), ((3, 4), 2), ((0,), 3)]
        for land in range(1, 7):
            for types, k in groups:
                keys = sorted(f['id'] for f in fish_db().values() if f['island'] == land and f['type'] in types)
                if keys:
                    aid = land * 10 + k
                    bonus = [(econ.MAT, 1, PEARL, 300 * k * land), (econ.GEM, 100 * k), (econ.MAT, 1, FISH_COIN, 2000 * land)]
                    out.append({'id': aid, 'land': land, 'keys': keys, 'bonus': bonus})
        _C['alb'] = out
    return _C['alb']


# ------------------------------------------------------------------ trang thai
def _st(pl):
    st = pl.get('fishing')
    if not st:
        st = pl['fishing'] = {
            'lv': 1, 'exp': 0, 'ship': 1, 'land': 1, 'energy': ENERGY_MAX, 'energy_at': int(time.time()),
            'bag': BAG_DEFAULT, 'gear': [0, 0, 0, 0], 'fish': [], 'next_id': 1,
            'tanks': {'1': _new_tank()}, 'records': {}, 'caught': {}, 'coin_sold': 0, 'catch_total': 0,
            'lib_recv': [], 'boxes': None, 'auto': None}
    return st

def _new_tank():
    return {'slot': TANK_CFG['defaultSlot'], 'set': 1, 'sets': [[] for _ in range(TANK_SETS)],
            'names': ['Bộ %d' % (i + 1) for i in range(TANK_SETS)]}

def _energy(st, now=None):
    """Hoi nang luong den thoi diem now; tra ve (nangLuong, giayDenDiemTiepTheo)."""
    now = int(now or time.time())
    e, at = int(st['energy']), int(st.get('energy_at') or now)
    if e >= ENERGY_MAX:
        st['energy_at'] = now
        return e, 0
    gain = (now - at) // ENERGY_SEC
    if gain > 0:
        e = min(ENERGY_MAX, e + gain)
        at = now if e >= ENERGY_MAX else at + gain * ENERGY_SEC
    st['energy'], st['energy_at'] = e, at
    return e, (0 if e >= ENERGY_MAX else ENERGY_SEC - (now - at))

def _spend_energy(st, n, now=None):
    e, _ = _energy(st, now)
    if e >= ENERGY_MAX:
        st['energy_at'] = int(now or time.time())
    st['energy'] = e - n

def _next_exp(lv):
    return 200 * lv

def _gear_cost(level):
    return -1 if level >= GEAR_MAX else 200 * (level + 1) ** 2

def _gear_point(level):
    return level

def _level_unlocked(lv, need):
    return lv >= need

def _ship_level(i):
    return 1 + 2 * (i - 1)

def _tank_of(st):
    """{fishId: maBe} theo bo dang chon cua moi be."""
    out = {}
    for tid, t in st['tanks'].items():
        for fid in t['sets'][int(t['set']) - 1]:
            out[int(fid)] = int(tid)
    return out

def _fish_longs(f, tank=0):
    return [int(f['id']), int(f['key']), int(f['size']), int(tank)] + [int(x) for x in f['pts']]

def _bag_count(st):
    tk = _tank_of(st)
    return sum(1 for f in st['fish'] if int(f['id']) not in tk)

def _quests(pl, st):
    lv = st['lv']
    camp = int((pl.get('campaign') or {}).get('cur', 0))
    return (int(st['coin_sold']), 1000 * lv, int(st['catch_total']), 20 * lv, camp, min(2 * lv, 80))

def _level_longs(pl, st):
    lv = st['lv']
    exp, nxt = (int(st['exp']), _next_exp(lv)) if lv < MAX_LEVEL else (-1, 1)
    q = _quests(pl, st)
    return [exp, nxt, lv, 2 * lv, 2 * (lv + 1)] + list(q)


# ------------------------------------------------------------------ chi so be ca
def _recalc_points(st):
    fm = {int(f['id']): f for f in st['fish']}
    tot = {}
    for fid in _tank_of(st):
        f = fm.get(fid)
        if not f:
            continue
        p = f['pts']
        for i in range(0, len(p) - 1, 2):
            tot[str(int(p[i]))] = tot.get(str(int(p[i])), 0) + int(p[i + 1])
    st['aqua_points'] = tot

def _aqua(pl):
    st = pl.get('fishing')
    if not st:
        return {}
    if 'aqua_points' not in st:
        _recalc_points(st)
    return st['aqua_points']

def hero_bonus(pl, h):
    a = _aqua(pl)
    if not a:
        return None
    return {'atk': a.get('0', 0), 'armor': a.get('1', 0), 'hp': a.get('2', 0), 'speed': a.get('3', 0)}

def extra_points(pl, h):
    return {int(k): v for k, v in _aqua(pl).items() if int(k) not in (0, 1, 2, 3)}


# ------------------------------------------------------------------ cau ca
def _roll_quality(rate):
    w = rate if rate and len(rate) >= 5 else QUALITY_DEFAULT
    return random.choices(range(1, 6), weights=w[:5])[0]

def _roll_fish(st, bait_id, space, timing, rng=random):
    """Tra ve dict ca moi hoac None (truot)."""
    b = bait_db().get(int(bait_id)) or bait_db().get(0) or {'rate': [], 'win': 0, 'record': []}
    gear = sum(_gear_point(x) for x in st['gear'])
    chance = 25 + gear + b['win'] + 0.6 * max(0, min(100, timing))
    if rng.random() * 100 >= chance:
        return None
    land = int(st['land'])
    pool = [f for f in fish_db().values() if f['island'] == land]
    trash = [f for f in pool if f['type'] == 0]
    if trash and rng.random() < (0.25 if timing < 30 else 0.06):
        cands = trash
    else:
        rate = list(b['rate']) if b['rate'] else list(QUALITY_DEFAULT)
        if 1 <= int(space or 0) <= 6:                       # vung dac biet (Space_ID) -> pham chat cao de ra hon
            rate = [rate[0] * 0.6, rate[1], rate[2] * 1.4, rate[3] * 1.8, rate[4] * 2]
        q = _roll_quality(rate)
        fishes = [f for f in pool if f['type'] != 0]
        cands = []
        while not cands and q >= 1:
            cands = [f for f in fishes if f['q'] == q]
            q -= 1
        cands = cands or fishes
    f = rng.choice(cands)
    lo, hi = f['size']
    if b['record'] and len(b['record']) >= 5:
        k = random.choices(range(5), weights=b['record'][:5])[0]
        frac = (k + rng.random()) / 5
    else:
        frac = rng.random() ** 1.6
    size = int(round(lo + (hi - lo) * frac))
    frac = 0 if hi <= lo else (size - lo) / (hi - lo)
    pts = []
    p = f['points']
    for i in range(0, len(p) - 1, 2):
        pts += [int(p[i]), max(1, int(round(int(p[i + 1]) * (0.6 + 0.4 * frac))))]
    fid = int(st['next_id']); st['next_id'] = fid + 1
    return {'id': fid, 'key': f['id'], 'size': size, 'pts': pts}

def _add_catch(st, fish):
    """Ghi nhan ca moi bat: tra ve (expThem, moi?, kyLuc?)."""
    f = fish_db()[fish['key']]
    k = str(fish['key'])
    is_new = k not in st['caught']
    rec = int(st['records'].get(k, 0))
    is_rec = (not is_new) and fish['size'] > rec
    st['caught'][k] = int(st['caught'].get(k, 0)) + 1
    if fish['size'] > rec:
        st['records'][k] = fish['size']
    st['catch_total'] = int(st['catch_total']) + 1
    exp = 2 if f['type'] == 0 else 5 * f['star'] * f['q']
    _add_exp(st, exp)
    st['fish'].append(fish)
    return exp, is_new, is_rec

def _add_exp(st, n):
    if st['lv'] < MAX_LEVEL:
        st['exp'] = int(st['exp']) + int(n)

def _price(st, fish):
    f = fish_db().get(int(fish['key']))
    if not f:
        return 1
    if f['type'] == 0:
        return 5 * f['star']
    lo, hi = f['size']
    frac = 0 if hi <= lo else (fish['size'] - lo) / (hi - lo)
    base = 10 * f['star'] ** 2 * f['q']
    return int(base * (0.7 + 0.6 * frac) * (1 + 2 * st['lv'] / 100.0))

def _sell(pl, st, ids):
    ids = {int(x) for x in ids}
    tk = _tank_of(st)
    coin, keep, sold = 0, [], set()
    for f in st['fish']:
        if int(f['id']) in ids and int(f['id']) not in tk:       # ca dang o be (bo dang chon) khong ban
            coin += _price(st, f)
            sold.add(int(f['id']))
        else:
            keep.append(f)
    st['fish'] = keep
    for t in st['tanks'].values():
        t['sets'] = [[x for x in s if int(x) not in sold] for s in t['sets']]
    st['coin_sold'] = int(st['coin_sold']) + coin
    return coin


# ------------------------------------------------------------------ hop qua tren ban do
def _boxes(st):
    day = time.strftime('%Y-%m-%d')
    b = st.get('boxes')
    if not b or b.get('day') != day:
        arr = [1] * 3 + [2] * 7
        random.shuffle(arr)
        b = st['boxes'] = {'day': day, 'st': arr}
    return b['st']

def _box_reward(kind):
    if kind == 1:          # hop do
        return [(econ.GEM, 100), (econ.MAT, 1, PEARL, 500), (econ.MAT, 1, random.choice(BAITS), 10)]
    return [(econ.MAT, 1, FISH_COIN, 1000), (econ.MAT, 1, random.choice(BAITS), 5)]


# ------------------------------------------------------------------ tu dong cau
def _auto_tick(pl, st, now=None):
    a = st.get('auto')
    if not a or a['status'] != 1:
        return
    now = int(now or time.time())
    end = min(now, a['start'] + AUTO_MAX_SEC)
    while a['next'] <= end:
        t = a['next']
        e, _ = _energy(st, t)
        if e < ENERGY_COST:
            a['status'] = 2
            break
        _spend_energy(st, ENERGY_COST, t)
        bait = int(a['bait'])
        if bait and econ.count(pl, bait) <= 0:
            bait = a['bait'] = 0
        if bait:
            econ.pay(pl, items={bait: 1})
        fish = _roll_fish(st, bait, 0, 60)
        a['next'] = t + AUTO_CAST_SEC
        if not fish:
            a['fail'] += 1
            continue
        a['ok'] += 1
        _, is_new, is_rec = _add_catch(st, fish)
        f = fish_db()[fish['key']]
        keep = (f['star'] in a['keep_star']) or (f['q'] in a['keep_q']) or is_new
        if not keep or _bag_count(st) > int(st['bag']):
            c = _sell(pl, st, [fish['id']])
            a['coin'] += c
            econ.grant(pl, [(econ.MAT, 1, FISH_COIN, c)])
        else:
            a['kept'].append(fish['id'])
        if is_rec and a['stop_rec']:
            a['status'] = 2
            break
    if a['status'] == 1 and now >= a['start'] + AUTO_MAX_SEC:
        a['status'] = 2


# ------------------------------------------------------------------ handlers
def _status_lcv(g, pl, st):
    e, cd = _energy(st)
    lv = st['lv']
    exp, nxt = (int(st['exp']), _next_exp(lv)) if lv < MAX_LEVEL else (-1, 1)
    gear = [int(x) for x in st['gear']]
    return g._lcv(
        ([lv, exp, nxt, int(st['ship']), int(st['land']), e, cd, int(st['bag']), BAG_FEE, BAG_MAX], []),
        (gear, []), ([_gear_cost(x) for x in gear], []), ([_gear_point(x) for x in gear], []),
        (list(_boxes(st)), []))

def h_status(g, pl, a, s):
    st = _st(pl)
    _auto_tick(pl, st)
    g.save_player(pl)
    return _status_lcv(g, pl, st)

def h_list_fish(g, pl, a, s):
    st = _st(pl)
    _auto_tick(pl, st)
    tk = _tank_of(st)
    g.save_player(pl)
    return g._lcv(*[(_fish_longs(f, tk.get(int(f['id']), 0)), []) for f in st['fish']])

def h_list_ship(g, pl, a, s):
    st = _st(pl)
    longs = []
    for i in range(1, len(SHIP_NAMES) + 1):
        need = _ship_level(i)
        longs += [i, 1 if st['lv'] >= need else 0, need]
    return g.pb.enc_common_vector(a_long=longs, a_string=list(SHIP_NAMES))

def h_list_land(g, pl, a, s):
    return g._lcv(*[([i + 1, LAND_LEVEL[i], 1], [LAND_NAMES[i]]) for i in range(len(LAND_LEVEL))])

def h_select_land(g, pl, a, s):
    st = _st(pl)
    land = int(a[0]) if a else st['land']
    if 1 <= land <= len(LAND_LEVEL) and st['lv'] >= LAND_LEVEL[land - 1]:
        st['land'] = land
        g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[int(st['land'])])

def h_select_ship(g, pl, a, s):
    st = _st(pl)
    sid = int(a[0]) if a else st['ship']
    if 1 <= sid <= len(SHIP_NAMES) and st['lv'] >= _ship_level(sid):
        st['ship'] = sid
        g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[int(st['ship'])])

def h_upgrade_gear(g, pl, a, s):
    st = _st(pl)
    t = int(a[0]) if a else 0
    if not 1 <= t <= 4:
        return g.pb.enc_common_vector(a_long=[])
    lv = int(st['gear'][t - 1])
    cost = _gear_cost(lv)
    if cost < 0 or not econ.can_pay(pl, items={PEARL: cost}):
        return g.pb.enc_common_vector(a_long=[_gear_point(lv), cost])
    rec = econ.pay(pl, items={PEARL: cost})
    st['gear'][t - 1] = lv + 1
    g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[_gear_point(lv + 1), _gear_cost(lv + 1)] + rec)

def h_fishing(g, pl, a, s):
    st = _st(pl)
    bait = int(a[0]) if len(a) > 0 else 0
    space = int(a[1]) if len(a) > 1 else 0
    timing = int(a[2]) if len(a) > 2 else 0
    e, _ = _energy(st)
    rec = []
    fish, exp, is_new, is_rec = None, 0, False, False
    if e >= ENERGY_COST:
        _spend_energy(st, ENERGY_COST)
        if bait and econ.count(pl, bait) <= 0:
            bait = 0
        if bait:
            rec = econ.pay(pl, items={bait: 1})
        fish = _roll_fish(st, bait, space, timing)
        if fish:
            exp, is_new, is_rec = _add_catch(st, fish)
            st.pop('aqua_points', None)
        else:
            _add_exp(st, 1)
            exp = 1
    e, cd = _energy(st)
    cur = int(st['exp']) if st['lv'] < MAX_LEVEL else -1
    g.save_player(pl)
    if fish:
        g.log(f'     cau ca: {fish_db()[fish["key"]]["name"]} {fish["size"]}cm (moi {bait}, o {space}, {timing}%)')
    return g._lcv(([e, cd, exp, cur, 1 if is_new else 0, 1 if is_rec else 0], []),
                  (_fish_longs(fish) if fish else [0], []), (rec, []))

def h_sell(g, pl, a, s):
    st = _st(pl)
    coin = _sell(pl, st, a)
    rec = econ.grant(pl, [(econ.MAT, 1, FISH_COIN, coin)]) if coin else []
    _recalc_points(st)
    g.save_player(pl)
    cur = int(st['exp']) if st['lv'] < MAX_LEVEL else -1
    return g.pb.enc_common_vector(a_long=[cur] + rec)

def h_receive_box(g, pl, a, s):
    st = _st(pl)
    arr = _boxes(st)
    i = int(a[0]) if a else -1
    if not 0 <= i < len(arr) or arr[i] not in (1, 2):
        return g.pb.enc_common_vector(a_long=[])
    kind = arr[i]
    arr[i] = 3 if kind == 1 else 4
    rec = econ.grant(pl, _box_reward(kind))
    g.save_player(pl)
    return g.pb.enc_common_vector(a_long=rec)

def h_level_status(g, pl, a, s):
    st = _st(pl)
    return g.pb.enc_common_vector(a_long=_level_longs(pl, st))

def h_level_upgrade(g, pl, a, s):
    st = _st(pl)
    lv = st['lv']
    q = _quests(pl, st)
    if lv < MAX_LEVEL and int(st['exp']) >= _next_exp(lv) and q[0] >= q[1] and q[2] >= q[3] and q[4] >= q[5]:
        st['exp'] = int(st['exp']) - _next_exp(lv)
        st['lv'] = lv + 1
        if st['lv'] >= MAX_LEVEL:
            st['exp'] = 0
        g.save_player(pl)
        g.log(f'     cau ca: len cap {st["lv"]}')
    return g.pb.enc_common_vector(a_long=_level_longs(pl, st))

def h_energy(g, pl, a, s):
    st = _st(pl)
    _auto_tick(pl, st)
    e, cd = _energy(st)
    g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[e, cd])

def h_buy_bag(g, pl, a, s):
    st = _st(pl)
    n = max(0, min(int(a[0]) if a else 0, BAG_MAX - int(st['bag'])))
    rec = []
    if n and econ.can_pay(pl, gem=n * BAG_FEE):
        rec = econ.pay(pl, gem=n * BAG_FEE)
        st['bag'] = int(st['bag']) + n
        g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[int(st['bag'])] + rec)

def h_library(g, pl, a, s):
    st = _st(pl)
    rows = []
    for al in albums():
        done = all(str(k) in st['caught'] for k in al['keys'])
        key = '%d:%d' % (al['land'], al['id'])
        status = 2 if key in st['lib_recv'] else (1 if done else 0)
        rows.append(([al['id'], al['land'], status] + econ.preview_longs(al['bonus']), []))
        fl = []
        for k in al['keys']:
            fl += [k, 1 if str(k) in st['caught'] else 0]
        rows.append((fl, []))
    return g._lcv(*rows)

def h_library_receive(g, pl, a, s):
    st = _st(pl)
    land, aid = (int(a[0]), int(a[1])) if len(a) >= 2 else (0, 0)
    for al in albums():
        if al['id'] == aid and al['land'] == land:
            key = '%d:%d' % (land, aid)
            if key not in st['lib_recv'] and all(str(k) in st['caught'] for k in al['keys']):
                st['lib_recv'].append(key)
                rec = econ.grant(pl, al['bonus'])
                g.save_player(pl)
                return g.pb.enc_common_vector(a_long=rec)
    return g.pb.enc_common_vector(a_long=[])

def _parse_lcv(g, raw):
    """ListCommonVector thô -> [[aLong...], ...] (game.dispatch_action chi giai ma CommonVector)."""
    out = []
    try:
        for fn, wt, v in g.pb.parse_fields(raw or b''):
            if fn == 1 and wt == 2:
                longs = []
                for fn2, wt2, v2 in g.pb.parse_fields(v):
                    if fn2 == 1 and wt2 == 0:
                        longs.append(g.pb._signed(v2))
                    elif fn2 == 1 and wt2 == 2:              # packed
                        i = 0
                        while i < len(v2):
                            x, sh = 0, 0
                            while True:
                                b = v2[i]; i += 1
                                x |= (b & 0x7f) << sh; sh += 7
                                if b < 0x80:
                                    break
                            longs.append(g.pb._signed(x))
                out.append(longs)
    except Exception:
        pass
    return out

def h_auto(g, pl, a, s):
    """1105: yeu cau LCV [[dungKhiKyLuc, moi], [sao giu], [pham chat giu]] (game.py giai ma san a = v0.aLong)."""
    st = _st(pl)
    v = _parse_lcv(g, getattr(g, 'LAST_RAW', b''))
    v0 = v[0] if len(v) > 0 else list(a)
    keep_star = [int(x) for x in (v[1] if len(v) > 1 else [])]
    keep_q = [int(x) for x in (v[2] if len(v) > 2 else [])]
    now = int(time.time())
    st['auto'] = {'status': 1, 'start': now, 'next': now + AUTO_CAST_SEC,
                  'stop_rec': bool(int(v0[0])) if len(v0) > 0 else False,
                  'bait': int(v0[1]) if len(v0) > 1 else 0,
                  'keep_star': keep_star, 'keep_q': keep_q, 'ok': 0, 'fail': 0, 'coin': 0, 'kept': []}
    g.save_player(pl)
    g.log(f'     cau ca tu dong: moi {st["auto"]["bait"]}, giu sao {keep_star}, giu pham {keep_q}')
    return g.pb.enc_common_vector(a_long=[])

def h_auto_info(g, pl, a, s):
    st = _st(pl)
    _auto_tick(pl, st)
    au = st.get('auto') or {'status': 0}
    g.save_player(pl)
    if au['status'] == 0:
        return g._lcv(([0, 0, 0, 0], []))
    cd = max(0, au['start'] + AUTO_MAX_SEC - int(time.time())) if au['status'] == 1 else 0
    bonus = [(econ.MAT, 1, FISH_COIN, au['coin'])] if au['coin'] else []
    rows = [([au['status'], cd, au['ok'], au['fail']] + econ.preview_longs(bonus), [])]
    fm = {int(f['id']): f for f in st['fish']}
    tk = _tank_of(st)
    for fid in au['kept'][-100:]:
        f = fm.get(int(fid))
        if f:
            rows.append((_fish_longs(f, tk.get(int(fid), 0)), []))
    return g._lcv(*rows)

def h_auto_stop(g, pl, a, s):
    st = _st(pl)
    _auto_tick(pl, st)
    st['auto'] = None
    g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[])


# ------------------------------------------------------------------ be ca
def h_client_pack(g, pl, a, s, prev=None):
    if s and str(s[0]).startswith('ConfigFishing:aquarium'):
        return g.pb.enc_common_vector(a_string=[json.dumps(TANK_CFG)])
    if prev:
        return prev(pl, a, s)
    return g.pb.enc_common_vector()

def h_list_aquarium(g, pl, a, s):
    st = _st(pl)
    rows = []
    for tid in sorted(st['tanks'], key=int):
        t = st['tanks'][tid]
        rows.append(([int(tid), int(t['slot'])] + [int(x) for x in t['sets'][int(t['set']) - 1]], []))
    return g._lcv(*rows)

def _set_lcv(g, st, tid):
    t = st['tanks'].get(str(tid))
    if not t:
        return g._lcv(([1], ['Bộ 1']), ([], []))
    rows = [([int(t['set'])], list(t['names']))]
    for sset in t['sets']:
        rows.append(([int(x) for x in sset], []))
    return g._lcv(*rows)

def h_move_fish(g, pl, a, s):
    st = _st(pl)
    if not a:
        return g.pb.enc_common_vector(a_long=[])
    tid = str(int(a[0]))
    t = st['tanks'].get(tid)
    if not t:
        return g.pb.enc_common_vector(a_long=[])
    fm = {int(f['id']): f for f in st['fish']}
    want, per_key = [], {}
    for x in a[1:]:
        f = fm.get(int(x))
        if not f or int(f['key']) > AQUA_MAX_KEY or int(x) in want:
            continue
        lim = fish_db().get(int(f['key']), {}).get('limit', 1)
        if per_key.get(f['key'], 0) >= lim or len(want) >= int(t['slot']):
            continue
        per_key[f['key']] = per_key.get(f['key'], 0) + 1
        want.append(int(x))
    for otid, ot in st['tanks'].items():                       # 1 con ca chi o 1 be
        if otid != tid:
            ot['sets'] = [[y for y in ss if int(y) not in want] for ss in ot['sets']]
    t['sets'][int(t['set']) - 1] = want
    _recalc_points(st)
    g.save_player(pl)
    g.log(f'     be ca {tid}: {len(want)} con -> chi so {st["aqua_points"]}')
    return g.pb.enc_common_vector(a_long=[int(tid)] + want)

def h_buy_aquarium(g, pl, a, s):
    st = _st(pl)
    n = len(st['tanks'])
    lv_need = TANK_CFG['unlockAquariumLevel']
    if n - 1 >= len(lv_need) or st['lv'] < lv_need[n - 1]:
        return g.pb.enc_common_vector(a_long=[-1])
    price = TANK_CFG['unlockAquariumPrice'][n - 1]
    if not econ.can_pay(pl, items={FISH_COIN: price}):
        return g.pb.enc_common_vector(a_long=[-1])
    rec = econ.pay(pl, items={FISH_COIN: price})
    tid = n + 1
    st['tanks'][str(tid)] = _new_tank()
    g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[tid] + rec)

def h_buy_slot(g, pl, a, s):
    st = _st(pl)
    tid = str(int(a[0])) if a else '1'
    t = st['tanks'].get(tid)
    if not t:
        return g.pb.enc_common_vector(a_long=[int(tid), 0])
    k = int(t['slot']) - TANK_CFG['defaultSlot']
    prices = TANK_CFG['priceUnlockSlot']
    rec = []
    if 0 <= k < len(prices) and econ.can_pay(pl, items={FISH_COIN: prices[k]}):
        rec = econ.pay(pl, items={FISH_COIN: prices[k]})
        t['slot'] = int(t['slot']) + 1
        g.save_player(pl)
    return g.pb.enc_common_vector(a_long=[int(tid), int(t['slot'])] + rec)

def h_set_status(g, pl, a, s):
    st = _st(pl)
    return _set_lcv(g, st, int(a[0]) if a else 1)

def h_set_update(g, pl, a, s):
    st = _st(pl)
    tid = int(a[0]) if a else 1
    t = st['tanks'].get(str(tid))
    if t and len(a) >= 2 and 1 <= int(a[1]) <= TANK_SETS and s:
        t['names'][int(a[1]) - 1] = str(s[0])[:20]
        g.save_player(pl)
    return _set_lcv(g, st, tid)

def h_set_select(g, pl, a, s):
    st = _st(pl)
    tid = int(a[0]) if a else 1
    t = st['tanks'].get(str(tid))
    if t and len(a) >= 2 and 1 <= int(a[1]) <= TANK_SETS:
        t['set'] = int(a[1])
        mine = set(int(x) for x in t['sets'][t['set'] - 1])
        for otid, ot in st['tanks'].items():
            if otid != str(tid):
                cur = int(ot['set']) - 1
                ot['sets'][cur] = [y for y in ot['sets'][cur] if int(y) not in mine]
        _recalc_points(st)
        g.save_player(pl)
    return _set_lcv(g, st, tid)


def register(g):
    import sys
    me = lambda: sys.modules[__name__]
    m = lambda name: (lambda p, a, s: getattr(me(), name)(sys.modules['game'], p, a, s))
    for sid, name in ((950, 'h_status'), (951, 'h_list_ship'), (952, 'h_list_fish'), (955, 'h_list_land'),
                      (957, 'h_select_land'), (948, 'h_select_ship'), (947, 'h_upgrade_gear'),
                      (958, 'h_fishing'), (960, 'h_sell'), (949, 'h_receive_box'), (963, 'h_library'),
                      (964, 'h_library_receive'), (1100, 'h_level_status'), (1101, 'h_level_upgrade'),
                      (1102, 'h_energy'), (1103, 'h_buy_bag'), (1104, 'h_auto_info'), (1105, 'h_auto'),
                      (1106, 'h_auto_stop'), (953, 'h_list_aquarium'), (959, 'h_move_fish'),
                      (961, 'h_buy_aquarium'), (962, 'h_buy_slot'), (1727, 'h_set_status'),
                      (1728, 'h_set_update'), (1729, 'h_set_select')):
        g.HANDLERS[sid] = m(name)
    prev = g.HANDLERS.get(16)
    if getattr(prev, '_fishing', False):
        prev = getattr(prev, '_prev', None)
    f = lambda p, a, s: me().h_client_pack(sys.modules['game'], p, a, s, prev)
    f._fishing, f._prev = True, prev
    g.HANDLERS[16] = f
