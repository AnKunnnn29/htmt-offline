# -*- coding: utf-8 -*-
"""lucky.py - Vong quay may man (LuckySpinScene: tab thuong + tab sieu cap; SuperLuckySpinScene).
Tab sieu cap da doi thanh VONG QUAY BAO VAT VIP DO (54 ma, lam moi 10 KC) - xem CONF[1].

Service (LuckySpinScene.ProcessKEvent @0x204d1xx, bang nhay 319..325 @0xd21fd2):
  319 LUCKY_STATUS / 344 SUPER_LUCKY_STATUS  req [] -> LCV
        v0.aLong  = [xu cho 1 lan, xu cho 10 lan, giay toi lan doi qua tu dong, KC lam moi, gia 1 xu (KC)]
        v0.aString= [nhan nut 1 lan, nhan nut 10 lan]
        v1.aLong  = PREVIEW 8 o qua (phai dung 8 o, neu khong client bao loi)
        v2.aLong  = 8 trang thai o (1 = con hieu luc)
        v3.aString= 8 chuoi ti le (client them '%' vao mo ta o qua)  [tuy chon]
  320 LUCKY_REFRESH / 324 SUPER_LUCKY_REFRESH req [] -> CV [kim cuong]  (client gan GameContext gem)
  321 LUCKY_SPIN / 325 SUPER_LUCKY_SPIN req [so lan 1|10]
        -> LCV v0.aLong = [chi so o trung (0..7), *RECEIVED tat ca qua], v1.aLong = RECEIVED tru xu
  322 / 326 *_RECORD -> CV rong.   323 LUCKY_BUY_CHIP req [so xu] -> CV RECEIVED (PopupShowBonusEffect)
Xu: vat pham 10 'Xu vong quay' (thuong), 13 'Xu quay sieu cap' (sieu cap). Game khong co bang qua vong quay
-> danh sach qua, ti le, gia lam moi, gia xu deu do server tu dat.
"""
import random, time
import econ
import pbwire as pb

ITEM_CHIP, ITEM_SUPER_CHIP = 10, 13
CHIP_GEM = 20                     # gia 1 Xu vong quay
REFRESH_PERIOD = 3 * 3600         # tu doi bo qua sau moi 3 gio
SLOTS = 8

# (preview, trong so)
POOL_NORMAL = [
    ([1, 50000], 20), ([1, 150000], 10), ([3, 1, 1, 2000], 15), ([3, 1, 1, 6000], 6),
    ([3, 1, 2, 20], 12), ([3, 1, 2, 60], 5), ([3, 1, 3, 50], 12), ([3, 1, 3, 150], 5),
    ([3, 1, 14, 1], 10), ([3, 1, 15, 1], 3), ([2, 50], 6), ([2, 200], 1), ([3, 1, 13, 1], 3),
    ([3, 1, 19, 5], 8),
]
POOL_SUPER = [
    ([1, 500000], 16), ([1, 1500000], 6), ([3, 1, 1, 20000], 12), ([3, 1, 2, 200], 12),
    ([3, 1, 3, 500], 12), ([3, 1, 15, 1], 12), ([3, 1, 15, 3], 4), ([3, 1, 15, 10], 1),
    ([2, 300], 8), ([2, 1000], 2), ([3, 1, 19, 30], 10), ([3, 1, 14, 5], 10),
]
CONF = {
    0: {'key': 'normal', 'chip': ITEM_CHIP, 'pool': POOL_NORMAL, 'refresh_gem': 20, 'status': 319},
    # Tab Sieu cap = VONG QUAY BAO VAT VIP DO: moi o 1 bao vat do (6 sao hoac than khi 7..12 sao), lam moi re
    1: {'key': 'super', 'chip': ITEM_SUPER_CHIP, 'pool': None, 'refresh_gem': 10, 'status': 344, 'tran': 3},
}
# trong so theo sao (sao cao hiem hon)
TRAN_STAR_W = {6: 30, 7: 20, 8: 15, 9: 11, 10: 8, 11: 5, 12: 3}


def tran_ids():
    """Ma bao vat TRAN (hieu ung rieng cho tuong - hero_avatar), id < 10000; ban than khi = id + 10000."""
    import artifact
    it = artifact.items()
    return sorted(i for i, v in it.items() if i < 10000 and v['release']
                  and any(e.get('hero_avatar') for s in v['eff'].values() for e in s))

def red_ids():
    """Bao vat VIP DO: ten mau #FF4000 ('(Cuc)'), pham 6, da ra mat, id < 10000 (54 ma / 12 loai)."""
    import artifact
    it = artifact.items()
    return sorted(i for i, v in it.items() if i < 10000 and v['release'] and 'FF4000' in v['name'].upper())

