# -*- coding: utf-8 -*-
"""skinstar.py - Trang phuc (skin): so huu, nang sao, chon sao hieu ung, cong chi so.

Client (Lua HES*, HfxHeroSkinEffectUpStar):
  473 HERO_EFFECT_SKIN_STATUS [-1 | heroKey] -> CV aLong bo ba [skinId, sao, saoDangDung] (pareHeroSkinList).
  474 HERO_EFFECT_SKIN_UPGRADE [skinId]      -> CV aLong [skinId, saoMoi, RECEIVED...] (parseSkinUpgrade);
       client tu goi 207 (cap nhat chi so) roi 475 chon sao moi.
  475 HERO_EFFECT_SKIN_STAR_CHOOSE [skinId, sao] -> CV aLong [skinId, sao].
Du lieu: db_hero_skin__30373 (point = sao 0, point1..5 = sao 1..5), db_skin_collection (item_use_id = vat pham
skin, number_required[sao hien tai] = so vat pham de len sao tiep). Skin thuoc tuong theo db hero.skin_id.
Chi so MOI skin so huu (co vat pham skin hoac da nang sao) cong cho TOAN BO tuong, khong can mac.
"""
import json, os
import econ, gamedata as gd
import pbwire as pb

MAX_STAR = 5
_c = {}


def skins():
    if 's' not in _c:
        out = {}
        rows = json.load(open(os.path.join(gd.TXT, 'db_hero_skin__30373'), encoding='utf-8-sig'))
        col = {int(r['skin_id']): r for r in json.load(open(os.path.join(gd.TXT, 'db_skin_collection'),
                                                             encoding='utf-8-sig'))}
        for r in rows:
            sid = int(r['id'])
            pts = []
            for key in ['point'] + ['point%d' % i for i in range(1, MAX_STAR + 1)]:
                try:
                    pts.append(json.loads(r.get(key) or '[]'))
                except Exception:
                    pts.append([])
            c = col.get(sid, {})
            out[sid] = {'id': sid, 'name': r.get('name', ''), 'pts': pts,
                        'item': int(c.get('item_use_id') or sid), 'need': gd.jlist(c.get('number_required') or '[1,1,2,2,3]')}
        _c['s'] = out
    return _c['s']

def hero_skins(hero_key):
    if 'h' not in _c:
        m = {}
        for k, h in gd.heroes().items():
            try:
                m[int(k)] = [int(x) for x in gd.jlist(h.get('skin_id') or '[]')]
            except Exception:
                m[int(k)] = []
        _c['h'] = m
    return _c['h'].get(int(hero_key), [])

def state(pl):
    return pl.setdefault('skin_star', {})

def owned(pl, sid):
    sk = skins().get(int(sid))
    return bool(sk) and (str(sid) in state(pl) or econ.count(pl, sk['item']) > 0)

def star(pl, sid):
    return int(state(pl).get(str(sid), [0, 0])[0])

def _triple(pl, sid):
    st = state(pl).get(str(sid), [0, 0])
    return [int(sid), int(st[0]), int(st[1])]

def h_status(g, pl, a, s):
    key = int(a[0]) if a else -1
    ids = hero_skins(key) if key > 0 else sorted(skins())
    out = []
    for sid in ids:
        if owned(pl, sid):
            out += _triple(pl, sid)
    return pb.enc_common_vector(a_long=out)

def h_upgrade(g, pl, a, s):
    sid = int(a[0]) if a else 0
    sk = skins().get(sid)
    cur = star(pl, sid)
    if not sk or cur >= MAX_STAR or not owned(pl, sid):
        return pb.enc_common_vector()
    need = int(sk['need'][cur]) if cur < len(sk['need']) else 1
    if not econ.can_pay(pl, items={sk['item']: need}):
        g.log(f'     skin {sid}: thieu vat pham {sk["item"]} x{need}')
        return pb.enc_common_vector()
    rec = econ.pay(pl, items={sk['item']: need})
    state(pl)[str(sid)] = [cur + 1, cur + 1]
    g.save_player(pl)
    g.log(f'     skin {sid}: sao {cur} -> {cur + 1}')
    return pb.enc_common_vector(a_long=[sid, cur + 1] + g.merge_received(rec))

def h_choose(g, pl, a, s):
    if len(a) >= 2:
        sid, st = int(a[0]), int(a[1])
        cur = state(pl).get(str(sid))
        if cur and 0 <= st <= cur[0]:
            cur[1] = st
            g.save_player(pl)
    return pb.enc_common_vector(a_long=list(a[:2]))

# ------------------------------------------------------------------ chi so
# Skin cong chi so cho TOAN BO tuong: moi skin SO HUU (theo sao da nang) cong vao moi tuong, khong can mac.
_memo = {}

def owned_list(pl):
    return [sid for sid in sorted(skins()) if owned(pl, sid)]

def _points(pl, h=None):
    key = (id(pl), tuple(sorted((k, tuple(v)) for k, v in state(pl).items())), len(pl.get('items') or {}))
    if _memo.get('k') == key:
        return _memo['v']
    tot = {}
    for sid in owned_list(pl):
        lst = skins()[sid]['pts']
        for e in lst[min(star(pl, sid), len(lst) - 1)] or []:
            p = e.get('point') or []
            for k, v in zip(p[::2], p[1::2]):
                tot[int(k)] = tot.get(int(k), 0) + v
    _memo['k'], _memo['v'] = key, tot
    return tot

def hero_owned(pl, hero_key):
    """Skin cua tuong nay da so huu -> PbHero.skins (field 23 = HeroModel.m_ListSkinIdUnlock: co mau + nut nang sao)."""
    return [sid for sid in hero_skins(hero_key) if owned(pl, sid)]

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
    for sid, name in ((473, 'h_status'), (474, 'h_upgrade'), (475, 'h_choose')):
        g.HANDLERS[sid] = m(name)
