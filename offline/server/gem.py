# -*- coding: utf-8 -*-
"""gem.py - Bua / An chu (Co Ngu, Seal): kham 6 o cho moi tuong, dieu khac (trieu hoi), ban, 4 bo luu san.

Client Lua (GemDataSender, SealCreationPopup, SealEquipPopup, GemSlotUI):
  900 GEM_LIST [id...]?   -> LCV moi an: aLong [id, uidTuongDangMac|0, bo(db_set_name), nghe(server 1..5), pham, o]
                              aString [chiSoGoc "id,gt,id,gt", ""]. Nghe server -> client: 1->2 mage, 2->5 warrior,
                              3->4 priest, 4->3 ranger, 5->1 assassin (ConvertClassFromServeToClient).
  901 GEM_EQUIP [uid, an, o 1..6]  -> CV [uid]          (client goi lai 900)
  902 GEM_AUTO_EQUIP [uid]          -> CV [6 an]
  903 GEM_UN_EQUIP [an...]          -> CV [uid]
  905 GEM_SELL [an...]              -> RECEIVED
  907 GEM_SUMMON [so, daPham, theNghe, banVe] -> LCV v0 RECEIVED, v1.. an moi (cung dang 900)
       phi moi an: db_material_number_require (150 Da tho 60000, 2500 Bui ma thuat 3, 1000 Da cuong hoa 2)
       + moi nguyen lieu tuy chon 1 cai/an: da pham 60001..60005, the nghe 60011..60015, ban ve 60100+bo.
  1724 SAVE_SET_STATUS [uid] / 1725 UPDATE [uid, bo, ten] / 1726 SELECT [uid, bo]
       -> CV aLong [boHienTai, 24 an (4 bo x 6 o)], aString [4 ten bo]
Client chi cho kham an cung nghe voi tuong (GemSlotUI). Bo: du `set` an cung bo -> data_effect; ban (Cuc) co
data_effect2 cho du 4 an (data_effect cho 2). Diem: 0 cong, 1 thu, 2 mau, 3 toc (so); 100/101/102 = % cong/thu/mau x10.
"""
import json, os, random
import econ, gamedata as gd
import pbwire as pb

SLOTS, SETS = 6, 4
CARD0, BLUEPRINT0 = 60010, 60100            # the nghe 60011..60015 -> nghe 1..5; ban ve 60100 + bo
QUALITY_STONES = {                            # mo ta vat pham: ti le pham
    60001: {2: 90, 3: 9, 4: 1}, 60002: {3: 89, 4: 10.5, 5: 0.5}, 60003: {3: 78, 4: 21, 5: 1},
    60004: {4: 39, 5: 60, 6: 1}, 60005: {6: 100}}
BASE_RATES = {1: 50, 2: 32, 3: 13, 4: 4, 5: 1}
# Chi so goc moi an (theo mo ta ban goc): du 4 chi so co ban (Cong/Thu/Mau/Toc) + so dong THEM = pham
# (1 Bac .. 6 Do = 6 dong), dong them rut tu % va chi so phu. Gia tri = toi da (pham Do) x he so pham x 0.6..1.0.
# Don vi theo db_point_view: so thuong; % va chi so phu 0.1% (Chinh xac/Chan/Chi mang/ST chi mang 0.05%).
GEM_VER = 2
Q_FACTOR = {1: 0.3, 2: 0.45, 3: 0.6, 4: 0.75, 5: 0.9, 6: 1.0}
BASE_LINES = [(0, 6000), (1, 300), (2, 60000), (3, 40)]           # Cong, Thu, Mau, Toc
EXTRA_LINES = [  # (pointId, toi da o pham Do, trong so)
    (100, 120, 4), (101, 120, 3), (102, 120, 4), (103, 60, 2),   # % Cong/Thu/Mau/Toc
    (5, 150, 2), (8, 200, 2), (9, 300, 2), (10, 120, 2), (95, 120, 2), (1104, 100, 2), (50, 100, 2),
    (11, 100, 2), (1100, 100, 2), (12, 60, 1), (13, 60, 1), (6, 200, 1), (7, 200, 1), (72, 60, 1),
    (52, 100, 1), (98, 40, 1)]
