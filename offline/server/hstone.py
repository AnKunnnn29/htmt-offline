# -*- coding: utf-8 -*-
"""hstone.py - Da tuong (Hero Stone), db_hero_stone (26 da: 7 loai, moi loai nhieu sao; id -> id+1 khi nang).

Client (PopupUpgradeHeroStone.ProcessKEvent @0x1feaba8, bang nhay 232..238):
  PbHero.treasure (truong 9) -> HeroModel.m_StoneId (ImportFromPbHero: [pb+0x40] -> [hero+0x9c]). 0 = chua mo.
  231 HERO_UNLOCK_STONE [uid]              -> CV [stoneId] + day 207 (tuong cap >= 40, HERO_LEVEL_UNLOCK_STONE).
  232 HERO_UPGRADE_STONE [uid, khoaThuocTinh] -> CV aLong [stoneIdMoi, RECEIVED...] aString [moTaMoi, moTaChoLuu]
  235 HERO_CONVERT_STONE [uid]             -> CV aLong [stoneId, RECEIVED...] aString [moTaChoLuu]; hien nut Luu
  236 HERO_GET_STONE_INFO [uid]            -> CV aString [moTaHienTai, moTaChoLuu] (JSON hieu ung, HeroStoneModel.parseDesc)
  238 HERO_SAVE_CONVERTED_STONE []         -> ap thuoc tinh cho luu cua tuong vua doi.
Thuoc tinh: moi effectK (K=1..3) la danh sach lua chon; da cua tuong giu 1 lua chon moi nhom (chi so).
Nang khong khoa = quay lai lua chon; khoa = giu chi so (ton gem_retain_effect kim cuong).
Chi phi: upgrade_cost_gold + upgrade_cost_dust Bui ma thuat (3) cua da hien tai, + convert_upgrade_epic theo phai
(da cam 6 sao tro len). Doi: convert_cost_gold + convert_cost_dust.
"""
import json, os, random
import econ, gamedata as gd
import pbwire as pb

UNLOCK_LEVEL = 40
DUST = econ.ITEM_MAGIC_DUST
# Danh so PointModel (FACTION_*/CLASS_* phia server) - dung cho truong faction/clazz trong hieu ung db.
# Kiem chung: dong clazz 2 hien 'Kich hoat voi vai tro: Tien Phong' (= warrior). Truoc day dung nham HeroClass client.
FACTION = {'shadow': 1, 'abyss': 2, 'fortress': 3, 'forest': 4, 'dark': 5, 'light': 6}
CLASS = {'mage': 1, 'warrior': 2, 'priest': 3, 'ranger': 4, 'assassin': 5}
_c = {}


def stones():
    if 'st' not in _c:
        out = {}
        for r in json.load(open(os.path.join(gd.TXT, 'db_hero_stone'), encoding='utf-8')):
            groups = []
            for k in (1, 2, 3):
                v = (r.get('effect%d' % k) or '').strip()
                if v:
                    try:
                        groups.append(json.loads(v))
                    except Exception:
                        pass
            epic = {}
            try:
                for e in json.loads(r.get('convert_upgrade_epic') or 'null') or []:
                    epic[int(e['faction'])] = gd.jlist(e.get('data_upgrade') or '[]')
            except Exception:
                pass
            out[int(r['id'])] = {'id': int(r['id']), 'type': int(r['type_stone']), 'star': int(r['star']),
                                 'ug': int(r['upgrade_cost_gold']), 'ud': int(r['upgrade_cost_dust']),
                                 'cg': int(r['convert_cost_gold']), 'cd': int(r['convert_cost_dust']),
                                 'gem': int(gd.num(r.get('gem_retain_effect'), 0)), 'groups': groups, 'epic': epic}
        _c['st'] = out
    return _c['st']

def _hero(pl, uid):
    return next((h for h in pl['heroes'] if int(h['id']) == int(uid)), None)

def _fc(h):
    hr = gd.heroes().get(str(h['heroId']), {})
    return FACTION.get(str(hr.get('type', '')).lower(), 0), CLASS.get(str(hr.get('class', '')).lower(), 0)

def _ok(e, fac, cls):
    return int(e.get('faction', 0) or 0) in (0, fac) and int(e.get('clazz', 0) or 0) in (0, cls)

def _roll(h, sid, keep=None):
    fac, cls = _fc(h)
    out = []
    for gi, grp in enumerate(stones()[sid]['groups']):
        idx = [i for i, e in enumerate(grp) if _ok(e, fac, cls)] or list(range(len(grp)))
        if keep and gi < len(keep) and keep[gi] < len(grp):
            out.append(keep[gi])
        else:
            out.append(random.choice(idx))
    return out

def _entries(sid, roll):
    st = stones().get(int(sid))
    if not st:
        return []
    return [st['groups'][g][i] for g, i in enumerate(roll or []) if g < len(st['groups']) and i < len(st['groups'][g])]

def desc(sid, roll):
    # HeroStoneModel.parseDesc chi doc 1 object {clazz, faction, point:[k,v,k,v...]} (khong phai mang):
    # gop cac lua chon thanh 1 object; dieu kien phai/nghe lay tu lua chon co rang buoc dau tien.
    ent = _entries(sid, roll)
    pts = [x for e in ent for x in (e.get('point') or [])]
    cz = next((int(e.get('clazz', 0) or 0) for e in ent if int(e.get('clazz', 0) or 0)), 0)
    fc = next((int(e.get('faction', 0) or 0) for e in ent if int(e.get('faction', 0) or 0)), 0)
    return json.dumps({'clazz': cz, 'faction': fc, 'point': pts}, separators=(',', ':'))

