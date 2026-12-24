# -*- coding: utf-8 -*-
"""demonseal.py - Quy thuat / Diet quy an (Lang ren -> 'DemonArt', Lua _GLua/DemonSeal).

Moi An la mot vat pham tieu hao (loai 1, id = id an trong db_info_demon_seal, 2000001..). So ban sao = so vat pham.
Pham chat seal_rank 1..4 (So / Cao / Cuc / rank 4). Sao an -1 (chua kich hoat) .. 5.

Service (GameServices.lua; LCV: 1207, 1210, 1214, 1220, 1222 - con lai CV):
1207 HANDBOOK_STATUS  -> LCV moi an da kich hoat: [1, idAn, sao, 0, soTuongDeo, *uidTuong]; chua co an nao: [[0]]
1208 HANDBOOK_UNLOCK [idAn]              -> RECEIVED (tru 1 ban sao)       (DemonSealPanelHandbook.processKEvent)
1209 HANDBOOK_UP_STAR [idAn, (id,sl)*,-1 cho tung pham chat 1..] -> RECEIVED
     can: copy_required ban sao cua chinh no + food_rank{j}_required an pham chat j (db_demon_seal_star_up, to_star = sao+1)
1223 FLOOR_STATUS     -> [capKho, trangThaiMoc1, trangThaiMoc2, ...] (0 khoa / 1 kich hoat duoc / 2 da kich hoat; dung o so 0 dau tien)
     capKho = tong plus_warehouse cua moi buoc sao da dat; moc = db_point_attribute.landmark
1224 FLOOR_UNLOCK [idMoc]                -> client bo qua noi dung, goi lai 1223 + 207 tat ca tuong
1218 AWAKEN_STATUS    -> [0, 0, capDungNgo]
1219 AWAKEN_UPGRADE [(id,sl)*,-1 cho pham chat 1..3] -> RECEIVED; food = an da 5 sao (db_up_star_awakening level+1)
1210/1214 *_EQUIPPED [uid] -> LCV moi o: [idAn] (-1 khoa, 0 trong)
1213/1215 *_EQUIP [uid, idAn, o(1..)]    -> CV [uid] (0 = that bai)
1212/1216 *_UN_EQUIP [uid, *idAn]        -> CV [uid]
1211/1217 *_AUTO_EQUIP [uid]             -> CV [idAn theo o]
     Tuong >= 10 sao moi dung duoc (DemonSealPanelEquip.DEMON_SEAL_STAR_UNLOCK). Moi an deo toi da limit_hero tuong (-1 vo han).
     O 'Dung ngo' mo theo cap dung ngo // 10 (toi da 6, DemonSealPanelAwaken).
1220 SUMMON_STATUS    -> LCV v0=[(idAnUoc, conLai)*] + aString 2 mo ta (%d) ; v1=[anDaChon, daQuay, baoHiem, idPhi]
                         v2=aLong ti le (phan nghin), aString[0]=JSON preview (phan tu 1 = an uoc) ; v3=[toiDa moi an uoc] ; v4=PREVIEW 6 vat pham
1221 SUMMON_CHOOSE [idAn]                -> CV [idAn]
1222 SUMMON_ROLL [n]                     -> LCV v0=RECEIVED, v1=[daQuay, baoHiem]
     Can su kien loai 20250730 (EVENTS_SUMMON_DEMON_SEAL) dang chay -> events.py.
Tu thiet ke (khong co du lieu goc): phi 1 Phu Thuc Tinh (2000000)/lan; ti le an uoc 2%, Cuc 8%, Cao 30%, So 60%;
bao hiem 50 lan ra an uoc; moi an uoc toi da 5 lan; so o An 6.
Chi so 'Tat ca tuong tang' (moc kho + dung ngo) loai 0..3 duoc cong vao tran (battle._apply_demonseal).
"""
import json, random
import econ, gamedata as gd
import pbwire as pb

MAX_STAR = 5
STAR_UNLOCK = 10
HANDBOOK_SLOTS = 6
AWAKEN_SLOTS = 6
FEE_ITEM = 2000000
PITY = 50
WISH_MAX = 5
RATES = [('wish', 20), (3, 80), (2, 300), (1, 600)]     # phan nghin
CHEST_OF_RANK = {1: 231, 2: 232, 3: 233}


# ------------------------------------------------------------------ du lieu
_C = {}

def _cached(key, fn):
    if key not in _C:
        _C[key] = fn()
    return _C[key]

def seals():
    return _cached('seals', _seals)

