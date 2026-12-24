# -*- coding: utf-8 -*-
"""itemuse.py - Dung vat pham trong Tui do: mo ruong / tui qua, ghep manh tuong, ghep manh bao vat.

Client (ItemListScene.ProcessKEvent):
  254 ITEM_SUMMON [loai, ma, so, (chiSoChon)] -> CV aLong = RECEIVED (BonusModel.ParseBonusReceived tu phan tu 0)
       roi PopupShowBonusEffect (tuong moi -> PopupSummonHeroes).
       loai 1 = vat pham tieu hao (ruong: db_item_consumable.preview), 2 = manh tuong, 3 = manh bao vat
       (db_item_manh: number_merge manh -> 1 phan thuong ngau nhien trong preview / tuong dung sao+he).
  269 ITEM_SPECIAL_LIST [ma] -> LCV: v0 aLong = PREVIEW noi dung ruong, aString = 1 chuoi / muc;
       v1 aLong = 1 co / muc (so phan tu v1.aLong phai = so chuoi v0.aString, neu khong client bo qua).
Luat tu dat (khong co du lieu ti le): mo ta co 'toan bo' -> nhan het; con lai -> ngau nhien 1 muc moi lan mo.
"""
import random, collections
import econ, gamedata as gd
import pbwire as pb

MAX_HERO_PER_USE = 50
ELEMENT = {2: 'abyss', 4: 'forest', 5: 'dark', 6: 'light'}   # chu so cuoi ma manh tuong: Lua/Gio/Nuoc/Quy
_c = {}


def consumables():
    if 'c' not in _c:
        _c['c'] = {int(r['id']): r for r in gd.table('db_item_consumable')}
    return _c['c']

def shards():
    if 's' not in _c:
        _c['s'] = {(int(r['type']), int(r['id'])): r for r in gd.table('db_item_manh')}
    return _c['s']

def preview_of(row):
    try:
        return econ.parse_preview(gd.jlist(row.get('preview') or '[]'))
    except Exception:
        return []

def _hero_pool(row):
    """Manh tuong: tuong da phat hanh co sao goc = sao manh, loc he theo chu so cuoi ma (0 = moi he)."""
    star = int(gd.num(row.get('star'), 5))
    el = ELEMENT.get(int(row['id']) % 10)
    pool = [int(k) for k, h in gd.heroes().items()
            if int(gd.num(h.get('star'), 0)) == star and int(h.get('release') or 0) == 1
            and (el is None or str(h.get('type', '')).lower() == el)]
    return pool

def _roll(entries, times, rng):
    """Ngau nhien `times` lan, moi lan 1 muc -> gop so luong."""
    cnt = collections.Counter(rng.randrange(len(entries)) for _ in range(times))
    out = []
    for i, k in cnt.items():
        e = entries[i]
        if e[0] == econ.HERO:
            out += [e] * min(k, MAX_HERO_PER_USE)
        else:
            out += econ.scale([e], k)
    return out

def h_use(g, pl, a, s):
    if len(a) < 3:
        return pb.enc_common_vector()
    mt, iid, n = int(a[0]), int(a[1]), max(1, int(a[2]))
    have = econ.count(pl, iid, mt)
    rng = random.Random()
    if mt == 1:
        row = consumables().get(iid)
        ent = preview_of(row) if row else []
        if not ent:
            g.log(f'     dung vat pham {iid}: khong co noi dung'); return pb.enc_common_vector()
        n = min(n, have)
        if any(e[0] == econ.HERO for e in ent):      # ruong ra tuong: toi da 50 tuong / lan -> chi tru dung so ruong
            n = min(n, MAX_HERO_PER_USE)
        cost, times = n, n
        desc = (row.get('desc') or '').lower()
        if 'toàn bộ' in desc:
            heroes = [e for e in ent if e[0] == econ.HERO] * min(n, MAX_HERO_PER_USE)
            gain = econ.scale([e for e in ent if e[0] != econ.HERO], n) + heroes
        elif len(a) >= 4 and 0 <= int(a[3]) < len(ent):     # ruong chon chi dinh: aLong[3] = muc da chon
            e = ent[int(a[3])]
            gain = [e] * min(n, MAX_HERO_PER_USE) if e[0] == econ.HERO else econ.scale([e], n)
        else:
            gain = _roll(ent, times, rng)
    else:
        row = shards().get((mt, iid))
        if not row:
            return pb.enc_common_vector()
        need = max(1, int(gd.num(row.get('number_merge'), 1)))
        times = min(n, have // need)
        if times <= 0:
            g.log(f'     ghep manh {iid}: thieu manh ({have}/{need})'); return pb.enc_common_vector()
        cost = times * need
        if mt == 3:
            gain = _roll(preview_of(row), times, rng)
        else:
            pool = _hero_pool(row)
            if not pool:
                return pb.enc_common_vector()
            gain = [(econ.HERO, rng.choice(pool)) for _ in range(min(times, MAX_HERO_PER_USE))]
            cost = len(gain) * need
    if n <= 0 or cost <= 0:
        return pb.enc_common_vector()
    k = econ._key(mt, iid)
    pl['items'][k] = have - cost
    rec = [econ.MAT, mt, iid, pl['items'][k], -cost]
    rec += econ.grant(pl, gain, new_hero_fn=lambda p, hid: g.new_hero(p, hid))
    g.save_player(pl)
    g.log(f'     dung {k} x{cost} -> {len(gain)} muc thuong')
    return pb.enc_common_vector(a_long=g.merge_received(rec))

def h_special_list(g, pl, a, s):
    row = consumables().get(int(a[0])) if a else None
    ent = preview_of(row) if row else []
    longs = econ.preview_longs(ent)
    return g._lcv((longs, [''] * len(ent)), ([0] * len(ent), []))


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((254, 'h_use'), (269, 'h_special_list')):
        g.HANDLERS[sid] = m(name)
