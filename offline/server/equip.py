# -*- coding: utf-8 -*-
"""equip.py - Trang bi tuong: mac / thao / mac nhanh / ren / ren nhanh / ban.

Client (C#):
  201 HERO_EQUIP_ITEM       [uid, maDo]       (DataSender.HeroEquipItem)
  203 HERO_QUICK_EQUIP_ITEM [uid]             (PanelHeroEquipment.ButtonQuickEquipClick)
  208 HERO_UNEQUIP_ITEM     [uid, o]          o: 0 = thao het (ButtonUnequipClick); 1..4 = vu khi/giap/giay/phu kien
                                              (PopupHeroEquipmentInfo: o = 5 - EquipmentType)
      -> PanelHeroInfo.ProcessKEvent chi phat am thanh roi goi 207 (HeroRequestInfo); noi dung response bo qua.
  252 ITEM_FORGE            [maDoRa, soLuong] -> RECEIVED (ForgeScene)
  278 EQUIPMENT_QUICK_FORGE LCV moi vector [maDoRa, soLuong] -> CV RECEIVED (QFGPanelMain)
  256 ITEM_SELL_EQUIPMENT   [maDo, soLuong]   -> RECEIVED
Luu: PbHero.aItem (field 8) = 6 so [vuKhi, giap, giay, phuKien, baoVat, saoBaoVat] (HeroModel.ImportFromPbHero,
     chi doc khi dung 6 phan tu). player['equips'][id] = TONG so do so huu (ke ca do dang mac): client tu tinh
     so do dang dung tu aItem cua cac tuong (PlayerInventory.UpdateNumberItemUsed, ItemEquipment.GetNumberUnused).
db_item_equipment: type 0 vu khi / 1 giap / 2 giay / 3 phu kien (EquipmentType = 4 - type);
     forge_material x material_number + forge_cost vang -> 1 do; point_desc = [{clazz, faction, hero_avatar?, point}]
     clazz 0 moi he, 1 mage 2 warrior 3 priest 4 ranger 5 assassin; hero_avatar: chi tuong co avatar do.
Tran dau: chi so 0..3 so + 100..103 % (tren chi so goc) qua bonus_for; chi so phu (Chi mang, Xuyen thu...) qua
     extra_points -> battle.POINT_MODS.
"""
import json
import econ, gamedata as gd
import pbwire as pb

CLASS_ID = {'mage': 1, 'warrior': 2, 'priest': 3, 'ranger': 4, 'assassin': 5}
STAT_KEY = {0: 'atk', 1: 'armor', 2: 'hp', 3: 'speed'}
SCORE = {0: 2.5, 1: 6.6, 2: 0.33, 3: 5.0}       # db_point_power (ATTACK/ARMOR/HP/SPEED)
_cache = {}


def items():
    if 'eq' not in _cache:
        out = {}
        for r in gd.table('db_item_equipment'):
            try:
                pd = json.loads(r.get('point_desc') or '[]')
            except Exception:
                pd = []
            out[int(r['id'])] = {'id': int(r['id']), 'name': r.get('name', ''), 'slot': int(r['type']),
                                 'star': int(gd.num(r.get('star'), 0)), 'quality': int(gd.num(r.get('quality'), 0)),
                                 'mat': int(gd.num(r.get('forge_material'), -1)),
                                 'mat_n': int(gd.num(r.get('material_number'), 3)),
                                 'cost': int(gd.num(r.get('forge_cost'), -1)),
                                 'sell': int(gd.num(r.get('sell_price'), 0)), 'points': pd}
        _cache['eq'] = out
    return _cache['eq']

def slots(h):
    a = [int(x) for x in (h.get('aItem') or [])]
    a = (a + [0] * 6)[:6]
    return a

def owned(player, eid):
    return int(player.get('equips', {}).get(str(eid), 0))

def used(player, eid):
    return sum(1 for h in player['heroes'] for x in slots(h)[:4] if x == int(eid))