def _seals():
    return {int(r['id']): {'id': int(r['id']), 'rank': int(r['seal_rank']), 'name': r.get('name', '')}
            for r in gd.table('db_info_demon_seal') if str(r.get('is_release', '1')) not in ('0', '')}

def star_row(rank, to_star):
    rows = _cached('star', lambda: {(int(r['rank']), int(r['to_star'])): r for r in gd.table('db_demon_seal_star_up')})
    return rows.get((int(rank), int(to_star)))

def floors():
    return _cached('floors', _floors)

def _floors():
    out = []
    for r in gd.table('db_point_attribute'):
        out.append({'id': int(r['id']), 'landmark': int(r['landmark']), 'points': [int(x) for x in gd.jlist(r['point_landmark'])]})
    out.sort(key=lambda f: f['id'])
    return out

def awaken_row(level):
    rows = _cached('awaken', lambda: {int(r['level']): r for r in gd.table('db_up_star_awakening')})
    return rows.get(int(level))


# ------------------------------------------------------------------ trang thai
def state(player):
    st = player.setdefault('demonseal', {})
    st.setdefault('stars', {})        # idAn -> sao (0..5); khong co = chua kich hoat
    st.setdefault('floors', [])       # id moc da kich hoat
    st.setdefault('awaken', 0)
    st.setdefault('equip', {})        # uid -> [idAn x HANDBOOK_SLOTS]
    st.setdefault('aequip', {})       # uid -> [idAn x AWAKEN_SLOTS]
    sm = st.setdefault('summon', {})
    sm.setdefault('wish', 0); sm.setdefault('count', 0); sm.setdefault('got', {})
    return st

def star_of(st, sid):
    v = st['stars'].get(str(sid))
    return -1 if v is None else int(v)

def copies(player, sid):
    return econ.count(player, sid)

def library_level(st):
    sd = seals()
    lv = 0
    for sid, star in st['stars'].items():
        s = sd.get(int(sid))
        if not s:
            continue
        for k in range(0, int(star) + 1):
            r = star_row(s['rank'], k)
            lv += int(gd.num(r.get('plus_warehouse'), 0)) if r else 0
    return lv

def limit_hero(rank, star):
    r = star_row(rank, star)
    return int(gd.num(r.get('limit_hero'), 0)) if r else 0

def heroes_wearing(st, sid):
    out = []
    for key in ('equip', 'aequip'):
        for uid, slots in st[key].items():
            if int(sid) in [int(x) for x in slots] and int(uid) not in out:
                out.append(int(uid))
    return out

def _parse_food(a):
    """[(id,sl)*, -1, (id,sl)*, -1 ...] -> list theo pham chat 1.. cua dict {id: sl}."""
    groups, cur, i = [], {}, 0
    a = [int(x) for x in a]
    while i < len(a):
        if a[i] == -1:
            groups.append(cur); cur = {}; i += 1; continue
        if i + 1 >= len(a):
            break
        cur[a[i]] = cur.get(a[i], 0) + a[i + 1]; i += 2
    if cur:
        groups.append(cur)
    return groups


# ------------------------------------------------------------------ Diet quy an (handbook)
def h_handbook_status(g, player, a, s):
    st = state(player)
    rows = []
    for sid, star in sorted(st['stars'].items(), key=lambda kv: int(kv[0])):
        wear = heroes_wearing(st, sid)
        rows.append(([1, int(sid), int(star), 0, len(wear)] + wear, []))
    return g._lcv(*(rows or [([0], [])]))

def h_handbook_unlock(g, player, a, s):
    st = state(player)
    sid = int(a[0]) if a else 0
    sd = seals().get(sid)
    r = star_row(sd['rank'], 0) if sd else None
    need = int(gd.num(r.get('copy_required'), 1)) if r else 1
    if not sd or star_of(st, sid) >= 0 or copies(player, sid) < need:
        g.log(f'     quy an: khong kich hoat duoc {sid} (ban sao {copies(player, sid) if sd else 0}/{need})')
        return pb.enc_common_vector()
    rec = econ.pay(player, items={sid: need})
    st['stars'][str(sid)] = 0
    g.save_player(player)
    g.log(f'     quy an: kich hoat {sd["name"]}')
    return pb.enc_common_vector(a_long=rec)

def _check_food(player, sd, groups, need_by_rank, extra_self=0, self_id=0):
    """Kiem tra va gom so luong can tru: tra ve dict {id: sl} hoac None.
    groups[j-1] = food pham chat j (client gui theo thu tu 1.., dung o nhom thieu dau tien)."""
    total = {}
    if extra_self:
        total[self_id] = extra_self
    for j, need in need_by_rank.items():
        grp = groups[j - 1] if j - 1 < len(groups) else {}
        if sum(grp.values()) != need:
            return None
        for fid, n in grp.items():
            f = sd.get(fid)
            if not f or f['rank'] != j or n <= 0:
                return None
            total[fid] = total.get(fid, 0) + n
    for fid, n in total.items():
        if copies(player, fid) < n:
            return None
    return total

