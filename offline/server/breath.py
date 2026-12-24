# -*- coding: utf-8 -*-
"""breath.py - Hoi tho thuat (Khi thuat, BreathArt) + vong quay Khi linh.

Client Lua: BABreathArtDataSender / BAInventory.loadBreathArtsFromServer / BAPopupUpgrade / BAPopupUnlock ...
  1114 LIST     -> LCV: v0.aLong = danh sach dang trien khai (toi da 6, -1 = o trong);
                  v1.. moi khi thuat: aLong [id, cap, sub1, sub2, sub3, sao, nacSao, kichHoat, soHuu, *diem]
                  aString [ten, mo ta]; diem[k] = chi so k (0 cong, 1 thu, 2 mau, 3 toc) - BAPanelUpgrade.
  1115 SUMMON   [id]                   -> LCV [v0 = khi thuat, v1 = RECEIVED]; ton requiredShardToSummon[rank] manh.
  1116 LEVEL_UP [id, n1, n2, n3]       -> LCV [khi thuat, RECEIVED]; n_i = so Tinh khi Thuong/Cao/Cuc (1066..1068)
                  nap vao thanh phu i (moi thanh toi da required_sub_level[i] cua cap ke); du 3 thanh -> len cap.
  1117 UPGRADE_STAR [id]               -> LCV [khi thuat, RECEIVED]; ton required_shard[rank] manh, nac sao 0..4.
  1118 DEPLOY   [id...]                -> CV aLong = danh sach trien khai (BACache.logDeployed).
  1119 DECAY    [manh, n, ...]         -> RECEIVED; moi manh -> numberSoulDecay[rank] Khi hon (1069).
  1122 ACTIVE   [id]                   -> client tu goi lai 1114 + 207.
  1126 LUCKY_SPIN_STATUS [spin]        -> LCV v0 [diemMayMan, nguong, oUocNguyen, mo=1, demNguoc], v1.. [o, epic, rank, *PREVIEW]
  1127 LUCKY_SPIN_WISH [spin, o]       -> CV [o]
  1128 LUCKY_SPIN_ROLL [spin, n]       -> CV [diemMayMan, o_1..o_n, *RECEIVED]; ton n Khi linh (1070).
Cua hang 20 (BAPopupExchange, IL_SHOP 128/121/122): doi manh khi thuat bang Khi hon (shop.py).
"""
import json, random, time
import econ, gamedata as gd
import pbwire as pb

MAT_UP = (1066, 1067, 1068)        # Tinh khi Thuong / Cao / Cuc
SOUL, SPIN_ITEM = 1069, 1070       # Khi hon, Khi linh
MAX_DEPLOY = 6                     # BAPanelEquipment.MAXEQUIPMENT
SPIN_LIMIT = 50                    # du 50 diem may man -> lan quay ke chac chan ra o uoc nguyen
SPIN_SLOTS = 8                     # chua biet so o tren prefab; gui it hon an toan hon gui nhieu
TEAM_SHARE = 0.10                  # tran dau: moi tuong nhan 10% chi so cua moi khi thuat dang trien khai
_c = {}


def _summon_cfg():
    if 'sum' not in _c:
        import os
        raw = open(os.path.join(gd.TXT, 'db_breath_arts_summon'), encoding='utf-8').read()
        _c['sum'] = json.loads(raw)
    return _c['sum']

def arts():
    if 'arts' not in _c:
        _c['arts'] = {int(r['id']): {'id': int(r['id']), 'shard': int(r['item_use']), 'name': r['name'],
                                     'desc': r.get('desc', ''), 'rank': int(r['rank']),
                                     'release': int(gd.num(r.get('is_release'), 1)),
                                     'active_point': json.loads(r.get('active_point') or '[]')}
                      for r in gd.table('db_breath_arts')}
    return _c['arts']

def levels():
    if 'lv' not in _c:
        _c['lv'] = {int(r['level']): {'req': gd.jlist(r['required_sub_level']), 'point': gd.jlist(r['point'])}
                    for r in gd.table('db_breath_arts_level')}
    return _c['lv']

def stars():
    """[(star, part, row)] theo thu tu."""
    if 'st' not in _c:
        rows = [(int(r['star']), int(r['star_part']), {'shard': gd.jlist(r['required_shard']),
                 'point': gd.jlist(r['point']), 'scale': gd.jlist(r['scale'])})
                for r in gd.table('db_breath_arts_star')]
        _c['st'] = sorted(rows, key=lambda x: (x[0], x[1]))
    return _c['st']

def _next_star(star, part):
    seq = [(s, p) for s, p, _ in stars()]
    try:
        i = seq.index((star, part))
    except ValueError:
        i = -1 if (star, part) == (0, 0) else len(seq)
    return stars()[i + 1] if i + 1 < len(seq) else None


def state(pl):
    b = pl.setdefault('breath', {})
    b.setdefault('arts', {})
    b.setdefault('deployed', [])
    b.setdefault('spin', {'luck': 0, 'wish': 1})
    return b