def unused(player, eid):
    return owned(player, eid) - used(player, eid)

def _hero(player, uid):
    return next((h for h in player['heroes'] if int(h['id']) == int(uid)), None)

def _applies(entry, hero_row):
    cz = int(entry.get('clazz', 0) or 0)
    if cz and CLASS_ID.get(str(hero_row.get('class', '')).lower()) != cz:
        return False
    if 'hero_avatar' in entry and str(entry['hero_avatar']) != str(hero_row.get('avatar')):
        return False
    return True

def stats_of(eid, hero_key):
    """{'atk','armor','hp','speed'} cua 1 mon do khi tuong hero_key mac."""
    out = {'atk': 0, 'armor': 0, 'hp': 0, 'speed': 0}
    it = items().get(int(eid))
    if not it:
        return out
    hr = gd.heroes().get(str(hero_key), {})
    for e in it['points']:
        if not _applies(e, hr):
            continue
        p = e.get('point') or []
        for i in range(0, len(p) - 1, 2):
            if p[i] in STAT_KEY:
                out[STAT_KEY[p[i]]] += p[i + 1]
    return out

def score(eid, hero_key):
    it = items().get(int(eid))
    if not it:
        return 0
    hr = gd.heroes().get(str(hero_key), {})
    s = 0.0
    for e in it['points']:
        if _applies(e, hr):
            p = e.get('point') or []
            for i in range(0, len(p) - 1, 2):
                s += p[i + 1] * SCORE.get(p[i], 20.0)
    return s


# ------------------------------------------------------------------ mac / thao
def _set(player, h, slot, eid):
    a = slots(h)
    a[slot] = int(eid)
    h['aItem'] = a

def h_equip(g, player, a, s_):
    if len(a) < 2:
        return pb.enc_common_vector()
    h, eid = _hero(player, a[0]), int(a[1])
    it = items().get(eid)
    if not h or not it or unused(player, eid) < 1:
        g.log(f'     trang bi: khong mac duoc {eid} (con {unused(player, eid) if it else 0})')
        return pb.enc_common_vector()
    _set(player, h, it['slot'], eid)
    g.save_player(player)
    g.log(f'     trang bi: tuong {h["id"]} mac {it["name"]}')
    return pb.enc_common_vector(a_long=[int(h['id'])])

