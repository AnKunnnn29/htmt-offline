# -*- coding: utf-8 -*-
"""kiemsi.py - Su kien "Trieu hoi Kiem si" (client ESL2SummonLimit, EventConstants.EVENTS_SUMMON_LIMIT_2).

Duong vao (client Lua):
  * Man chinh: /eventInfoHomeScreen (cong 443) tra icon {type:2023122702} -> EventMain -> EVGSkinRoot (nhom
    su kien Skin) mo san tab "Trieu hoi Kiem si". EVGSkinRoot goi GET /config/userId/{uid} ->
    {eventTypeGroups:[{states:[{k:eventType, v:0|1}]}]} de an/hien tab (thieu khoa -> loi Lua '#nil').
  * ESL2SummonLimitRoot.onStart: gui 312 EVENT_LIST_GAME_SERVER (can co su kien id 3 -> moi goi 313)
    + GET /events/type/2023122702/... (eventList rong -> hien "Su kien da ket thuc").

Giao thuc game (protobuf):
  312 EVENT_LIST_GAME_SERVER -> LCV, moi su kien 1 CV: aLong [id, giayConLai, hienNutHome(0/1)],
      aString [ten, duongDanIcon]  (EventConstantsGameServer.convertListEvent)
  313 SUMMON_LIMIT_2_INFO -> LCV:
      v0 aLong [heroId, conLai, heroId, conLai, ...]  aString [moTa co %s = so lan con lai toi bao hiem]
      v1 aLong [heroDaChon, demBaoHiem, baoHiemToiDa, maVe]
      v2 aLong [tiLe/10000 ...]  aString [JSON mang PREVIEW]; muc 0 = tuong mong muon (client thay phan tu
         thu 2 bang heroDaChon); fillItems hien muc 2..7 (can >= 7 muc)
      v3 aLong [toiDa moi tuong ...] (cung do dai danh sach tuong)
  314 SUMMON_LIMIT_2_CHOOSE [heroId] -> CV [heroId] (client goi lai 313)
  315 SUMMON_LIMIT_2_SUMMON [soLan] -> LCV v0 RECEIVED, v1 [demBaoHiem], v2 danh sach tuong nhu v0 cua 313

Mua ve (HTTP, ESL2PanelItemExchangeList / ESL2CellItemExchange):
  urlNext (trong eventList) + {eventId} -> {list:[{id, fromItem:"[13,gia]", toItem:"PREVIEW", limit, remain,
      sale, sumDesc, urlNext}]}; fromItem[1] 13 = Ruby, 2 = Kim cuong.
  cell.urlNext + {eventId} {times} -> {status, desc, detail:"RECEIVED"} (EventUtils.processDataReward).
"""
import json, random
import econ, gamedata as gd

EVENT_TYPE = 2023122702          # EventConstants.EVENTS_SUMMON_LIMIT_2
GS_EVENT_ID = 3                  # EventConstantsGameServer.EVENTS_SUMMON_LIMIT_2
LIST_EVENT_ID = 8                # id trong events.EVENTS
NAME = 'Triệu hồi Kiếm sĩ'
ICON = '_GLua/StoreIAP/Images/kc6'
TICKET = 101                     # Ve Trieu Hoi Dac Biet V1
DURATION = 30 * 86400
ENSURE_MAX = 30                  # bao hiem: toi da 30 lan se ra tuong mong muon
WISH_RATE = 2000                 # 20% tuong mong muon (don vi 1/10000)
OTHER_HERO_RATE = 5000           # 50% chia deu cho cac tuong cao cap con lai
ITEM_RATES = [                   # 30% con lai: vat pham (muc cuoi nhan phan du)
    ([3, 1, 15, 2], 800),        # 2 cuon chieu mo cao cap
    ([3, 1, 16, 2], 600),        # 2 cuon chieu mo dac biet
    ([3, 1, 2, 200], 600),       # 200 da cuong hoa
    ([3, 1, 9, 1], 400),         # 1 giay hoan doi
    ([2, 500], 400),             # 500 kim cuong
    ([1, 1000000], None),        # 1 trieu vang (phan du)
]
# Goi doi ve bang Ruby: (id, so ve, gia ruby) - goi lon duoc tang them ve
# (client sap theo id tang dan -> goi 200 Ruby nam dau)
PACKS = [(1, 270, 200), (2, 195, 150), (3, 125, 100), (4, 60, 50), (5, 23, 20), (6, 11, 10),
         (7, 5, 5), (8, 2, 2), (9, 1, 1)]
PACK_LIMIT = 999999
TAB_EVENTS = [20231212, 20231213, 20231215, 20231227, 20240325, 20230417, 20240111, 20240123,
              EVENT_TYPE, 20240514, 20240107, 2024010702, 20241206, 20250324]   # MAP_EVENT_TAB_SKIN


# ------------------------------------------------------------------ du lieu
def pool():
    """Tat ca tuong cao cap (rank 6) da ra mat, ban 5 sao (ban goc de trieu hoi)."""
    out = [int(k) for k, h in gd.heroes().items()
           if int(h.get('release') or 0) == 1 and str(h.get('rank')) == '6' and str(h.get('star')) == '5']
    return sorted(out, reverse=True)          # moi nhat truoc (hien o 6 o phan thuong)

def state(pl):
    s = pl.setdefault('kiemsi', {})
    s.setdefault('wish', 0); s.setdefault('ensure', 0); s.setdefault('bought', {})
    p = pool()
    if int(s['wish']) not in p and p:
        s['wish'] = p[-1] if 462 not in p else 462     # mac dinh Muzan
    return s