SELL_GOLD = 5000
CLASS_ID = {'mage': 1, 'warrior': 2, 'priest': 3, 'ranger': 4, 'assassin': 5}
_c = {}


def _txt(name):
    p = os.path.join(gd.TXT, name)
    return open(p, encoding='utf-8').read() if os.path.exists(p) else None

def sets():
    if 'sets' not in _c:
        raw = _txt('db_set_name')
        out = {}
        for r in json.loads(raw or '[]'):
            e1 = json.loads(r['data_effect'] or '[]')
            e2 = json.loads(r['data_effect2'] or '[]')
            n = int(r['set'])
            out[int(r['id'])] = {'name': r['name'], 'release': int(r['release']),
                                 'need': n // 2 if e2 else n, 'need2': n if e2 else 0,
                                 'p1': e1[0]['point'] if e1 else [], 'p2': e2[0]['point'] if e2 else []}
        _c['sets'] = out
    return _c['sets']

def cost_per_gem():
    if 'cost' not in _c:
        raw = _txt('db_material_number_require')
        _c['cost'] = {int(r['id_material']): int(r['number_require']) for r in json.loads(raw or '[]')} or \
            {60000: 150, 3: 2500, 2: 1000}
    return _c['cost']


def roll_base(q, rng=random):
    qf = Q_FACTOR.get(int(q), 1.0)
    base = []
    for pid, mx in BASE_LINES:
        base += [pid, max(1, int(mx * qf * rng.uniform(0.6, 1.0)))]
    pool = list(EXTRA_LINES)
    for _ in range(min(int(q), len(pool))):
        pick = rng.choices(range(len(pool)), weights=[w for _, _, w in pool])[0]
        pid, mx, _ = pool.pop(pick)
        base += [pid, max(1, int(mx * qf * rng.uniform(0.6, 1.0)))]
    return base

def gems(pl):
    G = pl.setdefault('gems', {'next': 1, 'items': {}})
    for gid, g in G['items'].items():             # an tao theo quy tac cu -> sinh lai chi so (co dinh theo ma an)
        if g.get('v') != GEM_VER:
            g['base'] = roll_base(g['q'], random.Random('gem-%s-%s' % (pl.get('userId', 0), gid)))
            g['v'] = GEM_VER
    return G

def _gem_cv(gid, g):
    base = ','.join(str(x) for x in g['base'])
    return ([int(gid), int(g.get('hero', 0)), g['set'], g['cls'], g['q'], int(g.get('slot', 0))], [base, ''])

def _hero(pl, uid):
    return next((h for h in pl['heroes'] if int(h['id']) == int(uid)), None)

def _hero_cls(h):
    return CLASS_ID.get(str(gd.heroes().get(str(h['heroId']), {}).get('class', '')).lower(), 0)

def gemsets(h):
    gs = h.setdefault('gemsets', {})
    gs.setdefault('cur', 1)
    gs.setdefault('sets', [[0] * SLOTS for _ in range(SETS)])
    gs.setdefault('names', ['Bo %d' % (i + 1) for i in range(SETS)])
    return gs

def equipped(h):
    gs = h.get('gemsets')
    return list(gs['sets'][gs['cur'] - 1]) if gs else [0] * SLOTS

def _sync(pl):
    """Cap nhat gem.hero/slot theo bo hien tai cua moi tuong."""
    items = gems(pl)['items']
    for g in items.values():
        g['hero'], g['slot'] = 0, 0
    for h in pl['heroes']:
        if h.get('gemsets'):
            for k, gid in enumerate(equipped(h)):
                g = items.get(str(gid))
                if g:
                    g['hero'], g['slot'] = int(h['id']), k + 1


# ------------------------------------------------------------------ handlers
def h_list(g_, pl, a, s):
    items = gems(pl)['items']
    want = {str(x) for x in a if x > 0}
    rows = [_gem_cv(k, v) for k, v in sorted(items.items(), key=lambda kv: int(kv[0]))
            if not want or k in want]
    return g_._lcv(*rows)

def _put(pl, h, gid, slot):
    gs = gemsets(h)
    for other in pl['heroes']:                         # an chi o 1 tuong (bo hien tai)
        if other is not h and other.get('gemsets'):
            cur = other['gemsets']['sets'][other['gemsets']['cur'] - 1]
            for k in range(SLOTS):
                if cur[k] == gid:
                    cur[k] = 0
    cur = gs['sets'][gs['cur'] - 1]
    for k in range(SLOTS):
        if cur[k] == gid:
            cur[k] = 0
    cur[slot - 1] = gid

