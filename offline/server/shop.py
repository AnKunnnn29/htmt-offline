# -*- coding: utf-8 -*-
"""shop.py - Cua hang (PopupShop C# + ILPopupShop/CAShop Lua dung chung dinh dang).

Request (DataSender.ShopRequestData/ShopBuy/ShopRefresh):
  128 SHOP_REQUEST_DATA_NEW  [shopId]
  121 SHOP_BUY               [shopId, shopItemId, soLuong]
  122 SHOP_REFRESH           [shopId, isFree(1/0)]
Response:
  128 -> ListCommonVector:
        v0.aLong = [shopId, countdown, *PREVIEW chi phi lam moi]
              countdown: >0 giay den lan lam moi mien phi, 0 = duoc lam moi mien phi, -1 = khong dem
              (PopupShop.ProcessKEvent luu cache theo v0.aLong[0]; ShowShopItems doc [1] va GetRange(2..))
        v1.. aLong = [shopItemId, soLuotConMua, *PREVIEW gia, -1, *PREVIEW vat pham]; aString[0] = giam gia (tuy chon)
              (PREVIEW vat pham phai ra dung 1 doi tuong, neu khong client bo qua o do)
  121/122 -> CommonVector aLong = bonus RECEIVED (ParseBonusReceived), sau do client tu goi lai 128.

Client KHONG co bang hang hoa cua hang -> danh sach hang, gia, gioi han la do server tu dat (o day).
"""
import random, time
import econ

# Tab cua PopupShop.GenAllShopTab: 1 cho, 2 casino, 3 te dan, 4 bang, 5 dau truong, 10 phong an, 13 marineford
REFRESH_PERIOD = 3 * 3600          # lam moi mien phi moi 3 gio
SLOTS = 8

# Moi muc: (gia PREVIEW, vat pham PREVIEW, so luot mua)
def _it(iid, n):
    return (3, 1, iid, n)

# Luon co trong Cho (khong random)
MARKET_FIXED = [
    ((2, 300),    _it(2000000, 1), 10),  # Phu Thuc Tinh - phi trieu hoi Diet quy an (demonseal.py)
    # Quy Hoa An (germa.py) - nang toi da 1 tuong can ~6 ti vang, ~3,3 ti Da EXP, ~423k Huyet Quy
    ((2, 100),    _it(200019, 10000), 20),          # Huyet Quy
    ((2, 100),    _it(1, 10000000), 20),            # Da EXP x10 trieu
    ((2, 100),    _it(1001, 100000000), 20),        # Vang x100 trieu
    ((2, 200),    _it(90, 25), 2),                  # Huyet tinh so cap - ky nang 2
    ((2, 300),    _it(91, 35), 2),                  # Huyet tinh trung cap - ky nang 3
    ((2, 500),    _it(92, 50), 2),                  # Huyet tinh cao cap - ky nang 4
    # Thien Phu (talent.py) - toi da 1 tuong can ~544k Co Thach, 31 Huyet Ngoc, 15 ban sao tuong 5 sao
    ((2, 100),    _it(206, 50000), 20),             # Co Thach
    ((2, 200),    _it(205, 5), 10),                 # Huyet Ngoc
]
MARKET_POOL = [
    ((1, 50000),  _it(1, 1000), 3),      # Da EXP
    ((2, 50),     _it(1, 2000), 2),
    ((1, 80000),  _it(2, 50), 3),        # Da cuong hoa
    ((2, 80),     _it(2, 100), 2),
    ((1, 60000),  _it(3, 100), 3),       # Bui ma thuat
    ((2, 90),     _it(14, 1), 5),        # Cuon chieu mo thuong
    ((2, 270),    _it(15, 1), 2),        # Cuon chieu mo cao cap
    ((1, 100000), _it(9, 5), 2),         # Giay hoan doi
    ((1, 30000),  _it(4, 2), 3),         # Giay thach dau
    ((2, 150),    _it(33, 1), 1),        # Giay hoan tra
]
# Trang bi ban o cho (id db_item_equipment), gia vang
MARKET_EQUIPS = [(i, 20000 + 5000 * (i % 4)) for i in range(1, 25)]

def _currency_pool(cur_iid, entries):
    """Cua hang dung tien te rieng (vat pham tieu hao cur_iid)."""
    return [((3, 1, cur_iid, price), item, lim) for price, item, lim in entries]

