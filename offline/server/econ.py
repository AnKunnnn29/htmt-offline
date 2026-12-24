# -*- coding: utf-8 -*-
"""econ.py - Kinh te offline: tui do, cong/tru thuong, exp nguoi choi, AFK Vuot ai.

Dinh dang lay tu client (libil2cpp.so):
  * Bonus PREVIEW  (BonusModel.FetchBonusItemPreview @0x2067fa4), so long moi loai:
        1 vang [1,n]  2 KC [2,n]  3 vat pham [3,loai,id,n]  4 exp [4,n]  5 tuong [5,heroKey]
        6 trang bi [6,id,n]  7 bao vat [7,id,sao,n]  8 avatar [8,a,b]  9 vip exp [9,n]
        11 khung [11,id]  12 skin [12,id]  13 ruby [13,n]  14 tuong day du [14,a,b,c,d]
    (db_vuotai.win_reward cung dung dang nay)
  * Bonus RECEIVED (BonusModel.FetchBonusItemReceived @0x206b644) - thu tu la TONG roi LUONG CONG:
        1 [1,tong,cong]  2 [2,tong,cong]  13 [13,tong,cong]
        3 [3,loai,id,tong,cong]   (loai 1 tieu hao / 2 manh tuong / 3 manh bao vat)
        4 [4,cap,expTong,expCong]  5 [5,uidTuong,heroKey]  6 [6,id,tong,cong]
"""
import time
import gamedata as gd

GOLD, GEM, MAT, EXP, HERO, EQUIP, ARTI, RUBY = 1, 2, 3, 4, 5, 6, 7, 13
PREVIEW_STRIDE = {1: 2, 2: 2, 3: 4, 4: 2, 5: 2, 6: 3, 7: 4, 8: 3, 9: 2, 11: 2, 12: 2, 13: 2, 14: 5}

# Ma vat pham dac biet (GameConstants ITEM_KEY_*)
ITEM_GEM, ITEM_GOLD, ITEM_EXP, ITEM_RUBY = 1000, 1001, 1002, 1003
ITEM_SPIRIT, ITEM_PROMO_STONE, ITEM_MAGIC_DUST = 1, 2, 3

STARTER_ITEMS = {'1:1': 20000, '1:2': 200, '1:3': 500, '1:14': 10, '1:15': 5}

# HeroModel.GetMaxLevelByTier @0x2075078 (bang tai 0xd22260); bac >6 -> 140
TIER_MAX_LEVEL = [30, 40, 50, 60, 80, 100, 140]
def max_level_by_tier(tier):
    return TIER_MAX_LEVEL[tier] if 0 <= tier < len(TIER_MAX_LEVEL) else 140

# HeroModel.GetMaxLevelByStar @0x2075098 (bang 0xd2227c): sao 1..14; >=15 -> 330. PbHero.maxLevel = gia tri nay
STAR_MAX_LEVEL = [40, 50, 60, 80, 100, 140, 160, 180, 200, 250, 260, 270, 290, 310]
def max_level_by_star(star):
    star = int(star)
    if 1 <= star <= 14:
        return STAR_MAX_LEVEL[star - 1]
    return 330 if star >= 15 else 1

def hero_max_level(h):
    """Gioi han cap theo sao + phan cong them cua Thien Phu (talent.py) -> PbHero.maxLevel."""
    import sys
    tl = sys.modules.get('talent')
    return max_level_by_star(h.get('star', 1)) + (tl.extra_level(h) if tl else 0)

def hero_level_cap(h):
    """Cap toi da hien tai. Bac chi chan toi cap 140 (bac 6 la bac cuoi): tu bac 6 tro len chi con
    gioi han theo sao/Thien Phu (client: PopupHeroUpMax chi tinh phi bac cho cap <= 100, tren 100 dung m_MaxLevel)."""
    tier = int(h.get('tier', 0))
    cap = hero_max_level(h)
    return cap if tier >= len(TIER_MAX_LEVEL) - 1 else min(max_level_by_tier(tier), cap)


def migrate(pl):
    ch = False
    if 'items' not in pl or not isinstance(pl['items'], dict):
        pl['items'] = {}; ch = True
    if not pl.get('starter_items'):
        for k, v in STARTER_ITEMS.items():
            pl['items'][k] = pl['items'].get(k, 0) + v
        pl['starter_items'] = True; ch = True
    for k, v in (('equips', {}), ('exp', 0), ('ruby', 0)):
        if k not in pl:
            pl[k] = v; ch = True
    return ch


# ------------------------------------------------------------------ tui do
def _key(mat_type, item_id):
    return f'{int(mat_type)}:{int(item_id)}'