def h_unequip(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not h:
        return pb.enc_common_vector()
    o = int(a[1]) if len(a) > 1 else 0
    if o == 0:
        for k in range(4):
            _set(player, h, k, 0)
    elif 1 <= o <= 4:
        _set(player, h, o - 1, 0)
    elif o == 5:                                   # bao vat (HeroSlotArtifact) -> artifact.py
        _set(player, h, 4, 0); _set(player, h, 5, 0)
    g.save_player(player)
    return pb.enc_common_vector(a_long=[int(h['id'])])

def h_quick_equip(g, player, a, s_):
    h = _hero(player, a[0] if a else 0)
    if not h:
        return pb.enc_common_vector()
    key = h['heroId']
    cur = slots(h)
    for k in range(4):
        best, best_s = cur[k], score(cur[k], key) if cur[k] else -1
        for sid, n in player.get('equips', {}).items():
            eid = int(sid)
            it = items().get(eid)
            if not it or it['slot'] != k or eid == cur[k] or unused(player, eid) < 1:
                continue
            sc = score(eid, key)
            if sc > best_s:
                best, best_s = eid, sc
        if best != cur[k]:
            _set(player, h, k, best)
            cur = slots(h)
    g.save_player(player)
    g.log(f'     trang bi: mac nhanh tuong {h["id"]} -> {slots(h)[:4]}')
    return pb.enc_common_vector(a_long=[int(h['id'])])


# ------------------------------------------------------------------ ren / ban
def _forge(player, eid, n):
    """Ren n mon eid tu do cap duoi (chua mac). Tra ve RECEIVED hoac None."""
    it = items().get(int(eid))
    if not it or n <= 0 or it['mat'] <= 0 or it['cost'] < 0:
        return None
    need = it['mat_n'] * n
    gold = it['cost'] * n
    if unused(player, it['mat']) < need or not econ.can_pay(player, gold=gold):
        return None
    rec = econ.pay(player, gold=gold)
    eq = player.setdefault('equips', {})
    eq[str(it['mat'])] = owned(player, it['mat']) - need
    rec += [econ.EQUIP, it['mat'], eq[str(it['mat'])], -need]
    rec += econ.grant(player, [(econ.EQUIP, int(eid), n)])
    return rec

def h_forge(g, player, a, s_):
    if len(a) < 2:
        return pb.enc_common_vector()
    rec = _forge(player, int(a[0]), int(a[1]))
    if rec is None:
        g.log(f'     ren: khong ren duoc {a[0]} x{a[1]}')
        return pb.enc_common_vector()
    g.save_player(player)
    g.log(f'     ren: {items()[int(a[0])]["name"]} x{a[1]}')
    return pb.enc_common_vector(a_long=rec)

def h_quick_forge(g, player, a, s_):
    rows = []
    for fn, wt, v in pb.parse_fields(getattr(g, 'LAST_RAW', b'') or b''):
        if fn == 1 and wt == 2:
            al = [pb._signed(x) for f2, w2, x in pb.parse_fields(v) if f2 == 1 and w2 == 0]
            if len(al) >= 2:
                rows.append((al[0], al[1]))
    rec = []
    for eid, n in rows:
        r = _forge(player, eid, n)
        if r is None:
            g.log(f'     ren nhanh: dung o {eid} x{n}')
            break
        rec += r
    if rec:
        g.save_player(player)
        g.log(f'     ren nhanh: {rows}')
    return pb.enc_common_vector(a_long=g.merge_received(rec) if rec else [])

def h_sell(g, player, a, s_):
    if len(a) < 2:
        return pb.enc_common_vector()
    eid, n = int(a[0]), int(a[1])
    it = items().get(eid)
    if not it or n <= 0 or unused(player, eid) < n:
        return pb.enc_common_vector()
    eq = player.setdefault('equips', {})
    eq[str(eid)] = owned(player, eid) - n
    rec = [econ.EQUIP, eid, eq[str(eid)], -n] + econ.grant(player, [(econ.GOLD, it['sell'] * n)])
    g.save_player(player)
    return pb.enc_common_vector(a_long=rec)


def points_of(h):
    """Tong {pointId: giaTri} cua 4 mon dang mac (cac dong ap dung cho tuong nay)."""
    out = {}
    hr = gd.heroes().get(str(h['heroId']), {})
    for eid in slots(h)[:4]:
        it = items().get(int(eid)) if eid else None
        if not it:
            continue
        for e in it['points']:
            if not _applies(e, hr):
                continue
            p = e.get('point') or []
            for i in range(0, len(p) - 1, 2):
                out[int(p[i])] = out.get(int(p[i]), 0) + p[i + 1]
    return out

def bonus_for(h):
    pts = points_of(h)
    g = lambda k: pts.get(k, 0)
    out = {'atk': g(0), 'armor': g(1), 'hp': g(2), 'speed': g(3)}
    if any(g(k) for k in (100, 101, 102, 103)):
        import battle
        b = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
        out['atk'] += int(b.atk * g(100) / 1000); out['armor'] += int(b.armor * g(101) / 1000)
        out['hp'] += int(b.hp_max * g(102) / 1000); out['speed'] += int(b.speed * g(103) / 1000)
    return out

def extra_points(pl, h):
    return {k: v for k, v in points_of(h).items() if k not in (0, 1, 2, 3, 100, 101, 102, 103)}


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((201, 'h_equip'), (203, 'h_quick_equip'), (208, 'h_unequip'),
                      (252, 'h_forge'), (256, 'h_sell'), (278, 'h_quick_forge')):
        g.HANDLERS[sid] = m(name)