def h_handbook_up_star(g, player, a, s):
    st = state(player)
    if not a:
        return pb.enc_common_vector()
    sid = int(a[0])
    sd = seals()
    me = sd.get(sid)
    star = star_of(st, sid)
    r = star_row(me['rank'], star + 1) if me and 0 <= star < MAX_STAR else None
    if not r:
        return pb.enc_common_vector()
    need = {j: int(gd.num(r.get(f'food_rank{j}_required'), 0)) for j in range(1, 5)
            if int(gd.num(r.get(f'food_rank{j}_required'), 0)) > 0}
    total = _check_food(player, sd, _parse_food(a[1:]), need,
                        extra_self=int(gd.num(r.get('copy_required'), 0)), self_id=sid)
    if total is None:
        g.log(f'     quy an: thieu nguyen lieu nang sao {me["name"]} (can {r.get("copy_required")} ban sao + {need})')
        return pb.enc_common_vector()
    rec = econ.pay(player, items=total)
    st['stars'][str(sid)] = star + 1
    g.save_player(player)
    g.log(f'     quy an: {me["name"]} len {star + 1} sao (tru {total})')
    return pb.enc_common_vector(a_long=rec)


# ------------------------------------------------------------------ Kho (moc)
def floor_status_list(st):
    lv = library_level(st)
    out = [lv]
    done = {int(x) for x in st['floors']}
    for f in floors():
        v = 2 if f['id'] in done else (1 if lv >= f['landmark'] else 0)
        out.append(v)
        if v == 0:
            break
    return out

def h_floor_status(g, player, a, s):
    return pb.enc_common_vector(a_long=floor_status_list(state(player)))

def h_floor_unlock(g, player, a, s):
    st = state(player)
    fid = int(a[0]) if a else 0
    f = next((x for x in floors() if x['id'] == fid), None)
    if not f or fid in [int(x) for x in st['floors']] or library_level(st) < f['landmark']:
        return pb.enc_common_vector()
    st['floors'].append(fid)
    g.save_player(player)
    g.log(f'     quy an: kich hoat moc kho {f["landmark"]} {f["points"]}')
    return pb.enc_common_vector(a_long=[fid])


# ------------------------------------------------------------------ Dung ngo
def h_awaken_status(g, player, a, s):
    return pb.enc_common_vector(a_long=[0, 0, int(state(player)['awaken'])])

def h_awaken_upgrade(g, player, a, s):
    st = state(player)
    r = awaken_row(int(st['awaken']) + 1)
    if not r:
        return pb.enc_common_vector()
    sd = seals()
    need = {j: int(gd.num(r.get(f'food_rank{j}_required'), 0)) for j in range(1, 4)
            if int(gd.num(r.get(f'food_rank{j}_required'), 0)) > 0}
    groups = _parse_food(a)
    total = _check_food(player, sd, groups, need)
    if total is None or any(star_of(st, fid) < MAX_STAR for fid in total):
        g.log(f'     quy an: thieu an 5 sao de dung ngo cap {st["awaken"] + 1} (can {need})')
        return pb.enc_common_vector()
    rec = econ.pay(player, items=total)
    st['awaken'] = int(st['awaken']) + 1
    g.save_player(player)
    g.log(f'     quy an: dung ngo len cap {st["awaken"]}')
    return pb.enc_common_vector(a_long=rec)