def count(pl, item_id, mat_type=1):
    return int(pl['items'].get(_key(mat_type, item_id), 0))

def item_list_longs(pl):
    """ITEM_CONSUMABLE_LIST 251: bo ba [loai,id,so luong] (1 tieu hao, 2 manh tuong, 3 manh bao vat)."""
    out = []
    for k, n in sorted(pl['items'].items()):
        mt, iid = (int(x) for x in k.split(':'))
        if n > 0 and iid not in (ITEM_GEM, ITEM_GOLD, ITEM_EXP, ITEM_RUBY):
            out += [mt, iid, int(n)]
    return out

def equip_list_longs(pl):
    """ITEM_EQUIPMENT_LIST 250: cap [id, so luong]."""
    out = []
    for k, n in sorted(pl.get('equips', {}).items(), key=lambda x: int(x[0])):
        if n > 0:
            out += [int(k), int(n)]
    return out


# ------------------------------------------------------------------ exp nguoi choi
_EXP_TABLE = None
def exp_need(level):
    global _EXP_TABLE
    if _EXP_TABLE is None:
        _EXP_TABLE = {int(r['level']): int(gd.num(r.get('exp'), 0)) for r in gd.table('db_player_exp')}
    return _EXP_TABLE.get(int(level), 0)

def add_player_exp(pl, amount):
    pl['exp'] = int(pl.get('exp', 0)) + int(amount)
    while True:
        need = exp_need(pl['level'])
        if need <= 0 or pl['exp'] < need:
            break
        pl['exp'] -= need
        pl['level'] += 1
    return pl['level'], pl['exp']


# ------------------------------------------------------------------ thuong
def parse_preview(lst):
    out, i = [], 0
    lst = [int(x) for x in lst]
    while i < len(lst):
        n = PREVIEW_STRIDE.get(lst[i])
        if not n or i + n > len(lst):
            break
        out.append(tuple(lst[i:i + n])); i += n
    return out

def preview_longs(entries):
    out = []
    for e in entries:
        out += list(e)
    return out

def scale(entries, mult):
    """Nhan so luong cua cac muc preview (bo qua tuong/skin)."""
    res = []
    for e in entries:
        t = e[0]
        if t in (GOLD, GEM, EXP, RUBY, 9):
            res.append((t, int(e[1] * mult)))
        elif t == MAT:
            res.append((t, e[1], e[2], int(e[3] * mult)))
        elif t == EQUIP:
            res.append((t, e[1], int(e[2] * mult)))
        elif t == ARTI:
            res.append((t, e[1], e[2], int(e[3] * mult)))
        else:
            res.append(e)
    return [r for r in res if not (r[0] in (GOLD, GEM, EXP, RUBY) and r[1] <= 0)]

def grant(pl, entries, new_hero_fn=None):
    """Cong cac muc preview vao nguoi choi. Tra ve list long dang RECEIVED."""
    out = []
    for e in entries:
        t = e[0]
        if t == GOLD:
            pl['gold'] = int(pl.get('gold', 0)) + e[1]; out += [GOLD, pl['gold'], e[1]]
        elif t == GEM:
            pl['diamond'] = int(pl.get('diamond', 0)) + e[1]; out += [GEM, pl['diamond'], e[1]]
        elif t == RUBY:
            pl['ruby'] = int(pl.get('ruby', 0)) + e[1]; out += [RUBY, pl['ruby'], e[1]]
            if e[1] < 0:                    # su kien Qua tieu Ruby (events.py) dem tong Ruby da tieu
                ev = pl.setdefault('events', {})
                ev['ruby_spent'] = int(ev.get('ruby_spent', 0)) - int(e[1])
        elif t == EXP:
            lv, ex = add_player_exp(pl, e[1]); out += [EXP, lv, ex, e[1]]
        elif t == MAT:
            mt, iid, n = e[1], e[2], e[3]
            if mt == 1 and iid == ITEM_GOLD:
                out += grant(pl, [(GOLD, n)]); continue
            if mt == 1 and iid == ITEM_GEM:
                out += grant(pl, [(GEM, n)]); continue
            if mt == 1 and iid == ITEM_EXP:
                out += grant(pl, [(EXP, n)]); continue
            if mt == 1 and iid == ITEM_RUBY:
                out += grant(pl, [(RUBY, n)]); continue
            k = _key(mt, iid)
            pl['items'][k] = int(pl['items'].get(k, 0)) + n
            out += [MAT, mt, iid, pl['items'][k], n]
        elif t == EQUIP:
            eq = pl.setdefault('equips', {})
            eq[str(e[1])] = int(eq.get(str(e[1]), 0)) + e[2]
            out += [EQUIP, e[1], eq[str(e[1])], e[2]]
        elif t == ARTI:                                # bao vat [7, ma, sao, so] -> [7, ma, sao, tong, them]
            ar = pl.setdefault('artifacts', {})
            k = '%d:%d' % (int(e[1]), int(e[2]))
            ar[k] = int(ar.get(k, 0)) + int(e[3])
            out += [ARTI, int(e[1]), int(e[2]), ar[k], int(e[3])]
        elif t == HERO and new_hero_fn:
            h = new_hero_fn(pl, e[1]); pl['heroes'].append(h)
            out += [HERO, h['id'], h['heroId']]
        # cac loai khac (avatar, khung, skin, vip exp...) chua ho tro -> bo qua
    return out