def art_state(pl, aid):
    return state(pl)['arts'].get(str(aid))

def points(a, st):
    """Chi so [cong, thu, mau, toc] cua 1 khi thuat."""
    out = [0.0, 0.0, 0.0, 0.0]
    if not st:
        return [0, 0, 0, 0]
    sub = _summon_cfg()['subLevelPoint']
    used = [0, 0, 0]
    for l in range(1, int(st['level']) + 1):
        for i in range(3):
            used[i] += levels()[l]['req'][i]
    for i in range(3):
        k, v = sub[i]
        out[k] += v * (used[i] + int(st['sub'][i]))
    pct = 0
    for l in range(1, int(st['level']) + 1):
        p = levels()[l]['point']
        if len(p) >= 2 and p[0] == 3000:
            pct += p[1]
    scale = 1.0
    for s, p, row in stars():
        if (s, p) > (int(st['star']), int(st['part'])):
            break
        pt = row['point']
        for i in range(0, len(pt) - 1, 2):
            if pt[i] in (0, 1, 2, 3):
                out[pt[i]] += pt[i + 1]
        scale = row['scale'][a['rank'] - 1] if len(row['scale']) >= a['rank'] else 1.0
    mult = scale * (1 + pct / 100.0)
    return [int(x * mult) for x in out]

