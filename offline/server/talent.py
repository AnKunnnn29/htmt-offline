# -*- coding: utf-8 -*-
"""talent.py - Thien Phu (HolyBlessing, Lua HLB*.lua; nut 'ButtonHolyBlessing' trong man thong tin tuong).

Du lieu:
  db_talent_upgrade (50 dong, dong L = trang thai o cap Thien Phu L):
     material_level_up  PREVIEW chi phi len cap L+1 (Co Thach 206)  - [] o cap 50 = toi da
     point_level_data   [[chiSo, giaTri]] TONG chi so o cap L (0 cong, 2 mau, 3 toc)
     skill_unlock_hero_star (starNext): sao Thien Phu can co truoc khi len tiep tu cap L
     material_star_up / copy_hero_star: chi phi thuc tinh (Co Thach + Huyet Ngoc 205) + so ban sao tuong
         (ban 5 sao cung avatar: DbManager.GetKeyHero5StarFromHero10Star)
     add_level_star     gioi han cap tuong tang khi thuc tinh o moc nay (20/50/50/50/100 -> 330 + 270 = 600)
  db_talent_table (JSON dict): atkSkill/defSkill/mixSkill = 5 o x 3 skill id; feeChangeTable 500, feeReset 1000

Service:
  1900 STATUS [uid] -> LCV; rong = chua mo (HLBPanelAdvanceNotUnlock)
        v0.aLong = [uid, cap, saoTP, capToiDa, phiDoiBang, phiCaiLai, bangKyNang, skill1..skill5]
  1901 LEVEL_UP [uid]            -> [capMoi, *RECEIVED]
  1902 STAR_UP [uid, *uidNguyenLieu] -> [saoMoi, *RECEIVED]   (client tu xoa tuong nguyen lieu)
  1903 SELECT_SKILL_TABLE [uid, bang] -> [7 so dau cua status, *RECEIVED]   (client doc RECEIVED tu vi tri 7)
  1904 SELECT_SKILL [uid, s1..s5] -> [s1..s5]  (skill id thuc; o k mo khi saoTP >= k)
  1905 RESET [uid]               -> RECEIVED (tru phi cai lai, hoan Co Thach/Huyet Ngoc; tuong nguyen lieu khong hoan)
Tu dat (khong co du lieu goc): Thien Phu mo khi tuong dat 15 sao (gioi han cap 330 + 270 = 600 = so dong db_hero_upgrade).
Tran dau: cong chi so cap Thien Phu (loai 0..3); skill Thien Phu: skills.py + engine.py.
"""
import json
import econ, gamedata as gd
import pbwire as pb

UNLOCK_STAR = 15
STAT_KEY = {0: 'atk', 1: 'armor', 2: 'hp', 3: 'speed'}
_cache = {}


def rows():
    if 'rows' not in _cache:
        _cache['rows'] = {int(r['level']): r for r in gd.table('db_talent_upgrade')}
    return _cache['rows']

def tables():
    if 'tables' not in _cache:
        raw = open(gd._variants('db_talent_table')[0], 'rb').read()
        if raw[:3] == b'\xef\xbb\xbf':
            raw = raw[3:]
        d = json.loads(raw.decode('utf-8'))
        _cache['tables'] = ({1: d['atkSkill'], 2: d['defSkill'], 3: d['mixSkill']},
                            int(d.get('feeChangeTable', 500)), int(d.get('feeReset', 1000)))
    return _cache['tables']

def level_max():
    return max(rows())

def _hero(player, uid):
    return next((h for h in player['heroes'] if int(h['id']) == int(uid)), None)

def _st(h):
    t = h.setdefault('talent', {})
    t.setdefault('level', 1); t.setdefault('star', 0); t.setdefault('table', 0)
    t.setdefault('skills', [0] * 5); t.setdefault('addLevel', 0)
    t.setdefault('changed', 0)       # da chon bang it nhat 1 lan -> doi bang ton phi
    t.setdefault('spent', {})
    return t

def unlocked(h):
    return h is not None and int(h.get('star', 1)) >= UNLOCK_STAR

def extra_level(h):
    """Gioi han cap tuong cong them tu thuc tinh Thien Phu (dung boi econ.hero_max_level)."""
    t = h.get('talent')
    return int(t.get('addLevel', 0)) if t and unlocked(h) else 0

def _status_head(h):
    t = _st(h)
    _, fee_change, fee_reset = tables()
    return [int(h['id']), t['level'], t['star'], level_max(),
            fee_change if t['changed'] else 0, fee_reset, t['table']]

def _items(preview):
    out = {}
    p = gd.jlist(preview) if isinstance(preview, str) else list(preview)
    for i in range(0, len(p) - 3, 4):
        if p[i] == econ.MAT:
            out[int(p[i + 2])] = out.get(int(p[i + 2]), 0) + int(p[i + 3])
    return out

def _spend(t, items):
    for k, n in items.items():
        t['spent'][str(k)] = int(t['spent'].get(str(k), 0)) + int(n)