# ------------------------------------------------------------------ deo an
def _slots(player, st, key, uid):
    h = next((x for x in player['heroes'] if int(x['id']) == int(uid)), None)
    n = HANDBOOK_SLOTS if key == 'equip' else AWAKEN_SLOTS
    if not h or int(h.get('star', 1)) < STAR_UNLOCK:
        return None, 0
    opened = n if key == 'equip' else min(AWAKEN_SLOTS, int(st['awaken']) // 10)
    cur = [int(x) for x in st[key].get(str(uid), [])][:n]
    cur += [0] * (n - len(cur))
    return cur, opened

def _view(cur, opened):
    return [(c if i < opened else -1) for i, c in enumerate(cur)]

def _can_wear(st, sid, uid):
    star = star_of(st, sid)
    if star < 0:
        return False
    sd = seals().get(int(sid))
    lim = limit_hero(sd['rank'], star) if sd else 0
    wear = [u for u in heroes_wearing(st, sid) if u != int(uid)]
    return lim < 0 or len(wear) < lim

def _equipped(g, player, a, key):
    st = state(player)
    cur, opened = _slots(player, st, key, a[0] if a else 0)
    if cur is None:
        return g._lcv(*[([-1], [])] * (HANDBOOK_SLOTS if key == 'equip' else AWAKEN_SLOTS))
    return g._lcv(*[([v], []) for v in _view(cur, opened)])

def _equip(g, player, a, key):
    st = state(player)
    if len(a) < 3:
        return pb.enc_common_vector(a_long=[0])
    uid, sid, slot = int(a[0]), int(a[1]), int(a[2])
    cur, opened = _slots(player, st, key, uid)
    if cur is None or not (1 <= slot <= opened) or sid in cur or not _can_wear(st, sid, uid):
        g.log(f'     quy an: khong deo duoc an {sid} vao o {slot} cua tuong {uid}')
        return pb.enc_common_vector(a_long=[0])
    cur[slot - 1] = sid
    st[key][str(uid)] = cur
    g.save_player(player)
    return pb.enc_common_vector(a_long=[uid])

def _unequip(g, player, a, key):
    st = state(player)
    if not a:
        return pb.enc_common_vector(a_long=[0])
    uid = int(a[0])
    rm = {int(x) for x in a[1:]}
    cur = [int(x) for x in st[key].get(str(uid), [])]
    st[key][str(uid)] = [0 if x in rm else x for x in cur]
    g.save_player(player)
    return pb.enc_common_vector(a_long=[uid])

def _auto(g, player, a, key):
    st = state(player)
    uid = int(a[0]) if a else 0
    cur, opened = _slots(player, st, key, uid)
    if cur is None:
        return pb.enc_common_vector()
    sd = seals()
    cand = sorted((int(k) for k in st['stars']), key=lambda k: (-sd.get(k, {'rank': 0})['rank'], -star_of(st, k), k))
    for i in range(opened):
        if cur[i]:
            continue
        for sid in cand:
            if sid not in cur and _can_wear(st, sid, uid):
                cur[i] = sid
                break
    st[key][str(uid)] = cur
    g.save_player(player)
    return pb.enc_common_vector(a_long=_view(cur, opened))


# ------------------------------------------------------------------ trieu hoi
def wish_list():
    return sorted(k for k, v in seals().items() if v['rank'] == 4)

def _pool(rank):
    return sorted(k for k, v in seals().items() if v['rank'] == rank)

def summon_status(g, player):
    st = state(player)
    sm = st['summon']
    wl = wish_list()
    if sm['wish'] not in wl or WISH_MAX - int(sm['got'].get(str(sm['wish']), 0)) <= 0:
        sm['wish'] = next((w for w in wl if WISH_MAX - int(sm['got'].get(str(w), 0)) > 0), 0)
    v0 = []
    for w in wl:
        v0 += [w, max(0, WISH_MAX - int(sm['got'].get(str(w), 0)))]
    desc = ['Còn %d lần chắc chắn nhận Diệt quỷ ấn mong muốn',
            'Quay đủ thêm %d lần sẽ nhận ngay Diệt quỷ ấn đã chọn']
    v1 = [sm['wish'], int(sm['count']), PITY, FEE_ITEM]
    rates = [r for _, r in RATES]
    prev = [[3, 1, sm['wish'], 1]] + [[3, 1, CHEST_OF_RANK[k], 1] for k, _ in RATES[1:]]
    v2 = (rates, [json.dumps([[]] + prev)])
    v3 = [WISH_MAX] * len(wl)
    v4 = []
    for w in wl[:6]:
        v4 += [3, 1, w, 1]
    return g._lcv((v0, desc), (v1, []), v2, (v3, []), (v4, []))

def h_summon_status(g, player, a, s):
    out = summon_status(g, player)
    g.save_player(player)
    return out

def h_summon_choose(g, player, a, s):
    sm = state(player)['summon']
    sid = int(a[0]) if a else 0
    if sid in wish_list() and WISH_MAX - int(sm['got'].get(str(sid), 0)) > 0:
        sm['wish'] = sid
        g.save_player(player)
    return pb.enc_common_vector(a_long=[sm['wish']])

def h_summon_roll(g, player, a, s):
    st = state(player)
    sm = st['summon']
    n = max(1, min(10, int(a[0]) if a else 1))
    if not sm['wish']:
        summon_status(g, player)
    if not sm['wish'] or econ.count(player, FEE_ITEM) < n:
        g.log(f'     quy an: thieu Phu Thuc Tinh ({econ.count(player, FEE_ITEM)}/{n})')
        return g._lcv(([], []), ([int(sm['count']), PITY], []))
    paid = econ.pay(player, items={FEE_ITEM: n})
    rnd = random.Random()
    got = []
    for _ in range(n):
        sm['count'] = int(sm['count']) + 1
        roll = rnd.randrange(1000)
        pick, acc = None, 0
        for k, r in RATES:
            acc += r
            if roll < acc:
                pick = k
                break
        wish_left = WISH_MAX - int(sm['got'].get(str(sm['wish']), 0))
        if sm['wish'] and wish_left > 0 and (pick == 'wish' or sm['count'] >= PITY):
            sid = sm['wish']
            sm['got'][str(sid)] = int(sm['got'].get(str(sid), 0)) + 1
            sm['count'] = 0
        else:
            rank = pick if pick != 'wish' else 3
            sid = rnd.choice(_pool(rank))
        got.append(sid)
    agg = {}
    for sid in got:
        agg[sid] = agg.get(sid, 0) + 1
    rec = econ.grant(player, [(econ.MAT, 1, sid, c) for sid, c in agg.items()])
    g.save_player(player)
    g.log(f'     quy an: trieu hoi x{n} -> {agg} (bao hiem {sm["count"]}/{PITY})')
    return g._lcv((rec + paid, []), ([int(sm['count']), PITY], []))


# ------------------------------------------------------------------ chi so cho tran dau
def _pts_key(st):
    fl = st.get('floors', [])
    return (len(fl), sum(int(x) for x in fl), sum(int(x) ** 2 for x in fl), int(st.get('awaken', 0)))

def _all_points(player):
    st = player.get('demonseal')
    if not st:
        return {}
    # cung trang thai moc kho + dung ngo -> cung ket qua cho moi tuong (207 dung lai cho 300 tuong)
    memo = _C.setdefault('pts', {})
    k = _pts_key(st)
    if k not in memo:
        if len(memo) > 8:
            memo.clear()
        memo[k] = _all_points_calc(st)
    return dict(memo[k])

def _all_points_calc(st):
    pts = []
    done = {int(x) for x in st.get('floors', [])}
    for f in floors():
        if f['id'] in done:
            pts += f['points']
    for lv in range(1, int(st.get('awaken', 0)) + 1):
        r = awaken_row(lv)
        if r:
            pts += [int(x) for x in gd.jlist(r['buff_point'])]
    out = {}
    for i in range(0, len(pts) - 1, 2):
        out[int(pts[i])] = out.get(int(pts[i]), 0) + pts[i + 1]
    return out

def pct_bonus(player):
    """{100..103: giaTri} - % Cong/Thu/Mau/Toc cho moi tuong (tinh tren chi so goc)."""
    return {k: v for k, v in _all_points(player).items() if k in (100, 101, 102, 103)}

def extra_points(player, h):
    """Chi so phu (Tang/Giam ST PVP, Mien ST, Khang chi mang...) cho moi tuong -> battle.POINT_MODS."""
    return {k: v for k, v in _all_points(player).items() if k not in (0, 1, 2, 3, 100, 101, 102, 103)}

def global_bonus(player):
    """Chi so 'Tat ca tuong tang' tu moc kho da kich hoat + dung ngo: {'atk','armor','hp','speed'}."""
    out = {'atk': 0, 'armor': 0, 'hp': 0, 'speed': 0}
    if not player.get('demonseal'):
        return out
    key = {0: 'atk', 1: 'armor', 2: 'hp', 3: 'speed'}
    for k, v in _all_points(player).items():
        if k in key:
            out[key[k]] += v
    return out


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    k = lambda fn, key: (lambda p, a, s: getattr(sys.modules[__name__], fn)(sys.modules['game'], p, a, key))
    for sid, name in ((1207, 'h_handbook_status'), (1208, 'h_handbook_unlock'), (1209, 'h_handbook_up_star'),
                      (1223, 'h_floor_status'), (1224, 'h_floor_unlock'),
                      (1218, 'h_awaken_status'), (1219, 'h_awaken_upgrade'),
                      (1220, 'h_summon_status'), (1221, 'h_summon_choose'), (1222, 'h_summon_roll')):
        g.HANDLERS[sid] = m(name)
    for key, (eqd, auto, uneq, eq) in (('equip', (1210, 1211, 1212, 1213)), ('aequip', (1214, 1217, 1216, 1215))):
        g.HANDLERS[eqd] = k('_equipped', key)
        g.HANDLERS[auto] = k('_auto', key)
        g.HANDLERS[uneq] = k('_unequip', key)
        g.HANDLERS[eq] = k('_equip', key)