def h_equip(g_, pl, a, s):
    if len(a) < 3:
        return pb.enc_common_vector()
    h, gid, slot = _hero(pl, a[0]), int(a[1]), int(a[2])
    gem = gems(pl)['items'].get(str(gid))
    if not h or not gem or not 1 <= slot <= SLOTS:
        return pb.enc_common_vector()
    _put(pl, h, gid, slot)
    _sync(pl); g_.save_player(pl)
    return pb.enc_common_vector(a_long=[int(h['id'])])

def _score(gem):
    return gem['q'] * 1000 + gem['set']

def h_auto(g_, pl, a, s):
    h = _hero(pl, a[0] if a else 0)
    if not h:
        return pb.enc_common_vector()
    cls = _hero_cls(h)
    items = gems(pl)['items']
    free = [(k, v) for k, v in items.items() if v['cls'] == cls and int(v.get('hero', 0)) in (0, int(h['id']))]
    free.sort(key=lambda kv: -_score(kv[1]))
    # uu tien bo dong nhat nhieu an nhat trong 6 an tot nhat
    pick = [int(k) for k, v in free[:SLOTS]]
    gs = gemsets(h)
    gs['sets'][gs['cur'] - 1] = (pick + [0] * SLOTS)[:SLOTS]
    _sync(pl); g_.save_player(pl)
    return pb.enc_common_vector(a_long=equipped(h))

def h_unequip(g_, pl, a, s):
    uid = 0
    ids = {int(x) for x in a}
    for h in pl['heroes']:
        if h.get('gemsets'):
            cur = h['gemsets']['sets'][h['gemsets']['cur'] - 1]
            for k in range(SLOTS):
                if cur[k] in ids:
                    cur[k] = 0
                    uid = int(h['id'])
    _sync(pl); g_.save_player(pl)
    return pb.enc_common_vector(a_long=[uid])

def h_sell(g_, pl, a, s):
    items = gems(pl)['items']
    gold = 0
    for x in a:
        gem = items.get(str(int(x)))
        if gem and not gem.get('hero'):
            gold += SELL_GOLD * gem['q']
            items.pop(str(int(x)))
            for h in pl['heroes']:                       # xoa khoi cac bo luu
                if h.get('gemsets'):
                    for st in h['gemsets']['sets']:
                        for k in range(SLOTS):
                            if st[k] == int(x):
                                st[k] = 0
    rec = econ.grant(pl, [(econ.GOLD, gold)]) if gold else []
    g_.save_player(pl)
    return pb.enc_common_vector(a_long=rec)

def _roll_quality(stone):
    rates = QUALITY_STONES.get(stone, BASE_RATES)
    ks = list(rates)
    return random.choices(ks, weights=[rates[k] for k in ks])[0]

def make_gem(pl, q=None, cls=None, st=None, stone=0):
    q = q or _roll_quality(stone)
    rel = [k for k, v in sets().items() if v['release']]
    st = st if st in sets() else random.choice(rel)
    cls = cls if cls in range(1, 6) else random.randint(1, 5)
    base = roll_base(q)
    G = gems(pl)
    gid = G['next']; G['next'] += 1
    G['items'][str(gid)] = {'set': st, 'cls': cls, 'q': q, 'base': base, 'hero': 0, 'slot': 0, 'v': GEM_VER}
    return gid

def h_summon(g_, pl, a, s):
    n = 10 if a and int(a[0]) >= 10 else 1
    opt = [int(x) for x in a[1:4]] + [0, 0, 0]
    stone, card, bp = opt[0], opt[1], opt[2]
    cost = {k: v * n for k, v in cost_per_gem().items()}
    for it in (stone, card, bp):
        if it > 0:
            cost[it] = cost.get(it, 0) + n
    if stone and stone not in QUALITY_STONES or card and not 60011 <= card <= 60015 \
            or bp and (bp - BLUEPRINT0) not in sets():
        return g_._lcv()
    if not econ.can_pay(pl, items=cost):
        g_.log(f'     an chu: thieu nguyen lieu {cost}')
        return g_._lcv()
    rec = econ.pay(pl, items=cost)
    new = [make_gem(pl, stone=stone, cls=(card - CARD0) if card else None,
                    st=(bp - BLUEPRINT0) if bp else None) for _ in range(n)]
    g_.save_player(pl)
    g_.log(f'     an chu: dieu khac {n} -> {new}')
    items = gems(pl)['items']
    return g_._lcv((rec, []), *[_gem_cv(i, items[str(i)]) for i in new])