def h_status(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not unlocked(h):
        return g._lcv()
    return g._lcv((_status_head(h) + [int(x) for x in _st(h)['skills']], []))

def h_level_up(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not unlocked(h):
        return pb.enc_common_vector()
    t = _st(h)
    r = rows().get(t['level'])
    cost = _items(r['material_level_up']) if r else {}
    if not t['table'] or not r or not cost or t['star'] < int(r['skill_unlock_hero_star']):
        return pb.enc_common_vector()
    if not econ.can_pay(player, items=cost):
        g.log(f'     thien phu: thieu {cost} de len cap {t["level"] + 1}')
        return pb.enc_common_vector()
    rec = econ.pay(player, items=cost)
    t['level'] += 1
    _spend(t, cost)
    g.save_player(player)
    g.log(f'     thien phu: tuong {h["id"]} len cap {t["level"]}')
    return pb.enc_common_vector(a_long=[t['level']] + rec)

def h_star_up(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not unlocked(h):
        return pb.enc_common_vector()
    t = _st(h)
    r = rows().get(t['level'])
    if not t['table'] or not r or t['star'] >= int(r['skill_unlock_hero_star']):
        return pb.enc_common_vector()
    import fusion
    key5 = fusion.key_for_star(int(h['heroId']), 5)
    need = int(r['copy_hero_star'])
    mats = [_hero(player, u) for u in dict.fromkeys(int(x) for x in a[1:])]
    if (len(mats) != need or any(m is None or int(m['id']) == int(h['id']) or int(m['heroId']) != key5 for m in mats)):
        g.log(f'     thien phu: can {need} tuong key {key5} lam nguyen lieu')
        return pb.enc_common_vector()
    cost = _items(r['material_star_up'])
    if not econ.can_pay(player, items=cost):
        g.log(f'     thien phu: thieu {cost} de thuc tinh')
        return pb.enc_common_vector()
    rec = econ.pay(player, items=cost)
    gone = {int(m['id']) for m in mats}
    player['heroes'] = [x for x in player['heroes'] if int(x['id']) not in gone]
    t['star'] += 1
    t['addLevel'] += int(r['add_level_star'])
    _spend(t, cost)
    g.save_player(player)
    g.log(f'     thien phu: tuong {h["id"]} thuc tinh {t["star"]} sao, gioi han cap +{t["addLevel"]}')
    return pb.enc_common_vector(a_long=[t['star']] + rec)

def h_select_table(g, player, a, s_):
    if len(a) < 2:
        return pb.enc_common_vector()
    h = _hero(player, a[0])
    tid = int(a[1])
    tb, fee_change, _ = tables()
    if not unlocked(h) or tid not in tb:
        return pb.enc_common_vector()
    t = _st(h)
    rec = []
    if t['table'] == tid:
        return pb.enc_common_vector(a_long=_status_head(h))
    if t['changed']:
        if not econ.can_pay(player, gem=fee_change):
            return pb.enc_common_vector()
        rec = econ.pay(player, gem=fee_change)
    t['table'] = tid
    t['changed'] = 1
    t['skills'] = [0] * 5
    g.save_player(player)
    g.log(f'     thien phu: tuong {h["id"]} chon bang {tid}')
    return pb.enc_common_vector(a_long=_status_head(h) + rec)

def h_select_skill(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not unlocked(h):
        return pb.enc_common_vector()
    t = _st(h)
    tb, _, _ = tables()
    lots = tb.get(t['table'])
    want = [int(x) for x in a[1:6]] + [0] * (5 - len(a[1:6]))
    if not lots:
        return pb.enc_common_vector(a_long=t['skills'])
    for k in range(5):
        sid = want[k]
        if sid and (k + 1 > t['star'] or sid not in lots[k]):
            g.log(f'     thien phu: o {k + 1} khong chon duoc skill {sid}')
            return pb.enc_common_vector(a_long=t['skills'])
    t['skills'] = want
    g.save_player(player)
    return pb.enc_common_vector(a_long=want)

def h_reset(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not unlocked(h) or not h.get('talent'):
        return pb.enc_common_vector()
    _, _, fee_reset = tables()
    if not econ.can_pay(player, gem=fee_reset):
        return pb.enc_common_vector()
    t = h['talent']
    rec = econ.pay(player, gem=fee_reset)
    back = [(econ.MAT, 1, int(k), int(n)) for k, n in t['spent'].items() if int(n) > 0]
    rec += econ.grant(player, back)
    h.pop('talent', None)
    lv_cap = econ.hero_level_cap(h)
    if int(h.get('level', 1)) > lv_cap:
        h['level'] = lv_cap
    g.save_player(player)
    g.log(f'     thien phu: cai lai tuong {h["id"]}, hoan {back}')
    return pb.enc_common_vector(a_long=rec)


def bonus_for(h):
    out = {'atk': 0, 'armor': 0, 'hp': 0, 'speed': 0}
    t = h.get('talent')
    if not t or not unlocked(h) or not t.get('table'):
        return out
    r = rows().get(int(t.get('level', 1)))
    for p in (gd.jlist(r['point_level_data']) if r else []):
        if len(p) >= 2 and p[0] in STAT_KEY:
            out[STAT_KEY[p[0]]] += p[1]
    return out


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((1900, 'h_status'), (1901, 'h_level_up'), (1902, 'h_star_up'),
                      (1903, 'h_select_table'), (1904, 'h_select_skill'), (1905, 'h_reset')):
        g.HANDLERS[sid] = m(name)
