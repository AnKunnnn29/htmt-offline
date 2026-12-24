# -*- coding: utf-8 -*-
"""origin.py - Hoi tho nguyen thuy (Origin Breath, Khu vuc dac biet -> nut ORIGIN_BREATH).

Client Lua (OBOriginBreathScene / Canvas / SkillPopup / HeroesViewPopup):
  1040 INFO         -> LCV v0 [cap, exp, expCanLenCap (0 = toi da), kyNangBiDong, kyNangChuDong]
                         v1 aLong nhom 4 [heroKey, sao, cap, exp dong gop] (popup xem tuong theo he)
  1041 UP_LEVEL     -> client goi lai 1040/1043/1044 + 207 (noi dung bo qua)
  1042 SKILL_SELECT [loai (1 chu dong, 2 bi dong), skillId]
  1043 SKILL_LIST   -> LCV v0 chu dong [skill, capMo, ...], v1 bi dong [skill, capMo, ...]
  1044 DETAIL_CLASS -> LCV moi dong [chiSo, giaTri, chiSo, giaTri]; client hien '+giaTri' (aLong[1], aLong[3]),
                       dong le = cap ke tiep (an khi cap toi da); 10 dong = 5 he nghe x (hien tai, cap sau).
Chi so moi cap KHONG co trong client (luat nam o server goc): client chi hien '+aLong[1]' / '+aLong[3]'
(nhan Cong / HP co dinh trong prefab, gia tri mau cua prefab = +21356 -> so cong thang hang chuc nghin).
Luat dat:
  - exp = tong (sao^2 * 10 + cap) cua moi tuong so huu; len cap L+1 can tong exp >= 300 * L * (L+1) / 2; toi da 30.
  - moi cap: +ATK_PER_LV Cong va +HP_PER_LV HP (cong thang) cho toan bo tuong (moi nghe nhu nhau).
  - ky nang THAT (db_hero_skill__30172 500000..500023, db_ob_skill_config):
      chu dong 500000..500011 = Da / Sam Set / Suong Mu, bac [1]..[4]
      bi dong  500012..500023 = Nuoc / Gio / Lua, bac [1]..[4]; bac k mo o cap UNLOCK[k].
    Bi dong Thu/Mau/Cong % cong vao tuong (hero_bonus); bi dong khac + chu dong chay trong tran (battle.py:
    _origin_round_start / calc_damage). ST DOT / Giam ST DOT chi luu (engine chua co DOT).
"""
import pbwire as pb

MAX_LEVEL = 30
EXP_STEP = 300
ATK_PER_LV = 700
HP_PER_LV = 7000
UNLOCK = [1, 10, 20, 30]                       # cap mo bac ky nang [1]..[4]
ACTIVE = [(500000 + 3 * t + k, UNLOCK[t]) for t in range(4) for k in range(3)]
PASSIVE = [(500012 + 3 * t + k, UNLOCK[t]) for t in range(4) for k in range(3)]
# bi dong co chi so phang: skill -> (% cong, % thu, % mau)
PASSIVE_PCT = {500012: (0, 15, 0), 500013: (0, 0, 15), 500014: (10, 0, 0)}


def state(pl):
    o = pl.setdefault('origin', {})
    o.setdefault('level', 1)
    # save cu dung id ky nang muon tam (300000/400xxx/999994) -> chuyen ve ky nang that bac [1]
    if int(o.get('active', 0)) not in [x for x, _ in ACTIVE]:
        o['active'] = ACTIVE[0][0]
    if int(o.get('passive', 0)) not in [x for x, _ in PASSIVE]:
        o['passive'] = PASSIVE[0][0]
    return o

def hero_exp(h):
    return int(h.get('star', 1)) ** 2 * 10 + int(h.get('level', 1))

def total_exp(pl):
    return sum(hero_exp(h) for h in pl['heroes'])

def need(level):
    return 0 if level >= MAX_LEVEL else EXP_STEP * level * (level + 1) // 2


def h_info(g, pl, a, s):
    o = state(pl)
    heroes = []
    for h in pl['heroes']:
        heroes += [int(h['heroId']), int(h.get('star', 1)), int(h.get('level', 1)), hero_exp(h)]
    return g._lcv(([o['level'], total_exp(pl), need(o['level']), o['passive'], o['active']], []), (heroes, []))