def _set_cv(h):
    gs = gemsets(h)
    flat = [x for st in gs['sets'] for x in st]
    return pb.enc_common_vector(a_long=[gs['cur']] + flat, a_string=list(gs['names']))

def h_set_status(g_, pl, a, s):
    h = _hero(pl, a[0] if a else 0)
    return _set_cv(h) if h else pb.enc_common_vector()

def h_set_update(g_, pl, a, s):
    h = _hero(pl, a[0] if a else 0)
    if not h:
        return pb.enc_common_vector()
    k = int(a[1]) if len(a) > 1 else 1
    if 1 <= k <= SETS and s:
        gemsets(h)['names'][k - 1] = s[0][:24]
        g_.save_player(pl)
    return _set_cv(h)

def h_set_select(g_, pl, a, s):
    h = _hero(pl, a[0] if a else 0)
    if not h:
        return pb.enc_common_vector()
    k = int(a[1]) if len(a) > 1 else 1
    gs = gemsets(h)
    if 1 <= k <= SETS:
        gs['cur'] = k
        for gid in gs['sets'][k - 1]:                    # an dang o tuong khac -> chuyen sang
            if gid:
                _put(pl, h, gid, gs['sets'][k - 1].index(gid) + 1)
        _sync(pl); g_.save_player(pl)
    return _set_cv(h)


# ------------------------------------------------------------------ tran dau
def _all_points(pl, h):
    """Tong {pointId: giaTri} cua an dang kham: chi so goc tung an + hieu ung bo.
    Bo thuong: du `set` an -> data_effect. Bo (Cuc): du 2 -> data_effect, du 4 -> data_effect2 (THAY THE moc 2,
    data_effect2 lap lai chi so moc 2 voi gia tri cao hon nen khong cong don)."""
    if not h.get('gemsets'):
        return {}
    items = gems(pl)['items']
    out, cnt = {}, {}
    def add(k, v):
        out[int(k)] = out.get(int(k), 0) + int(v)
    for gid in equipped(h):
        gem = items.get(str(gid))
        if not gem:
            continue
        for k, v in zip(gem['base'][::2], gem['base'][1::2]):
            add(k, v)
        cnt[gem['set']] = cnt.get(gem['set'], 0) + 1
    for st, n in cnt.items():
        info = sets().get(st)
        if not info:
            continue
        if info['need2'] and n >= info['need2']:
            pts = info['p2']
        elif n >= info['need']:
            pts = info['p1']
        else:
            pts = []
        for k, v in zip(pts[::2], pts[1::2]):
            add(k, v)
    return out

def hero_bonus(pl, h):
    """Cong/Thu/Mau/Toc (so) va % Cong/Thu/Mau/Toc (100..103, don vi 0.1%)."""
    pts = _all_points(pl, h)
    if not pts:
        return None
    import battle
    base = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
    g = lambda k: pts.get(k, 0)
    return {'atk': g(0) + int(base.atk * g(100) / 1000), 'armor': g(1) + int(base.armor * g(101) / 1000),
            'hp': g(2) + int(base.hp_max * g(102) / 1000), 'speed': g(3) + int(base.speed * g(103) / 1000)}

def extra_points(pl, h):
    """Chi so phu (Xuyen thu, Chi mang, Hut mau, Mien chong...) -> battle.POINT_MODS."""
    return {k: v for k, v in _all_points(pl, h).items() if k not in (0, 1, 2, 3, 100, 101, 102, 103)}


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((900, 'h_list'), (901, 'h_equip'), (902, 'h_auto'), (903, 'h_unequip'), (905, 'h_sell'),
                      (907, 'h_summon'), (1724, 'h_set_status'), (1725, 'h_set_update'), (1726, 'h_set_select')):
        g.HANDLERS[sid] = m(name)