def can_pay(pl, gold=0, gem=0, items=None):
    if int(pl.get('gold', 0)) < gold or int(pl.get('diamond', 0)) < gem:
        return False
    for iid, n in (items or {}).items():
        if count(pl, iid) < n:
            return False
    return True

def pay(pl, gold=0, gem=0, items=None):
    """Tru tai nguyen; tra ve list RECEIVED voi luong am (client cap nhat so du)."""
    entries = []
    if gold: entries.append((GOLD, -int(gold)))
    if gem: entries.append((GEM, -int(gem)))
    for iid, n in (items or {}).items():
        if n: entries.append((MAT, 1, int(iid), -int(n)))
    return grant(pl, entries)


# ------------------------------------------------------------------ AFK Vuot ai
AFK_CAP = 12 * 3600

def _rates(level_row):
    """'G +20/5s; EXP +5/5s; S +2/5s' -> (vang, exp, linh hon/da exp) moi 5 giay."""
    g = e = s = 0
    for part in str(level_row.get('output') or '').split(';'):
        part = part.strip()
        try:
            name, val = part.split('+', 1)
            v = int(val.split('/')[0])
        except ValueError:
            continue
        name = name.strip().upper()
        if name == 'G': g = v
        elif name == 'EXP': e = v
        elif name == 'S': s = v
    return g, e, s

def afk_entries(level_row, seconds):
    g, e, s = _rates(level_row or {})
    ticks = int(seconds) // 5
    res = []
    if g: res.append((GOLD, g * ticks))
    if e: res.append((EXP, e * ticks))
    if s: res.append((MAT, 1, ITEM_SPIRIT, s * ticks))
    return [r for r in res if r[-1] > 0]

# Do roi khi treo may: db_vuotai.loot_item2 = {"id": maTrangBi, "rate": %}. Client chi dung cot nay de hien
# "co the roi" (DbManager.ParseDbCampaignLevelInfo -> m_LstItemEquipmentKey); y nghia 'rate' tu dat:
# moi luot 5 phut treo, moi mon co rate% co hoi roi 1 cai.
AFK_EQUIP_TICK = 300

def afk_equip_entries(level_row, seconds, rnd=None):
    import random, re
    rnd = rnd or random.Random()
    ticks = int(seconds) // AFK_EQUIP_TICK
    out = {}
    if ticks <= 0:
        return []
    for eid, rate in re.findall(r'"id"\s*:\s*"(\d+)"\s*,\s*"rate"\s*:\s*"([\d.]+)"', str((level_row or {}).get('loot_item2') or '')):
        p = float(rate) / 100.0
        if p <= 0:
            continue
        if ticks <= 400:
            n = sum(1 for _ in range(ticks) if rnd.random() < p)
        else:                                   # xap xi phan phoi nhi thuc
            mean, sd = ticks * p, (ticks * p * (1 - p)) ** 0.5
            n = max(0, int(round(rnd.gauss(mean, sd))))
        if n:
            out[int(eid)] = out.get(int(eid), 0) + n
    return [(EQUIP, k, v) for k, v in sorted(out.items())]

def afk_seconds(pl):
    c = pl['campaign']
    return max(0, min(AFK_CAP, int(time.time()) - int(c.get('afk_start', time.time()))))


# Nhan nhanh (CampaignQuickRewardModel): 1 luot mien phi/ngay, sau do ton KC
QUICK_COSTS = [0, 50, 80, 100, 150, 200]
QUICK_FREE = 1
QUICK_SECONDS = 2 * 3600

def quick_state(pl):
    q = pl.setdefault('quick', {})
    today = time.strftime('%Y-%m-%d')
    if q.get('day') != today:
        q['day'] = today; q['used'] = 0
    return q