SHOPS = {
    1: {'refresh_cost': (2, 20), 'pool': 'market'},
    2: {'refresh_cost': (3, 1, 10, 1), 'pool': _currency_pool(10, [   # Xu vong quay
        (5, _it(14, 1), 5), (20, _it(15, 1), 3), (3, _it(1, 1000), 5), (4, _it(2, 50), 5)])},
    3: {'refresh_cost': (2, 20), 'pool': _currency_pool(7, [            # Xu tuong
        (100, _it(15, 1), 3), (30, _it(14, 1), 5), (20, _it(1, 1000), 5), (40, _it(3, 100), 5)])},
    4: {'refresh_cost': (2, 20), 'pool': _currency_pool(6, [            # Huy hieu to chuc
        (50, _it(2, 50), 5), (50, _it(1, 1000), 5), (150, _it(15, 1), 2), (80, _it(3, 100), 3)])},
    # 20: Doi manh Khi thuat (BAPopupExchange) - manh tra bang Khi hon 1069; nguyen lieu tra bang KC (co dinh)
    20: {'refresh_cost': (2, 20), 'pool': 'breath', 'fixed': [
        ((2, 100), _it(1070, 10), 20),     # Khi linh - vong quay khi thuat
        ((2, 100), _it(1066, 150), 20),    # Tinh khi Thuong
        ((2, 100), _it(1067, 20), 20),     # Tinh khi Cao
        ((2, 100), _it(1068, 10), 20),     # Tinh khi Cuc
    ]},
    # 16: Cua hang dao cau ca (ILPopupShop, ILFishingConfig.marketId) - tra bang Xu Ca 1064 (fishing.py)
    16: {'refresh_cost': (3, 1, 1064, 200), 'fixed': [
        ((3, 1, 1064, 300), _it(1053, 10), 20),    # Co may man (+20% thanh cong, ca ky luc)
        ((3, 1, 1064, 300), _it(1055, 10), 20),    # Buom (+20% thanh cong)
        ((3, 1, 1064, 1000), _it(1065, 500), 20),  # Ngoc trai - nang do cau
    ], 'pool': _currency_pool(1064, [
        (200, _it(1054, 10), 10), (200, _it(1056, 10), 10), (200, _it(1057, 10), 10), (200, _it(1058, 10), 10),
        (200, _it(1059, 10), 10), (200, _it(1060, 10), 10), (200, _it(1061, 10), 10), (200, _it(1062, 10), 10),
        (200, _it(1063, 10), 10), (2000, _it(15, 1), 3), (500, _it(1, 1000), 5)])},
    5: {'refresh_cost': (2, 20), 'pool': _currency_pool(19, [           # Xu chien truong
        (60, _it(15, 1), 2), (20, _it(14, 1), 5), (30, _it(2, 50), 5), (25, _it(1, 1000), 5)])},
}


# Trang bi pham chat cao (pham chat 6-7, 6 sao): khong ren duoc, chi co o Cho. Moi luot lam moi 3 mon,
# uu tien 2 mon rieng cua tuong ban dang co (point_desc.hero_avatar).
HIGH_EQUIP_PRICE = (2, 300)
HIGH_EQUIP_SLOTS = 3
MARKET_RANDOM_SLOTS = 3          # 9 co dinh + 3 do cao + 2 bao vat + 3 ngau nhien = 17 o
ARTIFACT_PRICE = (2, 500)        # bao vat pham 6 (1 sao) - artifact.py

def _artifacts():
    import artifact
    pool = [i for i, v in artifact.items().items() if v['q'] == 6 and v['release'] and i < 10000]
    return [(ARTIFACT_PRICE, (7, i, 1, 1), 1) for i in random.sample(pool, min(2, len(pool)))]

def _high_equips(player):
    import equip, gamedata as gd
    I = equip.items()
    high = [e for e in I.values() if e['quality'] >= 6 and e['star'] >= 6]
    avatars = set()
    if player:
        H = gd.heroes()
        avatars = {str(H.get(str(h['heroId']), {}).get('avatar')) for h in player.get('heroes', [])}
    mine = [e['id'] for e in high if any(str(p.get('hero_avatar')) in avatars for p in e['points'] if 'hero_avatar' in p)]
    picks = random.sample(mine, min(2, len(mine)))
    rest = [e['id'] for e in high if e['id'] not in picks]
    picks += random.sample(rest, HIGH_EQUIP_SLOTS - len(picks))
    return [(HIGH_EQUIP_PRICE, (6, eid, 1), 1) for eid in picks]

