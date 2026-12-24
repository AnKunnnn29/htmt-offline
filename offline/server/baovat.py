# -*- coding: utf-8 -*-
"""baovat.py - Su kien "Trieu hoi Bao vat" (client ESL2SummonArtifact, EventConstants.EVENTS_SUMMON_ARTIFACT).
Ban "anh em" cua kiemsi.py: cung giao dien Triệu hồi giới hạn nhung thuong la Bao vat VIP Do + set trang bi VIP.

Duong vao: tab "Trieu hoi Bao vat" trong nhom su kien Skin (EVGSkinRoot, cung icon voi Kiem si);
kiemsi.config bat tab 20240107. ESL2SummonArtifactRoot.onStart -> GET /events/type/20240107/... (eventList
khac rong, urlNext = danh sach goi doi ve) -> 1055.

Giao thuc (giong 313/314/315 cua Kiem si, chi doi id):
  1055 SUMMON_ARTIFACT_INFO -> LCV
      v0 aLong [baoVatId, conLai, ...]  aString [moTa %s = so lan con lai toi bao hiem]
      v1 aLong [baoVatDaChon, demBaoHiem, baoHiemToiDa, maVe]
      v2 aLong [tiLe/10000 ...] aString [JSON mang PREVIEW]; muc 0 = bao vat mong muon (client thay phan tu
         thu 2 = id bao vat da chon); fillItems hien muc 1..6
      v3 aLong [toiDa moi bao vat ...]
  1056 SUMMON_ARTIFACT_CHOOSE [baoVatId] -> CV [baoVatId] (client goi lai 1055)
  1057 SUMMON_ARTIFACT_SUMMON [soLan] -> LCV v0 RECEIVED, v1 [demBaoHiem] (client goi lai 1055)
Goi doi ve (HTTP, ESL2PanelItemExchangeListArtifact - cung dinh dang Kiem si):
  /ev/baovat/packs/{eventId}/{uid}, /ev/baovat/buy/{eventId}/{uid}/{goi}/{times}
"""
import json, random
import econ, gamedata as gd

EVENT_TYPE = 20240107            # EventConstants.EVENTS_SUMMON_ARTIFACT
LIST_EVENT_ID = 10               # id trong events.EVENTS
NAME = 'Triệu hồi Bảo vật'
TICKET = 180                     # Ve Quay Bao Vat Dac Biet
ENSURE_MAX = 30                  # bao hiem 30 lan ra bao vat mong muon
WISH_RATE = 1500                 # 15% bao vat mong muon (6 sao)
OTHER_ART_RATE = 2500            # 25% chia deu cho cac bao vat VIP Do con lai
GEAR_RATE = 4000                 # 40% chia deu cho cac mon trang bi VIP (set tuong, pham 7)
ITEM_RATES = [                   # 20% con lai: vat pham (muc cuoi nhan phan du)
    ([3, 1, 59, 1], 500),        # Ruong Bao Vat Do VIP - tuy chon
    ([3, 1, 58, 1], 300),        # Ruong Bao Vat Do SS VIP - tuy chon
    ([3, 1, TICKET, 2], 400),    # 2 ve quay bao vat
    ([2, 1000], 300),            # 1000 kim cuong
    ([1, 2000000], None),        # 2 trieu vang (phan du)
]
PACKS = [(1, 270, 200), (2, 195, 150), (3, 125, 100), (4, 60, 50), (5, 23, 20), (6, 11, 10),
         (7, 5, 5), (8, 2, 2), (9, 1, 1)]
PACK_LIMIT = 999999
_c = {}


# ------------------------------------------------------------------ du lieu
def art_pool():
    """Bao vat VIP Do (ten #FF4000 '(Cuc)', 6 sao, da ra mat) - giong tab Sieu cap cua vong quay."""
    import lucky
    return list(lucky.red_ids())

def gear_pool():
    """Trang bi VIP: pham 7 co dong chi so rieng cho tuong (set mang ten tuong), xep theo set (id)."""
    if 'gear' not in _c:
        import equip
        _c['gear'] = sorted(int(e['id']) for e in equip.items().values()
                            if int(e['quality']) == 7 and any(p.get('hero_avatar') for p in e['points']))
    return _c['gear']

def state(pl):
    s = pl.setdefault('baovat', {})
    s.setdefault('wish', 0); s.setdefault('ensure', 0); s.setdefault('bought', {})
    p = art_pool()
    if int(s['wish']) not in p and p:
        s['wish'] = p[0]
    return s

def rewards(pl):
    """[(preview, tiLe)] - muc 0 la bao vat mong muon; muc 1..6 (hien tren man) = 3 bao vat + 3 trang bi VIP."""
    s = state(pl)
    wish = int(s['wish'])
    arts = [a for a in art_pool() if a != wish]
    gear = gear_pool()
    ea = OTHER_ART_RATE // max(1, len(arts))
    eg = GEAR_RATE // max(1, len(gear))
    rnd = random.Random(wish)                       # 6 o hien thi co dinh theo bao vat mong muon
    show_a = rnd.sample(arts, min(3, len(arts)))
    show_g = rnd.sample(gear, min(3, len(gear)))
    head = [([econ.ARTI, a, 6, 1], ea) for a in show_a] + [([econ.EQUIP, e, 1], eg) for e in show_g]
    rest = [([econ.ARTI, a, 6, 1], ea) for a in arts if a not in show_a] + \
           [([econ.EQUIP, e, 1], eg) for e in gear if e not in show_g]
    out = [([econ.ARTI, wish, 6, 1], WISH_RATE)] + head + rest
    used = sum(r for _, r in out)
    for prev, r in ITEM_RATES:
        r = r if r is not None else 10000 - used - sum(x for _, x in ITEM_RATES if x)
        out.append((prev, r))
    return out


