# -*- coding: utf-8 -*-
"""artifact.py - Bao vat / Than khi: kho, deo, nang sao, ban, Lo ren than khi (AF).

Client:
  253 ITEM_ARTIFACT_LIST -> CV aLong bo ba [ma, sao, so luong] (PanelInitData @0x20485e4). So luong = TONG
      (client tu tinh so dang deo tu aItem[4]/[5] cua cac tuong - PlayerInventory.UpdateNumberItemUsed).
  202 HERO_EQUIP_ARTIFACT [uid, ma, sao]; 208 HERO_UNEQUIP_ITEM [uid, 5] = thao bao vat (HeroSlotArtifact).
      PbHero.aItem[4] = ma, aItem[5] = sao. Client chi phat am thanh roi goi 207.
  255 ITEM_ARTIFACT_UPGRADE [uid, ma, sao, (ma, sao, so)...] -> RECEIVED; client tu EquipArtifact(sao+1) cho tuong uid
      (PopupUpgradeArtifact.ProcessKEvent). Diem nguyen lieu (CalculateFilledMaterialValue): bao vat
      = so * (base_value + upgrade_cost * (sao-1)) theo pham; vat pham = so * 10. Can upgrade_cost cua pham do.
  259 ITEM_SELL_ARTIFACT [ma, sao, so] -> RECEIVED (sell_price[sao-1] vang).
  Thuong RECEIVED loai 7 = [7, ma, sao, tong, them]; PREVIEW = [7, ma, sao, so].
Lo ren than khi (AFPanelArtifactForgeUI, db_divine_upgrade_data, db_artifact_link):
  1734 STATUS [ma, sao] -> CV [daNhanTuMon, daSoHuu, toiDaThang, giayHetThang, 0, maDa, daDaNhanThang]
  1735/1737 phan giai xem/nhan [ma, sao, so] -> PREVIEW/RECEIVED: vang + Xich Hong Thiet Sa (2302) = diem bao vat.
  1736 MANUFACTURE [maThan, sao 7..12] -> RECEIVED: theo upgradeArtifacts[sao-7]: ban sao bao vat 1 sao / 6 sao,
       ban sao than khi sao truoc, + `stone` da.
  1739/1738 dao nguoc (than khi -> nguyen lieu buoc cuoi), 1740/1741 hoan (bao vat sao>1 -> 1 sao + da).
"""
import json, os, time
import econ, gamedata as gd
import pbwire as pb

STONE = 2302                     # Xich Hong Thiet Sa
ITEM_VALUE = 10                  # diem cua 1 vat pham nguyen lieu (CalculateFilledMaterialValue: x24 = 10)
# Danh so PointModel (FACTION_*/CLASS_* phia server) - dung cho truong faction/clazz trong hieu ung db.
# Kiem chung: dong clazz 2 hien 'Kich hoat voi vai tro: Tien Phong' (= warrior). Truoc day dung nham HeroClass client.
FACTION = {'shadow': 1, 'abyss': 2, 'fortress': 3, 'forest': 4, 'dark': 5, 'light': 6}
CLASS = {'mage': 1, 'warrior': 2, 'priest': 3, 'ranger': 4, 'assassin': 5}
_c = {}


def items():
    """Gop cac ban db_item_baovat (ban moi co than khi id 10xxx)."""
    if 'it' not in _c:
        out = {}
        paths = [os.path.join(gd.TXT, f) for f in os.listdir(gd.TXT) if f.startswith('db_item_baovat')]
        for p in sorted(paths, key=lambda x: (len(x), x)):
            try:
                rows = json.load(open(p, encoding='utf-8'))
            except Exception:
                continue
            for r in rows:
                i = int(r['id'])
                eff = {}
                for s in range(1, 13):
                    v = r.get('effect%d' % s) or ''
                    try:
                        eff[s] = json.loads(v) if v else []
                    except Exception:
                        eff[s] = []
                old = out.get(i)
                cur = {'id': i, 'name': r.get('name', ''), 'q': int(gd.num(r.get('quality'), 1)),
                       'release': int(gd.num(r.get('release'), 0)),
                       'sell': gd.jlist(r.get('sell_price') or '[]'), 'eff': eff}
                if not old or sum(1 for x in eff.values() if x) >= sum(1 for x in old['eff'].values() if x):
                    out[i] = cur
        _c['it'] = out
    return _c['it']

def cfg():
    if 'cfg' not in _c:
        p = os.path.join(gd.TXT, 'db_divine_upgrade_data')
        _c['cfg'] = json.load(open(p, encoding='utf-8'))
    return _c['cfg']