def _cv(pl, aid):
    a = arts()[aid]
    st = art_state(pl, aid)
    if st:
        al = [aid, st['level'], st['sub'][0], st['sub'][1], st['sub'][2], st['star'], st['part'],
              st.get('active', 0), 1] + points(a, st)
    else:
        al = [aid, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    return (al, [a['name'], a['desc']])


# ------------------------------------------------------------------ handlers
def h_list(g, pl, a, s):
    b = state(pl)
    rows = [(list(b['deployed']), [])]
    rows += [_cv(pl, aid) for aid in sorted(arts()) if arts()[aid]['release']]
    return g._lcv(*rows)

def h_summon(g, pl, a, s):
    aid = int(a[0]) if a else 0
    art = arts().get(aid)
    if not art or art_state(pl, aid):
        return g._lcv()
    need = _summon_cfg()['requiredShardToSummon'][art['rank'] - 1]
    if not econ.can_pay(pl, items={art['shard']: need}):
        g.log(f'     khi thuat: thieu manh trieu hoi {art["name"]} ({econ.count(pl, art["shard"])}/{need})')
        return g._lcv()
    rec = econ.pay(pl, items={art['shard']: need})
    state(pl)['arts'][str(aid)] = {'level': 0, 'sub': [0, 0, 0], 'star': 0, 'part': 0, 'active': 0}
    g.save_player(pl)
    g.log(f'     khi thuat: trieu hoi {art["name"]}')
    return g._lcv(_cv(pl, aid), (rec, []))

def h_level_up(g, pl, a, s):
    aid = int(a[0]) if a else 0
    st = art_state(pl, aid)
    if not st or len(a) < 4:
        return g._lcv()
    nxt = levels().get(int(st['level']) + 1)
    if not nxt:
        return g._lcv()
    cost = {}
    for i in range(3):
        n = max(0, min(int(a[1 + i]), nxt['req'][i] - st['sub'][i], econ.count(pl, MAT_UP[i])))
        if n:
            cost[MAT_UP[i]] = n
            st['sub'][i] += n
    if not cost:
        return g._lcv()
    rec = econ.pay(pl, items=cost)
    if all(st['sub'][i] >= nxt['req'][i] for i in range(3)):
        st['level'] = int(st['level']) + 1
        st['sub'] = [0, 0, 0]
    g.save_player(pl)
    g.log(f'     khi thuat {aid}: cap {st["level"]} thanh {st["sub"]}')
    return g._lcv(_cv(pl, aid), (rec, []))

def h_star(g, pl, a, s):
    aid = int(a[0]) if a else 0
    st, art = art_state(pl, aid), arts().get(aid)
    if not st or not art:
        return g._lcv()
    nx = _next_star(int(st['star']), int(st['part']))
    if not nx:
        return g._lcv()
    need = nx[2]['shard'][art['rank'] - 1]
    if not econ.can_pay(pl, items={art['shard']: need}):
        return g._lcv()
    rec = econ.pay(pl, items={art['shard']: need})
    st['star'], st['part'] = nx[0], nx[1]
    g.save_player(pl)
    g.log(f'     khi thuat {aid}: sao {st["star"]}.{st["part"]}')
    return g._lcv(_cv(pl, aid), (rec, []))

def h_deploy(g, pl, a, s):
    out = []
    for x in a[:MAX_DEPLOY]:
        x = int(x)
        if x > 0 and (not art_state(pl, x) or x in out):
            continue
        out.append(x if x > 0 else -1)
    state(pl)['deployed'] = out
    g.save_player(pl)
    return pb.enc_common_vector(a_long=out)

def h_decay(g, pl, a, s):
    by_shard = {v['shard']: v for v in arts().values()}
    cost, soul = {}, 0
    for i in range(0, len(a) - 1, 2):
        sid, n = int(a[i]), int(a[i + 1])
        art = by_shard.get(sid)
        if not art or n <= 0:
            continue
        n = min(n, econ.count(pl, sid) - cost.get(sid, 0))
        if n > 0:
            cost[sid] = cost.get(sid, 0) + n
            soul += n * _summon_cfg()['numberSoulDecay'][art['rank'] - 1]
    if not cost:
        return pb.enc_common_vector()
    rec = econ.pay(pl, items=cost) + econ.grant(pl, [(econ.MAT, 1, SOUL, soul)])
    g.save_player(pl)
    return pb.enc_common_vector(a_long=rec)

def h_active(g, pl, a, s):
    st = art_state(pl, int(a[0]) if a else 0)
    if st:
        st['active'] = 1
        g.save_player(pl)
    return pb.enc_common_vector(a_long=[int(a[0]) if a else 0])


# ------------------------------------------------------------------ vong quay Khi linh
def _spin_rewards():
    """8 o: 3 o epic = 10 manh cua 3 khi thuat hang 3 (doi moi ngay), con lai la nguyen lieu."""
    r3 = sorted(i for i, v in arts().items() if v['rank'] == 3 and v['release'])
    day = int(time.time() // 86400)
    epic = [r3[(day * 3 + k) % len(r3)] for k in range(3)]
    r2 = sorted(i for i, v in arts().items() if v['rank'] == 2 and v['release'])
    out = [(k + 1, 1, 3, (econ.MAT, 1, arts()[e]['shard'], 10), 2) for k, e in enumerate(epic)]
    out += [(4, 0, 1, (econ.MAT, 1, MAT_UP[0], 20), 30), (5, 0, 2, (econ.MAT, 1, MAT_UP[1], 5), 20),
            (6, 0, 2, (econ.MAT, 1, MAT_UP[2], 2), 12), (7, 0, 1, (econ.MAT, 1, SOUL, 50), 20),
            (8, 0, 2, (econ.MAT, 1, arts()[r2[day % len(r2)]]['shard'], 5), 12)]
    return out[:SPIN_SLOTS]          # (o, epic, rank, PREVIEW, trong so)

def h_spin_status(g, pl, a, s):
    sp = state(pl)['spin']
    rw = _spin_rewards()
    if sp.get('wish') not in [r[0] for r in rw if r[1]]:
        sp['wish'] = rw[0][0]
    tomorrow = (int(time.time()) // 86400 + 1) * 86400 - int(time.time())
    rows = [([sp['luck'], SPIN_LIMIT, sp['wish'], 1, tomorrow], [])]
    rows += [([o, e, rk] + list(p), []) for o, e, rk, p, w in rw]
    return g._lcv(*rows)

def h_spin_wish(g, pl, a, s):
    sp = state(pl)['spin']
    o = int(a[1]) if len(a) > 1 else 1
    if o in [r[0] for r in _spin_rewards() if r[1]]:
        sp['wish'] = o
        g.save_player(pl)
    return pb.enc_common_vector(a_long=[sp['wish']])

def h_spin_roll(g, pl, a, s):
    n = 10 if len(a) > 1 and int(a[1]) >= 10 else 1
    if not econ.can_pay(pl, items={SPIN_ITEM: n}):
        return pb.enc_common_vector()
    sp = state(pl)['spin']
    rw = _spin_rewards()
    rec = econ.pay(pl, items={SPIN_ITEM: n})
    idx, got = [], []
    for _ in range(n):
        if sp['luck'] >= SPIN_LIMIT:
            pick = next(r for r in rw if r[0] == sp['wish'])
            sp['luck'] = 0
        else:
            pick = random.choices(rw, weights=[r[4] for r in rw])[0]
            sp['luck'] = 0 if pick[1] else sp['luck'] + 1
        idx.append(pick[0])
        got.append(pick[3])
    rec += econ.grant(pl, got)
    g.save_player(pl)
    g.log(f'     vong quay khi linh x{n}: {idx}')
    return pb.enc_common_vector(a_long=[sp['luck']] + idx + g.merge_received(rec))


# ------------------------------------------------------------------ tran dau
def hero_bonus(pl, h=None):
    b = pl.get('breath') or {}
    out = {'atk': 0, 'armor': 0, 'hp': 0, 'speed': 0}
    for aid in b.get('deployed', []):
        st = (b.get('arts') or {}).get(str(aid))
        if st and int(aid) in arts():
            p = points(arts()[int(aid)], st)
            for k, v in zip(('atk', 'armor', 'hp', 'speed'), p):
                out[k] += int(v * TEAM_SHARE)
    return out


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((1114, 'h_list'), (1115, 'h_summon'), (1116, 'h_level_up'), (1117, 'h_star'),
                      (1118, 'h_deploy'), (1119, 'h_decay'), (1122, 'h_active'),
                      (1126, 'h_spin_status'), (1127, 'h_spin_wish'), (1128, 'h_spin_roll')):
        g.HANDLERS[sid] = m(name)