def _roll_tran(rnd, ids=None):
    import artifact
    it = artifact.items()
    out = []
    for base in rnd.sample(ids or red_ids(), SLOTS):
        stars = [6] + ([7, 8, 9, 10, 11, 12] if base + 10000 in it and it[base + 10000]['release'] else [])
        s = rnd.choices(stars, weights=[TRAN_STAR_W[x] for x in stars])[0]
        out.append([[econ.ARTI, base if s == 6 else base + 10000, s, 1], TRAN_STAR_W[s]])
    return out

def _roll(c, rnd):
    return _roll_tran(rnd) if c.get('tran') else _roll_slots(c['pool'], rnd)


def _roll_slots(pool, rnd):
    left = list(pool)
    out = []
    while len(out) < SLOTS and left:
        tot = sum(w for _, w in left)
        x = rnd.uniform(0, tot)
        for i, (p, w) in enumerate(left):
            x -= w
            if x <= 0:
                out.append([list(p), w]); left.pop(i); break
        else:
            out.append([list(left[-1][0]), left[-1][1]]); left.pop()
    return out

def _wheel(player, kind):
    c = CONF[kind]
    st = player.setdefault('lucky', {}).setdefault(c['key'], {})
    now = int(time.time())
    if not st.get('slots') or now >= int(st.get('next', 0)) or st.get('v') != c.get('tran'):
        st['slots'] = _roll(c, random.Random())
        st['v'] = c.get('tran')
        st['next'] = now + REFRESH_PERIOD
    return st

def _rates(slots):
    tot = sum(w for _, w in slots)
    return [('%.1f' % (100.0 * w / tot)).rstrip('0').rstrip('.') for _, w in slots]

def status_lcv(g, player, kind):
    c = CONF[kind]
    st = _wheel(player, kind)
    v0 = [1, 10, max(1, int(st['next']) - int(time.time())), c['refresh_gem'], CHIP_GEM]
    preview = [x for p, _ in st['slots'] for x in p]
    return g._lcv((v0, ['x1', 'x10']), (preview, []), ([1] * SLOTS, []), ([], _rates(st['slots'])))


# ------------------------------------------------------------------ handler
def _status(g, player, kind):
    res = status_lcv(g, player, kind)
    g.save_player(player)
    return res

def _refresh(g, player, kind):
    c = CONF[kind]
    st = _wheel(player, kind)
    if econ.can_pay(player, gem=c['refresh_gem']):
        econ.pay(player, gem=c['refresh_gem'])
        st['slots'] = _roll(c, random.Random())
        st['next'] = int(time.time()) + REFRESH_PERIOD
        g.save_player(player)
        g.log(f'     vong quay {c["key"]}: lam moi (-{c["refresh_gem"]} KC)')
        g.push(c['status'], status_lcv(g, player, kind))
    return pb.enc_common_vector(a_long=[int(player.get('diamond', 0))])

def _spin(g, player, kind, a):
    c = CONF[kind]
    st = _wheel(player, kind)
    n = 10 if a and int(a[0]) >= 10 else 1
    if econ.count(player, c['chip']) < n:
        g.log(f'     vong quay {c["key"]}: thieu xu ({econ.count(player, c["chip"])}/{n})')
        return b''
    paid = econ.pay(player, items={c['chip']: n})
    rnd = random.Random()
    weights = [w for _, w in st['slots']]
    got, idx = [], 0
    for _ in range(n):
        idx = rnd.choices(range(len(st['slots'])), weights=weights)[0]
        got.append(st['slots'][idx][0])
    rec = econ.grant(player, econ.parse_preview([x for p in got for x in p]), g.new_hero)
    g.save_player(player)
    g.log(f'     vong quay {c["key"]} x{n}: o cuoi {idx}, qua {got}')
    return g._lcv(([idx] + rec, []), (paid, []))

def _buy_chip(g, player, a):
    n = max(1, int(a[0])) if a else 1
    cost = CHIP_GEM * n
    if not econ.can_pay(player, gem=cost):
        return pb.enc_common_vector()
    rec = econ.pay(player, gem=cost) + econ.grant(player, [(econ.MAT, 1, ITEM_CHIP, n)])
    g.save_player(player)
    g.log(f'     vong quay: mua {n} xu (-{cost} KC)')
    return pb.enc_common_vector(a_long=rec)


def register(g):
    import sys
    mod = lambda: sys.modules[__name__]
    gm = lambda: sys.modules['game']
    H = g.HANDLERS
    H[319] = lambda p, a, s: mod()._status(gm(), p, 0)
    H[344] = lambda p, a, s: mod()._status(gm(), p, 1)
    H[320] = lambda p, a, s: mod()._refresh(gm(), p, 0)
    H[324] = lambda p, a, s: mod()._refresh(gm(), p, 1)
    H[321] = lambda p, a, s: mod()._spin(gm(), p, 0, a)
    H[325] = lambda p, a, s: mod()._spin(gm(), p, 1, a)
    H[322] = lambda p, a, s: pb.enc_common_vector()
    H[326] = lambda p, a, s: pb.enc_common_vector()
    H[323] = lambda p, a, s: mod()._buy_chip(gm(), p, a)