def links():
    if 'ln' not in _c:
        _c['ln'] = {int(r['id_divine']): int(r['id_artifact']) for r in gd.table('db_artifact_link')}
    return _c['ln']

def value(key, star):
    it = items().get(int(key))
    if not it:
        return 0
    q = max(1, min(6, it['q']))
    c = cfg()
    return c['baseValue'][q - 1] + c['upgradeCost'][q - 1] * (int(star) - 1)

def max_star(key):
    it = items().get(int(key))
    return cfg()['maxUpgrade'][max(1, min(6, it['q'])) - 1] if it else 1


def inv(pl):
    return pl.setdefault('artifacts', {})

def owned(pl, key, star):
    return int(inv(pl).get('%d:%d' % (key, star), 0))

def used(pl, key, star):
    return sum(1 for h in pl['heroes'] if _slot(h) == (int(key), int(star)))

def unused(pl, key, star):
    return owned(pl, key, star) - used(pl, key, star)

def _slot(h):
    a = (list(h.get('aItem') or []) + [0] * 6)[:6]
    return int(a[4]), int(a[5])

def _set_slot(h, key, star):
    a = (list(h.get('aItem') or []) + [0] * 6)[:6]
    a[4], a[5] = int(key), int(star)
    h['aItem'] = a

def _add(pl, key, star, n):
    return econ.grant(pl, [(econ.ARTI, int(key), int(star), int(n))])

def _hero(pl, uid):
    return next((h for h in pl['heroes'] if int(h['id']) == int(uid)), None)


# ------------------------------------------------------------------ kho / deo / nang / ban
def h_list(g, pl, a, s):
    out = []
    for k, n in sorted(inv(pl).items(), key=lambda kv: [int(x) for x in kv[0].split(':')]):
        if n > 0:
            key, star = k.split(':')
            out += [int(key), int(star), int(n)]
    return pb.enc_common_vector(a_long=out)

def h_equip(g, pl, a, s):
    if len(a) < 3:
        return pb.enc_common_vector()
    h, key, star = _hero(pl, a[0]), int(a[1]), int(a[2])
    if not h:
        return pb.enc_common_vector()
    if key <= 0:
        _set_slot(h, 0, 0)
    elif _slot(h) != (key, star) and unused(pl, key, star) < 1:
        g.log(f'     bao vat: het {key}*{star}')
        return pb.enc_common_vector()
    else:
        _set_slot(h, key, star)
    g.save_player(pl)
    return pb.enc_common_vector(a_long=[int(h['id'])])

def unequip(pl, h):
    _set_slot(h, 0, 0)

def h_upgrade(g, pl, a, s):
    if len(a) < 3:
        return pb.enc_common_vector()
    uid, key, star = int(a[0]), int(a[1]), int(a[2])
    it = items().get(key)
    h = _hero(pl, uid) if uid else None
    if not it or star >= max_star(key):
        return pb.enc_common_vector()
    on_hero = h is not None and _slot(h) == (key, star)
    if not on_hero and unused(pl, key, star) < 1:
        return pb.enc_common_vector()
    need = cfg()['upgradeCost'][max(1, min(6, it['q'])) - 1]
    mats, items_cost, total = [], {}, 0
    for i in range(3, len(a) - 2, 3):
        mk, ms, mn = int(a[i]), int(a[i + 1]), int(a[i + 2])
        if mn <= 0:
            continue
        if ms > 0 and mk in items():
            if mk == key and ms == star and not on_hero:
                if unused(pl, mk, ms) < mn + 1:
                    return pb.enc_common_vector()
            elif unused(pl, mk, ms) < mn:
                return pb.enc_common_vector()
            mats.append((mk, ms, mn)); total += mn * value(mk, ms)
        else:
            items_cost[mk] = items_cost.get(mk, 0) + mn; total += mn * ITEM_VALUE
    if total < need or (items_cost and not econ.can_pay(pl, items=items_cost)):
        g.log(f'     bao vat: thieu diem nang sao {total}/{need}')
        return pb.enc_common_vector()
    rec = econ.pay(pl, items=items_cost) if items_cost else []
    for mk, ms, mn in mats:
        rec += _add(pl, mk, ms, -mn)
    rec += _add(pl, key, star, -1) + _add(pl, key, star + 1, 1)
    if on_hero:
        _set_slot(h, key, star + 1)
    g.save_player(pl)
    g.log(f'     bao vat {it["name"]}: {star} -> {star + 1} sao')
    return pb.enc_common_vector(a_long=g.merge_received(rec))

