# -*- coding: utf-8 -*-
"""germa.py - Quy Hoa An (Lua _GLua/Germa, GMA*.lua; nut rieng trong man thong tin tuong).

Chi tuong co trong UpgradeVoidSkillData (heroKey) va >= 10 sao.
Du lieu: UpgradeVoid
  void1..void15 (bo void4/8/12/16 = vi tri ky nang) -> 12 'void' theo thu tu, moi void 30 cap:
     beli[i] vang, stoneExp[i] Da EXP (item 1), cost[i] Huyet Quy (200019), buff[i] = [chiSo, giaTri] TONG tai cap i
     chi so: 0 cong, 2 mau, 3 toc do (Suc Manh / Suc Ben / Nhanh Nhen)
  costHero[k] so tuong 10 sao bat ky lam nguyen lieu, costHeroClone[k] (0), costItem[k] PREVIEW vat pham - ky nang k
Service (CV):
  750 STATUS [uid]          -> 16 so: [v1,v2,v3,s1, v4,v5,v6,s2, v7,v8,v9,s3, v10,v11,v12,s4]
                               void: -1 khoa / 0..30 cap ; ky nang: -1 khoa / 0 mo duoc / 1 da mo
  751 LEVEL [uid, voidIdx0] -> [capMoi, *RECEIVED]
  752 SKILL [uid, skillIdx0, *uidTuongNguyenLieu] -> [1, *RECEIVED]
  753 RESET [uid]           -> RECEIVED (client hien hop xac nhan 100 KC)
Luat mo khoa (MGA_LBL_BLOCK_VOID / MGA_LBL_BLOCK_SKILL):
  nhom void 1 mo san; ky nang k mo duoc khi 3 void nhom k dat toi da va tuong dat 10+k sao;
  nhom void k+1 mo khi ky nang k da mo.
Cai lai (tu dat): tru 100 KC, hoan vang / Da EXP / Huyet Quy / Huyet tinh da tieu; tuong nguyen lieu khong hoan.
Chi so void duoc cong vao tran (battle._apply_germa); ky nang Quy Hoa: skills.hero_skills thay bang void_*.
"""
import json, os
import econ, gamedata as gd
import pbwire as pb

HUYET_QUY = 200019
RESET_GEM = 100
STAT_KEY = {0: 'atk', 1: 'armor', 2: 'hp', 3: 'speed'}
_cache = {}


def _void_db():
    if 'db' not in _cache:
        raw = open(os.path.join(gd.TXT, 'UpgradeVoid'), 'rb').read()
        if raw[:3] == b'\xef\xbb\xbf':
            raw = raw[3:]
        d = json.loads(raw.decode('utf-8'))
        voids = [d['void%d' % i] for i in range(1, 16) if ('void%d' % i) in d]
        skills = [{'hero': int(d['costHero'][k]), 'clone': int(d['costHeroClone'][k]), 'item': list(d['costItem'][k])}
                  for k in range(len(d['costHero']))]
        _cache['db'] = (voids, skills)
    return _cache['db']

def germa_heroes():
    return {int(r['id']) for r in gd.table('UpgradeVoidSkillData')}

def _hero(player, uid):
    return next((h for h in player['heroes'] if int(h['id']) == int(uid)), None)

def _st(player, uid):
    g = player.setdefault('germa', {})
    s = g.setdefault(str(uid), {})
    s.setdefault('v', [0] * 12)
    s.setdefault('s', [0] * 4)
    s.setdefault('spent', {})     # 'gold' / item id -> tong da tieu (de hoan khi cai lai)
    return s

def _maxed(voids, s, k):
    return all(s['v'][i] >= len(voids[i]['buff']) for i in range(3 * k, 3 * k + 3))

def view(player, uid):
    h = _hero(player, uid)
    if not h or int(h.get('star', 1)) < 10 or int(h['heroId']) not in germa_heroes():
        return [-1] * 16
    voids, _ = _void_db()
    s = _st(player, uid)
    star = int(h.get('star', 1))
    out = []
    for k in range(4):
        open_group = k == 0 or s['s'][k - 1] == 1
        out += [s['v'][i] if open_group else -1 for i in range(3 * k, 3 * k + 3)]
        if s['s'][k] == 1:
            out.append(1)
        elif open_group and _maxed(voids, s, k) and star >= 11 + k:
            out.append(0)
        else:
            out.append(-1)
    return out

def _spend(s, key, n):
    s['spent'][str(key)] = int(s['spent'].get(str(key), 0)) + int(n)


def h_status(g, player, a, s_):
    return pb.enc_common_vector(a_long=view(player, a[0] if a else 0))