def h_up(g, pl, a, s):
    o = state(pl)
    if o['level'] < MAX_LEVEL and total_exp(pl) >= need(o['level']):
        o['level'] += 1
        g.save_player(pl)
        g.log(f'     hoi tho nguyen thuy: cap {o["level"]}')
    return pb.enc_common_vector(a_long=[o['level']])

def h_skill_list(g, pl, a, s):
    flat = lambda lst: [x for sk, lv in lst for x in (sk, lv)]
    return g._lcv((flat(ACTIVE), []), (flat(PASSIVE), []))

def h_select(g, pl, a, s):
    o = state(pl)
    if len(a) >= 2:
        t, sk = int(a[0]), int(a[1])
        lst = ACTIVE if t == 1 else PASSIVE
        ok = [x for x, lv in lst if lv <= o['level']]
        if sk in ok:
            o['active' if t == 1 else 'passive'] = sk
            g.save_player(pl)
    return pb.enc_common_vector(a_long=[o['active'], o['passive']])

def h_detail(g, pl, a, s):
    lv = state(pl)['level']
    nx = min(lv + 1, MAX_LEVEL)
    # OBOriginBreathCanvas.setDataDetail: vector 2i = hien tai, 2i+1 = cap sau, cho TUNG he nghe (5 dong tren UI).
    # Thieu vector -> dong do giu chu mau cua prefab (+21356). Luat tu dat ap dung chung cho moi nghe.
    cur = ([0, ATK_PER_LV * lv, 2, HP_PER_LV * lv], [])
    nxt = ([0, ATK_PER_LV * nx, 2, HP_PER_LV * nx], [])
    return g._lcv(*[r for _ in range(5) for r in (cur, nxt)])


def hero_bonus(pl, h):
    o = pl.get('origin')
    if not o:
        return None
    import battle
    lv = int(o.get('level', 1))
    sk = int(o.get('passive', 0))
    pa, pd, ph = PASSIVE_PCT.get(sk, (0, 0, 0))
    if sk not in [p for p, l in PASSIVE if l <= lv]:
        pa = pd = ph = 0
    base = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
    return {'atk': ATK_PER_LV * lv + int(base.atk * pa / 100), 'hp': HP_PER_LV * lv + int(base.hp_max * ph / 100),
            'armor': int(base.armor * pd / 100), 'speed': 0}


# bi dong chi so phu -> PointModel id, don vi db (0.1%) (Thu/Mau/Cong % da cong qua hero_bonus)
PASSIVE_POINTS = {500015: {10: 250},     # Xuyen thu 25%
                  500016: {5: 500},      # ST ky nang 50%
                  500017: {1107: 200},   # ST DOT 20%
                  500018: {58: 350},     # Giam ST DOT 35%
                  500019: {50: 500},     # Giam ST chi mang 50%
                  500020: {95: 350},     # Khang xuyen thu 35%
                  500021: {1100: 150},   # Xuyen mien chong 15%
                  500022: {11: 250},     # Mien chong 25% (giam kha nang bi khong che)
                  500023: {12: 200}}     # Giam ST 20%

def unlocked(pl):
    o = state(pl)
    lv = int(o['level'])
    act = int(o['active']) if int(o['active']) in [x for x, l in ACTIVE if l <= lv] else 0
    pas = int(o['passive']) if int(o['passive']) in [x for x, l in PASSIVE if l <= lv] else 0
    return act, pas

def apply_battle(pl, h, u):
    """Gan ky nang chu dong da chon (va da mo) vao Unit cua doi nguoi choi (battle.team_from_player)."""
    u.origin_active = unlocked(pl)[0]

def extra_points(pl, h):
    """Chi so phu cua bi dong dang chon (battle.extra_points: vao tran + bang chi tiet tuong)."""
    if not pl.get('origin'):
        return {}
    return dict(PASSIVE_POINTS.get(unlocked(pl)[1], {}))


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((1040, 'h_info'), (1041, 'h_up'), (1042, 'h_select'), (1043, 'h_skill_list'), (1044, 'h_detail')):
        g.HANDLERS[sid] = m(name)