def h_sell(g, pl, a, s):
    if len(a) < 3:
        return pb.enc_common_vector()
    key, star, n = int(a[0]), int(a[1]), int(a[2])
    it = items().get(key)
    if not it or n <= 0 or unused(pl, key, star) < n:
        return pb.enc_common_vector()
    price = it['sell'][min(star, len(it['sell'])) - 1] if it['sell'] else 0
    rec = _add(pl, key, star, -n) + econ.grant(pl, [(econ.GOLD, int(price) * n)])
    g.save_player(pl)
    return pb.enc_common_vector(a_long=rec)


# ------------------------------------------------------------------ lo ren than khi
def _month(pl):
    m = pl.setdefault('artifact_forge', {})
    cur = time.strftime('%Y-%m')
    if m.get('month') != cur:
        m['month'], m['stone'] = cur, 0
    return m

def _secs_to_month_end():
    t = time.localtime()
    y, mo = (t.tm_year + (t.tm_mon == 12), 1 if t.tm_mon == 12 else t.tm_mon + 1)
    return max(0, int(time.mktime((y, mo, 1, 0, 0, 0, 0, 0, -1)) - time.time()))

def h_status(g, pl, a, s):
    key, star = (int(a[0]), int(a[1])) if len(a) >= 2 else (0, 0)
    m = _month(pl)
    return pb.enc_common_vector(a_long=[value(key, star) if key else 0, econ.count(pl, STONE),
                                        cfg()['numberStoneMax'], _secs_to_month_end(), 0, STONE, m['stone']])

def _decay_calc(pl, a):
    if len(a) < 3:
        return None
    key, star, n = int(a[0]), int(a[1]), int(a[2])
    if key not in items() or n <= 0 or unused(pl, key, star) < n:
        return None
    m = _month(pl)
    stone = min(value(key, star) * n, max(0, cfg()['numberStoneMax'] - m['stone']))
    return key, star, n, stone, 1000 * n

def h_decay_preview(g, pl, a, s):
    r = _decay_calc(pl, a)
    if not r:
        return pb.enc_common_vector()
    return pb.enc_common_vector(a_long=[econ.GOLD, r[4], econ.MAT, 1, STONE, r[3]])

def h_decay(g, pl, a, s):
    r = _decay_calc(pl, a)
    if not r:
        return pb.enc_common_vector()
    key, star, n, stone, gold = r
    rec = _add(pl, key, star, -n) + econ.grant(pl, [(econ.GOLD, gold), (econ.MAT, 1, STONE, stone)])
    _month(pl)['stone'] += stone
    g.save_player(pl)
    return pb.enc_common_vector(a_long=rec)

def recipe(divine, star):
    """[(ma, sao, so)], da cho than khi `divine` sao `star` (7..12)."""
    ups = cfg()['upgradeArtifacts']
    row = next((u for u in ups if int(u['star']) == int(star)), None)
    art = links().get(int(divine))
    if not row or not art:
        return None
    ing = []
    for k in range(1, 6):
        n = int(row.get('divineCopy%dStar' % k, 0))
        if n:
            ing.append((int(divine), 6 + k, n))
    if int(row.get('artifactCopy1Star', 0)):
        ing.append((art, 1, int(row['artifactCopy1Star'])))
    if int(row.get('artifactCopy6Star', 0)):
        ing.append((art, 6, int(row['artifactCopy6Star'])))
    return ing, int(row['stone'])

def h_manufacture(g, pl, a, s):
    if len(a) < 2:
        return pb.enc_common_vector()
    divine, star = int(a[0]), int(a[1])
    r = recipe(divine, star)
    if not r:
        return pb.enc_common_vector()
    ing, stone = r
    if any(unused(pl, k, st) < n for k, st, n in ing) or not econ.can_pay(pl, items={STONE: stone}):
        g.log(f'     lo ren: thieu nguyen lieu than khi {divine}*{star}: {ing} + {stone} da')
        return pb.enc_common_vector()
    rec = econ.pay(pl, items={STONE: stone})
    for k, st, n in ing:
        rec += _add(pl, k, st, -n)
    rec += _add(pl, divine, star, 1)
    g.save_player(pl)
    g.log(f'     lo ren: than khi {divine} {star} sao')
    return pb.enc_common_vector(a_long=rec)

def _reverse_calc(pl, a):
    if len(a) < 2:
        return None
    key, star = int(a[0]), int(a[1])
    if star < 7 or unused(pl, key, star) < 1:
        return None
    return recipe(key, star)