def rewards(pl):
    """[(preview, tiLe)] - muc 0 la tuong mong muon."""
    s = state(pl)
    wish = int(s['wish'])
    others = [h for h in pool() if h != wish]
    each = OTHER_HERO_RATE // max(1, len(others))
    out = [([5, wish], WISH_RATE)] + [([5, h], each) for h in others]
    used = WISH_RATE + each * len(others)
    for prev, r in ITEM_RATES:
        r = r if r is not None else 10000 - used - sum(x for _, x in ITEM_RATES if x)
        out.append((prev, r))
    return out

def hero_list_longs(pl):
    out = []
    for h in pool():
        out += [h, 999]
    return out


# ------------------------------------------------------------------ protobuf
def h_event_list(g, pl, a, s):
    return g._lcv(([GS_EVENT_ID, DURATION, 0], [NAME, ICON]))

def h_info(g, pl, a, s):
    st = state(pl)
    rw = rewards(pl)
    p = pool()
    desc = 'Còn %s lần triệu hồi chắc chắn nhận được tướng mong muốn'
    g.save_player(pl)
    return g._lcv((hero_list_longs(pl), [desc]),
                  ([int(st['wish']), int(st['ensure']), ENSURE_MAX, TICKET], []),
                  ([r for _, r in rw], [json.dumps([prev for prev, _ in rw], separators=(',', ':'))]),
                  ([999] * len(p), []))

def h_choose(g, pl, a, s):
    hid = int(a[0]) if a else 0
    st = state(pl)
    if hid in pool():
        st['wish'] = hid
        g.save_player(pl)
        g.log(f'     kiem si: chon tuong mong muon {hid}')
    import pbwire as pb
    return pb.enc_common_vector(a_long=[int(st['wish'])])

def roll(pl, n, rng=random):
    """Tra ve list preview da quay (n lan) va cap nhat bao hiem."""
    st = state(pl)
    rw = rewards(pl)
    prevs, weights = [p for p, _ in rw], [r for _, r in rw]
    got = []
    for _ in range(n):
        st['ensure'] = int(st['ensure']) + 1
        if st['ensure'] >= ENSURE_MAX:
            i = 0
        else:
            i = rng.choices(range(len(prevs)), weights=weights, k=1)[0]
        if i == 0:
            st['ensure'] = 0
        got.append(prevs[i])
    return got

def h_summon(g, pl, a, s):
    n = int(a[0]) if a else 1
    n = 10 if n >= 10 else 1
    import pbwire as pb
    st = state(pl)
    if not econ.can_pay(pl, items={TICKET: n}):
        g.log(f'     kiem si: thieu ve ({econ.count(pl, TICKET)}/{n})')
        return g._lcv(([], []), ([int(st['ensure'])], []), (hero_list_longs(pl), []))
    rec = econ.pay(pl, items={TICKET: n})
    got = roll(pl, n)
    heroes = [p for p in got if p[0] == econ.HERO]
    items = {}
    for p in got:
        if p[0] != econ.HERO:
            key = tuple(p[:-1])
            items[key] = items.get(key, 0) + p[-1]
    entries = [(econ.HERO, p[1]) for p in heroes]
    for key, cnt in items.items():
        entries += econ.parse_preview(list(key) + [cnt])
    rec += econ.grant(pl, entries, g.new_hero)
    g.save_player(pl)
    g.log(f'     kiem si x{n}: tuong {[p[1] for p in heroes]} | vat pham {items} | bao hiem {st["ensure"]}/{ENSURE_MAX}')
    return g._lcv((rec, []), ([int(st['ensure'])], []), (hero_list_longs(pl), []))


# ------------------------------------------------------------------ HTTP
def url_next(uid):
    return f'/ev/kiemsi/packs/{{eventId}}/{uid}'

def packs(g, pl):
    st = state(pl)
    uid = pl['userId']
    out = []
    for pid, num, price in PACKS:
        bought = int(st['bought'].get(str(pid), 0))
        out.append({'id': pid, 'fromItem': f'[13,{price}]', 'toItem': f'[3,1,{TICKET},{num}]',
                    'limit': PACK_LIMIT, 'remain': PACK_LIMIT - bought,
                    'sale': f'{num} Vé triệu hồi' + (f' (tặng {num - price})' if num > price else ''),
                    'sumDesc': f'{price} Ruby',
                    'urlNext': f'/ev/kiemsi/buy/{{eventId}}/{uid}/{pid}/{{times}}'})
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
    g.log(f'     kiem si: mua goi {pid} x{times} -> {num * times} ve, -{cost} ruby')
    return {'status': 0, 'desc': '', 'detail': json.dumps(rec, separators=(',', ':'))}

def config(g, pl):
    """Tab cua EVGSkinRoot: chi mo 'Trieu hoi Kiem si' (cac tab khac chua co server)."""
    return {'status': 0, 'eventTypeGroups': [{'states': [{'k': e, 'v': 1 if e in (EVENT_TYPE, 20240107) else 0}
                                                         for e in TAB_EVENTS]}]}

def handle_http(g, parts):
    """parts da tach theo '/'. Tra dict hoac None."""
    if parts[0] == 'config' and len(parts) >= 3 and parts[1] == 'userId':
        return config(g, g.load_player(int(parts[2])))
    if parts[0] == 'ev' and len(parts) >= 5 and parts[1] == 'kiemsi':
        if parts[2] == 'packs':
            return packs(g, g.load_player(int(parts[4])))
        if parts[2] == 'buy' and len(parts) >= 7:
            return buy(g, g.load_player(int(parts[4])), int(parts[5]), int(parts[6]))
    return None

def home_icons(g, uid):
    return [{'type': EVENT_TYPE, 'name': NAME, 'icon': ICON, 'where': '', 'anchor': '', 'id': 0}]


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((312, 'h_event_list'), (313, 'h_info'), (314, 'h_choose'), (315, 'h_summon')):
        g.HANDLERS[sid] = m(name)
