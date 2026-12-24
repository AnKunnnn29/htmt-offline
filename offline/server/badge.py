# -*- coding: utf-8 -*-
"""badge.py - Huy hieu (Profile & Badge: PABPopupListBadge / PABPanelAccount, db_badge).

Client (Lua):
  370 BADGE_INFO [userId]      -> CV aLong cap [id, cap] cho TUNG o deo (id 0 = o trong).
       PABPopupListBadge.setSlotData lap theo so o tren prefab va doc lstSlotData:getAt(i) -> phai du so o.
  371 BADGE_LIST               -> CV aLong cap [id, cap] cac huy hieu da mo.
  372 BADGE_EQUIP [id, oSo]    -> (id 0 = thao) CV aLong cap [id, cap] cho tung o (nhu 370).
  373 BADGE_UP_STAR [id]       -> CV aLong [id, capMoi, RECEIVED...]; cap 0 -> 1 = mo khoa.
       Gia: item_unlock (cap [maVatPham, so]) phan tu thu `cap hien tai` (PABPopupUpgradeBadge).
db_badge.effects[cap-1] = {faction, clazz, point:[id, gt, ...]} - moi huy hieu DA SO HUU ap cho moi tuong khop he/nghe.
"""
import json
import econ, gamedata as gd
import pbwire as pb

SLOTS = 6
_c = {}


def badges():
    if 'b' not in _c:
        out = {}
        for r in gd.table('db_badge'):
            try:
                eff = json.loads(r.get('effects') or '[]')
                cost = json.loads(r.get('item_unlock') or '[]')
            except Exception:
                continue
            out[int(r['id'])] = {'id': int(r['id']), 'name': r.get('name', ''), 'eff': eff,
                                 'cost': [(int(cost[i]), int(cost[i + 1])) for i in range(0, len(cost) - 1, 2)]}
        _c['b'] = out
    return _c['b']

def max_level(bid):
    b = badges().get(int(bid))
    return len(b['eff']) if b else 0

def state(pl):
    st = pl.setdefault('badge', {})
    st.setdefault('own', {})
    sl = st.setdefault('slots', [])
    while len(sl) < SLOTS:
        sl.append(0)
    return st

def _slot_longs(pl):
    st = state(pl)
    out = []
    for bid in st['slots'][:SLOTS]:
        out += [int(bid), int(st['own'].get(str(bid), 0)) if bid else 0]
    return out

def h_info(g, pl, a, s):
    return pb.enc_common_vector(a_long=_slot_longs(pl))

def h_list(g, pl, a, s):
    out = []
    for k, lv in sorted(state(pl)['own'].items(), key=lambda x: int(x[0])):
        if lv > 0:
            out += [int(k), int(lv)]
    return pb.enc_common_vector(a_long=out)

def h_equip(g, pl, a, s):
    st = state(pl)
    if len(a) >= 2:
        bid, idx = int(a[0]), int(a[1])
        if 0 <= idx < SLOTS and (bid == 0 or st['own'].get(str(bid), 0) > 0):
            if bid:
                st['slots'] = [0 if x == bid else x for x in st['slots']]
            st['slots'][idx] = bid
            g.save_player(pl)
            g.log(f'     huy hieu: o {idx} <- {bid}')
    return pb.enc_common_vector(a_long=_slot_longs(pl))

def h_upstar(g, pl, a, s):
    st = state(pl)
    if not a:
        return pb.enc_common_vector()
    bid = int(a[0])
    b = badges().get(bid)
    lv = int(st['own'].get(str(bid), 0))
    if not b or lv >= max_level(bid) or lv >= len(b['cost']):
        return pb.enc_common_vector()
    item, n = b['cost'][lv]
    if not econ.can_pay(pl, items={item: n}):
        g.log(f'     huy hieu {bid}: thieu vat pham {item} x{n}')
        return pb.enc_common_vector()
    rec = econ.pay(pl, items={item: n})
    st['own'][str(bid)] = lv + 1
    g.save_player(pl)
    g.log(f'     huy hieu {bid}: cap {lv} -> {lv + 1}')
    return pb.enc_common_vector(a_long=[bid, lv + 1] + g.merge_received(rec))

def unlock_all(pl):
    """Mo khoa moi huy hieu o cap toi da."""
    st = state(pl)
    for bid in badges():
        st['own'][str(bid)] = max_level(bid)

# ------------------------------------------------------------------ chi so cho tuong
def _points(pl, h):
    st = pl.get('badge')
    if not st:
        return {}
    import artifact
    hr = gd.heroes().get(str(h['heroId']), {})
    fac = artifact.FACTION.get(str(hr.get('type', '')).lower(), 0)
    cls = artifact.CLASS.get(str(hr.get('class', '')).lower(), 0)
    # cung he/nghe + cung bo huy hieu -> cung ket qua (207 dung lai cho ca 300 tuong)
    own = st.get('own', {})
    mk = (fac, cls, tuple(sorted((str(k), int(v)) for k, v in own.items())))
    memo = _MEMO
    if mk in memo:
        return dict(memo[mk])
    if len(memo) > 64:
        memo.clear()
    tot = {}
    # Chi can SO HUU huy hieu la moi tuong duoc cong (khong can deo vao o).
    for bid, lv in own.items():
        b = badges().get(int(bid))
        lv = int(lv)
        if not b or lv <= 0:
            continue
        e = b['eff'][min(lv, len(b['eff'])) - 1]
        if int(e.get('faction', 0) or 0) not in (0, fac) or int(e.get('clazz', 0) or 0) not in (0, cls):
            continue
        p = e.get('point') or []
        for k, v in zip(p[::2], p[1::2]):
            tot[int(k)] = tot.get(int(k), 0) + v
    memo[mk] = dict(tot)
    return tot

_MEMO = {}

def hero_bonus(pl, h):
    tot = _points(pl, h)
    if not tot:
        return None
    import battle
    base = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
    g = lambda k: tot.get(k, 0)
    return {'atk': g(0) + int(base.atk * g(100) / 1000), 'armor': g(1) + int(base.armor * g(101) / 1000),
            'hp': g(2) + int(base.hp_max * g(102) / 1000), 'speed': g(3) + int(base.speed * g(103) / 1000)}

def extra_points(pl, h):
    return {k: v for k, v in _points(pl, h).items() if k not in (0, 1, 2, 3, 100, 101, 102, 103)}


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((370, 'h_info'), (371, 'h_list'), (372, 'h_equip'), (373, 'h_upstar')):
        g.HANDLERS[sid] = m(name)