def _roll(shop_id, player=None):
    cfg = SHOPS.get(shop_id)
    if not cfg:
        return []
    fixed, n = [], SLOTS
    if cfg['pool'] == 'market':
        fixed = list(MARKET_FIXED) + _high_equips(player) + _artifacts()
        n = MARKET_RANDOM_SLOTS
        pool = list(MARKET_POOL)
        for eid, price in random.sample(MARKET_EQUIPS, 3):
            pool.append(((1, price), (6, eid, 1), 1))
    elif cfg['pool'] == 'breath':
        import breath
        fixed = list(cfg.get('fixed', []))
        per = {1: 2, 2: 20, 3: 150}            # gia Khi hon / manh theo hang (phan giai: 1 / 12 / 100)
        pool = [((3, 1, 1069, per[v['rank']] * 10), _it(v['shard'], 10), 5)
                for v in breath.arts().values() if v['release']]
    else:
        fixed = list(cfg.get('fixed', []))
        pool = list(cfg['pool'])
    picks = fixed + random.sample(pool, min(n, len(pool)))
    return [{'id': i + 1, 'price': list(p), 'item': list(it), 'left': lim}
            for i, (p, it, lim) in enumerate(picks)]


def _state(player, shop_id):
    shops = player.setdefault('shops', {})
    s = shops.get(str(shop_id))
    now = int(time.time())
    if not s:
        s = shops[str(shop_id)] = {'items': _roll(shop_id, player), 'free_at': now + REFRESH_PERIOD}
    return s


def _countdown(s):
    return max(0, int(s['free_at']) - int(time.time()))


def h_request(g, player, a_long, a_string):
    shop_id = int(a_long[0]) if a_long else 1
    s = _state(player, shop_id)
    g.save_player(player)
    cost = list(SHOPS[shop_id]['refresh_cost']) if shop_id in SHOPS else []
    rows = [([shop_id, _countdown(s) if shop_id in SHOPS else -1] + cost, [])]
    for it in s['items']:
        rows.append(([it['id'], it['left']] + it['price'] + [-1] + it['item'], []))
    return g._lcv(*rows)


def _pay_preview(player, price, n):
    """Tru gia (PREVIEW 1 muc) x n. Tra ve RECEIVED, hoac None neu khong du."""
    t = price[0]
    if t == econ.GOLD:
        cost = price[1] * n
        return econ.pay(player, gold=cost) if econ.can_pay(player, gold=cost) else None
    if t == econ.GEM:
        cost = price[1] * n
        return econ.pay(player, gem=cost) if econ.can_pay(player, gem=cost) else None
    if t == econ.MAT and price[1] == 1:
        cost = {price[2]: price[3] * n}
        return econ.pay(player, items=cost) if econ.can_pay(player, items=cost) else None
    return None


def h_buy(g, player, a_long, a_string):
    if len(a_long) < 2:
        return g.pb.enc_common_vector()
    shop_id, item_id = int(a_long[0]), int(a_long[1])
    n = max(1, int(a_long[2])) if len(a_long) > 2 else 1
    s = _state(player, shop_id)
    it = next((x for x in s['items'] if x['id'] == item_id), None)
    if not it or it['left'] < n:
        g.log(f'     shop {shop_id}: mon {item_id} khong con du luot')
        return g.pb.enc_common_vector()
    rec = _pay_preview(player, it['price'], n)
    if rec is None:
        g.log(f'     shop {shop_id}: khong du tien mua mon {item_id}')
        return g.pb.enc_common_vector()
    it['left'] -= n
    rec += econ.grant(player, econ.scale(econ.parse_preview(it['item']), n), g.new_hero)
    g.save_player(player)
    g.log(f'     shop {shop_id}: mua mon {item_id} x{n} -> {it["item"]}')
    return g.pb.enc_common_vector(a_long=rec)


def h_refresh(g, player, a_long, a_string):
    shop_id = int(a_long[0]) if a_long else 1
    if shop_id not in SHOPS:
        return g.pb.enc_common_vector()
    s = _state(player, shop_id)
    rec = []
    if _countdown(s) > 0:                      # chua toi luot mien phi -> tra phi
        rec = _pay_preview(player, list(SHOPS[shop_id]['refresh_cost']), 1)
        if rec is None:
            return g.pb.enc_common_vector()
    else:
        s['free_at'] = int(time.time()) + REFRESH_PERIOD
    s['items'] = _roll(shop_id, player)
    g.save_player(player)
    g.log(f'     shop {shop_id}: lam moi ({"tra phi" if rec else "mien phi"})')
    return g.pb.enc_common_vector(a_long=rec)


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    g.HANDLERS[128] = m('h_request')
    g.HANDLERS[121] = m('h_buy')
    g.HANDLERS[122] = m('h_refresh')