def h_reverse_preview(g, pl, a, s):
    r = _reverse_calc(pl, a)
    if not r:
        return pb.enc_common_vector()
    ing, stone = r
    out = [econ.MAT, 1, STONE, stone]
    for k, st, n in ing:
        out += [econ.ARTI, k, st, n]
    return pb.enc_common_vector(a_long=out)

def h_reverse(g, pl, a, s):
    r = _reverse_calc(pl, a)
    if not r:
        return pb.enc_common_vector()
    ing, stone = r
    key, star = int(a[0]), int(a[1])
    rec = _add(pl, key, star, -1) + econ.grant(pl, [(econ.MAT, 1, STONE, stone)])
    for k, st, n in ing:
        rec += _add(pl, k, st, n)
    g.save_player(pl)
    return pb.enc_common_vector(a_long=rec)

def _return_calc(pl, a):
    if len(a) < 2:
        return None
    key, star = int(a[0]), int(a[1])
    if not 2 <= star <= 6 or unused(pl, key, star) < 1:
        return None
    return key, star, value(key, star) - value(key, 1)

def h_return_preview(g, pl, a, s):
    r = _return_calc(pl, a)
    if not r:
        return pb.enc_common_vector()
    return pb.enc_common_vector(a_long=[econ.ARTI, r[0], 1, 1, econ.MAT, 1, STONE, r[2]])

def h_return(g, pl, a, s):
    r = _return_calc(pl, a)
    if not r:
        return pb.enc_common_vector()
    key, star, stone = r
    rec = _add(pl, key, star, -1) + _add(pl, key, 1, 1) + econ.grant(pl, [(econ.MAT, 1, STONE, stone)])
    g.save_player(pl)
    return pb.enc_common_vector(a_long=rec)


# ------------------------------------------------------------------ tran dau
FLAT = (0, 1, 2, 3)
PCT = (100, 101, 102, 103)          # Cong/Thu/Mau/Toc % (don vi 0.1%)

def active_effects(h):
    """Cac dong hieu ung bao vat dang deo co tac dung voi tuong nay (loc he/nghe; dong co hero_avatar = TRAN:
    chi kich hoat khi dung tuong cua bao vat). Moi dong: {faction, clazz, [hero_avatar], point, [skill]}."""
    key, star = _slot(h)
    it = items().get(key)
    if not it or star <= 0:
        return []
    hr = gd.heroes().get(str(h['heroId']), {})
    fac = FACTION.get(str(hr.get('type', '')).lower(), 0)
    cls = CLASS.get(str(hr.get('class', '')).lower(), 0)
    out = []
    st = min(star, 12)
    while st > 1 and not it['eff'].get(st):      # bao vat chi co du lieu toi sao thap hon -> lay sao cao nhat co
        st -= 1
    for e in it['eff'].get(st, []):
        if int(e.get('faction', 0) or 0) not in (0, fac) or int(e.get('clazz', 0) or 0) not in (0, cls):
            continue
        if 'hero_avatar' in e and str(e['hero_avatar']) != str(hr.get('avatar')):
            continue
        out.append(e)
    return out

def _points(h):
    tot = {}
    for e in active_effects(h):
        p = e.get('point') or []
        for k, v in zip(p[::2], p[1::2]):
            tot[int(k)] = tot.get(int(k), 0) + v
    return tot

def hero_bonus(pl, h):
    tot = _points(h)
    if not tot:
        return None
    import battle
    base = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
    g = lambda k: tot.get(k, 0)
    return {'atk': g(0) + int(base.atk * g(100) / 1000), 'armor': g(1) + int(base.armor * g(101) / 1000),
            'hp': g(2) + int(base.hp_max * g(102) / 1000), 'speed': g(3) + int(base.speed * g(103) / 1000)}

def extra_points(pl, h):
    """Chi so phu (xuyen thu, mien ST, ST chuan, mien chong...) cua bao vat dang deo, gom ca TRAN."""
    return {k: v for k, v in _points(h).items() if k not in FLAT and k not in PCT}

def tran_info(h):
    """Thong tin TRAN dang kich hoat (de log/kiem tra): [(chiSo, kyNang)]."""
    return [(e.get('point'), e.get('skill')) for e in active_effects(h) if 'hero_avatar' in e]


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((253, 'h_list'), (202, 'h_equip'), (255, 'h_upgrade'), (259, 'h_sell'),
                      (1734, 'h_status'), (1735, 'h_decay_preview'), (1737, 'h_decay'), (1736, 'h_manufacture'),
                      (1739, 'h_reverse_preview'), (1738, 'h_reverse'), (1740, 'h_return_preview'),
                      (1741, 'h_return')):
        g.HANDLERS[sid] = m(name)