def _state(h):
    s = h.setdefault('stone', {})
    sid = int(h.get('treasure', 0))
    if sid and not s.get('roll'):
        s['roll'] = _roll(h, sid)
    return s

def _push(g, h, pl=None):
    g.push(207, pb.enc_list_hero([h], pl))


def h_unlock(g, pl, a, s):
    h = _hero(pl, a[0]) if a else None
    if not h or int(h.get('level', 1)) < UNLOCK_LEVEL:
        return pb.enc_common_vector()
    if not int(h.get('treasure', 0)):
        h['treasure'] = 1
        h['stone'] = {'roll': _roll(h, 1)}
        g.save_player(pl)
        g.log(f'     da tuong: mo cho tuong {h["id"]}')
    _push(g, h, pl)
    return pb.enc_common_vector(a_long=[int(h['treasure'])])

def h_upgrade(g, pl, a, s):
    h = _hero(pl, a[0]) if a else None
    lock = len(a) > 1 and int(a[1]) != 0
    if not h or not int(h.get('treasure', 0)):
        return pb.enc_common_vector()
    sid = int(h['treasure']); st = stones()[sid]
    if sid + 1 not in stones():
        return pb.enc_common_vector()
    fac, _ = _fc(h)
    items = {DUST: st['ud']}
    ep = st['epic'].get(fac) or []
    if len(ep) >= 4 and ep[0] == econ.MAT:
        items[int(ep[2])] = items.get(int(ep[2]), 0) + int(ep[3])
    gem = st['gem'] if lock else 0
    if not econ.can_pay(pl, st['ug'], gem, items=items):
        g.log(f'     da tuong: thieu vang/bui/kc de nang da {sid}')
        return pb.enc_common_vector()
    rec = econ.pay(pl, st['ug'], gem, items=items)
    state = _state(h)
    h['treasure'] = sid + 1
    state['roll'] = _roll(h, sid + 1, keep=state.get('roll') if lock else None)
    state.pop('pending', None)
    g.save_player(pl)
    g.log(f'     da tuong {h["id"]}: {sid} -> {sid + 1}' + (' (khoa thuoc tinh)' if lock else ''))
    _push(g, h, pl)
    # Client (PopupUpgradeHeroStone, nhanh 'Data upgrade') doc aString[0] = thuoc tinh moi, aString[1] = cho luu;
    # thieu aString -> ArgumentOutOfRange lap moi khung hinh.
    return pb.enc_common_vector(a_long=[sid + 1] + g.merge_received(rec),
                                a_string=[desc(sid + 1, state['roll']), '[]'])

def h_convert(g, pl, a, s):
    h = _hero(pl, a[0]) if a else None
    if not h or not int(h.get('treasure', 0)):
        return pb.enc_common_vector()
    sid = int(h['treasure']); st = stones()[sid]
    if not econ.can_pay(pl, st['cg'], 0, items={DUST: st['cd']}):
        return pb.enc_common_vector()
    rec = econ.pay(pl, st['cg'], 0, items={DUST: st['cd']})
    _state(h)['pending'] = _roll(h, sid)
    pl['stone_pending_hero'] = int(h['id'])
    g.save_player(pl)
    nxt = desc(sid, _state(h)['pending'])
    return pb.enc_common_vector(a_long=[sid] + g.merge_received(rec), a_string=[nxt, nxt])

def h_info(g, pl, a, s):
    h = _hero(pl, a[0]) if a else None
    if not h or not int(h.get('treasure', 0)):
        return pb.enc_common_vector(a_string=['[]', '[]'])
    sid = int(h['treasure']); state = _state(h)
    nxt = desc(sid, state['pending']) if state.get('pending') else '[]'
    return pb.enc_common_vector(a_string=[desc(sid, state['roll']), nxt])

def h_save(g, pl, a, s):
    h = _hero(pl, pl.get('stone_pending_hero', 0))
    if not h:
        return pb.enc_common_vector()
    state = _state(h)
    if state.get('pending'):
        state['roll'] = state.pop('pending')
        g.save_player(pl)
        _push(g, h, pl)
    return pb.enc_common_vector(a_long=[int(h['treasure'])])


def hero_bonus(pl, h):
    sid = int(h.get('treasure', 0))
    if not sid:
        return None
    fac, cls = _fc(h)
    flat = {0: 0, 1: 0, 2: 0, 3: 0}
    pct = {100: 0, 101: 0, 102: 0}
    for e in _entries(sid, _state(h).get('roll')):
        if not _ok(e, fac, cls):
            continue
        p = e.get('point') or []
        for k, v in zip(p[::2], p[1::2]):
            if k in flat:
                flat[k] += v
            elif k in pct:
                pct[k] += v
    import battle
    base = battle.Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
    return {'atk': flat[0] + int(base.atk * pct[100] / 1000), 'armor': flat[1] + int(base.armor * pct[101] / 1000),
            'hp': flat[2] + int(base.hp_max * pct[102] / 1000), 'speed': flat[3]}

def extra_points(pl, h):
    """Chi so phu cua Hon thach (ST ky nang, Chinh xac, Chan, Chi mang, Xuyen thu...) -> battle.POINT_MODS."""
    sid = int(h.get('treasure', 0))
    if not sid:
        return {}
    fac, cls = _fc(h)
    out = {}
    for e in _entries(sid, _state(h).get('roll')):
        if not _ok(e, fac, cls):
            continue
        p = e.get('point') or []
        for k, v in zip(p[::2], p[1::2]):
            if k not in (0, 1, 2, 3, 100, 101, 102, 103):
                out[int(k)] = out.get(int(k), 0) + v
    return out


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((231, 'h_unlock'), (232, 'h_upgrade'), (235, 'h_convert'), (236, 'h_info'), (238, 'h_save')):
        g.HANDLERS[sid] = m(name)