def h_level(g, player, a, s_):
    if len(a) < 2:
        return pb.enc_common_vector()
    uid, idx = int(a[0]), int(a[1])
    voids, _ = _void_db()
    v = view(player, uid)
    if not (0 <= idx < 12):
        return pb.enc_common_vector()
    cur = v[idx + idx // 3]
    vd = voids[idx]
    if cur < 0 or cur >= len(vd['buff']):
        return pb.enc_common_vector()
    gold, exp_stone, hq = int(vd['beli'][cur]), int(vd['stoneExp'][cur]), int(vd['cost'][cur])
    items = {econ.ITEM_SPIRIT: exp_stone, HUYET_QUY: hq}
    if not econ.can_pay(player, gold=gold, items=items):
        g.log(f'     quy hoa an: thieu tai nguyen void {idx + 1} cap {cur + 1} '
              f'(vang {gold}, Da EXP {exp_stone}, Huyet Quy {hq})')
        return pb.enc_common_vector()
    rec = econ.pay(player, gold=gold, items=items)
    s = _st(player, uid)
    s['v'][idx] = cur + 1
    _spend(s, 'gold', gold); _spend(s, econ.ITEM_SPIRIT, exp_stone); _spend(s, HUYET_QUY, hq)
    g.save_player(player)
    g.log(f'     quy hoa an: tuong {uid} void {idx + 1} -> cap {cur + 1}')
    return pb.enc_common_vector(a_long=[cur + 1] + rec)

def h_skill(g, player, a, s_):
    if len(a) < 2:
        return pb.enc_common_vector()
    uid, k = int(a[0]), int(a[1])
    mats = [int(x) for x in a[2:]]
    _, skills = _void_db()
    v = view(player, uid)
    if not (0 <= k < 4) or v[4 * k + 3] != 0:
        return pb.enc_common_vector()
    need = skills[k]
    heroes = [_hero(player, m) for m in dict.fromkeys(mats)]
    if (len(heroes) != need['hero'] + need['clone'] or any(h is None for h in heroes) or uid in mats
            or any(int(h.get('star', 1)) < 10 for h in heroes)):
        g.log(f'     quy hoa an: ky nang {k + 1} can {need["hero"]} tuong 10 sao lam nguyen lieu (nhan {mats})')
        return pb.enc_common_vector()
    items = {}
    it = need['item']
    for i in range(0, len(it) - 3, 4):
        items[int(it[i + 2])] = items.get(int(it[i + 2]), 0) + int(it[i + 3])
    if not econ.can_pay(player, items=items):
        g.log(f'     quy hoa an: thieu vat pham mo ky nang {k + 1} ({items})')
        return pb.enc_common_vector()
    rec = econ.pay(player, items=items)
    gone = {int(h['id']) for h in heroes}
    player['heroes'] = [h for h in player['heroes'] if int(h['id']) not in gone]
    for uid_gone in gone:
        (player.get('germa') or {}).pop(str(uid_gone), None)
    s = _st(player, uid)
    s['s'][k] = 1
    for iid, n in items.items():
        _spend(s, iid, n)
    g.save_player(player)
    g.log(f'     quy hoa an: tuong {uid} mo ky nang {k + 1} (tieu {sorted(gone)}, {items})')
    return pb.enc_common_vector(a_long=[1] + rec)

def h_reset(g, player, a, s_):
    uid = int(a[0]) if a else 0
    s = (player.get('germa') or {}).get(str(uid))
    if not s or not any(s['v']):
        return pb.enc_common_vector()
    if not econ.can_pay(player, gem=RESET_GEM):
        return pb.enc_common_vector()
    rec = econ.pay(player, gem=RESET_GEM)
    back = []
    for key, n in s['spent'].items():
        if n <= 0:
            continue
        back.append((econ.GOLD, n) if key == 'gold' else (econ.MAT, 1, int(key), n))
    rec += econ.grant(player, back)
    player['germa'].pop(str(uid), None)
    g.save_player(player)
    g.log(f'     quy hoa an: cai lai tuong {uid}, hoan {back}')
    return pb.enc_common_vector(a_long=rec)


def bonus_for(player, uid):
    """Chi so cong them cua cac void da nang cho tuong uid: {'atk','armor','hp','speed'}."""
    out = {'atk': 0, 'armor': 0, 'hp': 0, 'speed': 0}
    s = (player.get('germa') or {}).get(str(uid))
    if not s:
        return out
    voids, _ = _void_db()
    for i, lv in enumerate(s['v']):
        if lv > 0:
            stat, val = voids[i]['buff'][lv - 1][:2]
            if stat in STAT_KEY:
                out[STAT_KEY[stat]] += val
    return out


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((750, 'h_status'), (751, 'h_level'), (752, 'h_skill'), (753, 'h_reset')):
        g.HANDLERS[sid] = m(name)