# ------------------------------------------------------------------ protobuf
def h_info(g, pl, a, s):
    st = state(pl)
    rw = rewards(pl)
    p = art_pool()
    desc = 'Còn %s lần triệu hồi chắc chắn nhận được bảo vật mong muốn'
    g.save_player(pl)
    wl = []
    for x in p:
        wl += [x, 999]
    return g._lcv((wl, [desc]),
                  ([int(st['wish']), int(st['ensure']), ENSURE_MAX, TICKET], []),
                  ([r for _, r in rw], [json.dumps([prev for prev, _ in rw], separators=(',', ':'))]),
                  ([999] * len(p), []))

def h_choose(g, pl, a, s):
    aid = int(a[0]) if a else 0
    st = state(pl)
    if aid in art_pool():
        st['wish'] = aid
        g.save_player(pl)
        g.log(f'     bao vat: chon bao vat mong muon {aid}')
    import pbwire as pb
    return pb.enc_common_vector(a_long=[int(st['wish'])])

def roll(pl, n, rng=random):
    st = state(pl)
    rw = rewards(pl)
    prevs, weights = [p for p, _ in rw], [r for _, r in rw]
    got = []
    for _ in range(n):
        st['ensure'] = int(st['ensure']) + 1
        i = 0 if st['ensure'] >= ENSURE_MAX else rng.choices(range(len(prevs)), weights=weights, k=1)[0]
        if i == 0:
            st['ensure'] = 0
        got.append(prevs[i])
    return got

def h_summon(g, pl, a, s):
    n = int(a[0]) if a else 1
    n = 10 if n >= 10 else 1
    st = state(pl)
    if not econ.can_pay(pl, items={TICKET: n}):
        g.log(f'     bao vat: thieu ve ({econ.count(pl, TICKET)}/{n})')
        return g._lcv(([], []), ([int(st['ensure'])], []))
    rec = econ.pay(pl, items={TICKET: n})
    got = roll(pl, n)
    entries = []
    for p in got:
        entries += econ.parse_preview(p)
    rec += econ.grant(pl, entries, g.new_hero)
    g.save_player(pl)
    g.log(f'     bao vat x{n}: {got} | bao hiem {st["ensure"]}/{ENSURE_MAX}')
    return g._lcv((rec, []), ([int(st['ensure'])], []))


# ------------------------------------------------------------------ HTTP
def url_next(uid):
    return f'/ev/baovat/packs/{{eventId}}/{uid}'

def packs(g, pl):
    st = state(pl)
    uid = pl['userId']
    out = []
    for pid, num, price in PACKS:
        bought = int(st['bought'].get(str(pid), 0))
        out.append({'id': pid, 'fromItem': f'[13,{price}]', 'toItem': f'[3,1,{TICKET},{num}]',
                    'limit': PACK_LIMIT, 'remain': PACK_LIMIT - bought,
                    'sale': f'{num} Vé quay bảo vật' + (f' (tặng {num - price})' if num > price else ''),
                    'sumDesc': f'{price} Ruby',
                    'urlNext': f'/ev/baovat/buy/{{eventId}}/{uid}/{pid}/{{times}}'})
    return {'status': 0, 'list': out}

def buy(g, pl, pid, times):
    pack = {p[0]: p for p in PACKS}.get(pid)
    times = max(1, min(int(times), 100000))
    if not pack:
        return {'status': 1, 'desc': 'Gói không tồn tại'}
    _, num, price = pack
    cost = price * times
    if int(pl.get('ruby', 0)) < cost:
        return {'status': 1, 'desc': f'Không đủ Ruby (cần {cost})'}
    st = state(pl)
    rec = econ.grant(pl, [(econ.RUBY, -cost), (econ.MAT, 1, TICKET, num * times)])
    st['bought'][str(pid)] = int(st['bought'].get(str(pid), 0)) + times
    g.save_player(pl)
    g.log(f'     bao vat: mua goi {pid} x{times} -> {num * times} ve, -{cost} ruby')
    return {'status': 0, 'desc': '', 'detail': json.dumps(rec, separators=(',', ':'))}

def handle_http(g, parts):
    if parts[0] == 'ev' and len(parts) >= 5 and parts[1] == 'baovat':
        if parts[2] == 'packs':
            return packs(g, g.load_player(int(parts[4])))
        if parts[2] == 'buy' and len(parts) >= 7:
            return buy(g, g.load_player(int(parts[4])), int(parts[5]), int(parts[6]))
    return None


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((1055, 'h_info'), (1056, 'h_choose'), (1057, 'h_summon')):
        g.HANDLERS[sid] = m(name)
