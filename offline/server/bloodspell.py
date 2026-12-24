# -*- coding: utf-8 -*-
"""bloodspell.py - Huyet chu thuat (BloodSpell, Lang ren -> 'BloodSpell').

Client: _GLua/BloodSpell (BloodSpellRoot.processKEvent, BloodSpellDataSender, BloodSpellDbManager).
Mo khi CS.GameContext.m_PlayerLevel >= 500 (FVCellFunction.lua) - client tu chan.
Du lieu db_blood_fusion: 18 Canh gioi (Huyet Nguyen .. Huyet To); moi canh gioi 15 ky nang:
  data = 15 cap [chiSo, giaTri] (LuaGenPoints: 0 ATK, 1 ARMOR, 2 HP, 3 SPEED, 95/50/1104/58/52/98 dac biet),
  exp[k] = diem can de Dot pha ky nang k, upgrade = diem can de len canh gioi NAY (canh gioi 1 = -1),
  level_unlock = cap nguoi choi toi thieu cua canh gioi.

Service (CV tru 1717 la LCV - GameServices.lua):
1720 STATUS        -> [idFloor, idSkill(so ky nang da mo 0..15), curPoint, maxPoint, perm/phut, giayToiLanCongTiep, bonus/phut]
1723 POINT         -> [curPoint, giayToiLanCongTiep]   (client goi lai khi dem nguoc ve 0)
1722 UNLOCK_SKILL  -> client bo qua noi dung, choi hieu ung roi goi 1720
1721 UNLOCK_FLOOR  -> nhu tren
1717 STATUS_HERO   -> LCV v0=[maxSlot, currentSlot, feeUnlocked(KC)], v1=[uid tuong cong huong theo o]
1718 ADD_HERO req [uid theo tung o dang mo] -> CV [uid...]
1719 UNLOCK_SLOT   -> CV [currentSlot, feeUnlocked, *RECEIVED(tru KC)]

Diem (tu thiet ke, server goc khong co du lieu): moi phut cong perm + bonus, dung khi dat maxPoint.
  perm  = 1000 + 200*(canhGioi-1)
  bonus = tong (sao * cap // 5) cua cac tuong cong huong
Chi so ky nang da mo duoc cong cho cac tuong cong huong trong tran (battle.team_from_player -> bonus_for).
"""
import time
import econ, gamedata as gd
import pbwire as pb

TICK = 60
MAX_SLOT = 5
SLOT_FEE = {2: 500, 3: 1000, 4: 2000, 5: 3000}   # KC de mo o thu n
LEVEL_REQUIRE = 500


_FLOORS = []

def floors():
    if not _FLOORS:
        _FLOORS.extend(_floors())
    return _FLOORS

def _floors():
    out = []
    for r in gd.table('db_blood_fusion'):
        data = [int(x) for x in _flat(gd.jlist(r.get('data')))]
        out.append({'id': int(r['id']), 'name': r.get('name', ''),
                    'level': int(gd.num(r.get('level_unlock'), 0)),
                    'skills': [(data[i], data[i + 1]) for i in range(0, len(data) - 1, 2)],
                    'exp': [int(x) for x in gd.jlist(r.get('exp'))],
                    'upgrade': int(gd.num(r.get('upgrade'), -1))})
    out.sort(key=lambda f: f['id'])
    return out

def _flat(x):
    for v in x:
        if isinstance(v, list):
            yield from _flat(v)
        else:
            yield v

def _floor(fid):
    for f in floors():
        if f['id'] == fid:
            return f
    return None


def state(player):
    st = player.setdefault('bloodspell', {})
    st.setdefault('floor', 1)
    st.setdefault('skill', 0)
    st.setdefault('point', 0)
    st.setdefault('slot', 1)
    st.setdefault('heroes', [])
    st.setdefault('tick', int(time.time()))
    return st

def max_point(st):
    f = _floor(st['floor'])
    if not f:
        return 0
    if st['skill'] < len(f['exp']):
        return f['exp'][st['skill']]
    nxt = _floor(st['floor'] + 1)
    return max(0, nxt['upgrade']) if nxt else 0

def perm(st):
    return 1000 + 200 * (int(st['floor']) - 1)

def bonus(player, st):
    byid = {int(h['id']): h for h in player['heroes']}
    tot = 0
    for uid in st['heroes']:
        h = byid.get(int(uid))
        if h:
            tot += int(h.get('star', 1)) * int(h.get('level', 1)) // 5
    return tot

def accrue(player, st, now=None):
    """Cong diem theo so phut troi qua; tra ve so giay toi lan cong tiep."""
    now = int(now or time.time())
    mp = max_point(st)
    mins = max(0, (now - int(st['tick'])) // TICK)
    if mins:
        st['tick'] = int(st['tick']) + mins * TICK
        if mp > 0:
            st['point'] = min(mp, int(st['point']) + mins * (perm(st) + bonus(player, st)))
    if mp > 0 and st['point'] >= mp:
        st['tick'] = now                     # day roi: khong tich them thoi gian
        return 0
    return TICK - (now - int(st['tick']))

def bonus_for(player, uid):
    """Chi so cong them cho tuong uid (chi tuong cong huong): {'atk','armor','hp','speed'}."""
    st = player.get('bloodspell')
    out = {'atk': 0, 'armor': 0, 'hp': 0, 'speed': 0}
    if not st or int(uid) not in [int(x) for x in st.get('heroes', [])]:
        return out
    key = {0: 'atk', 1: 'armor', 2: 'hp', 3: 'speed'}
    for f in floors():
        if f['id'] > st['floor']:
            break
        n = len(f['skills']) if f['id'] < st['floor'] else st['skill']
        for t, v in f['skills'][:n]:
            if t in key:
                out[key[t]] += v
    return out


def extra_points(player, h):
    """Chi so phu cua Huyet Thuat (Khang xuyen thu, Mien ST, Khang chi mang...) -> battle.POINT_MODS."""
    st = player.get('bloodspell')
    out = {}
    if not st or int(h['id']) not in [int(x) for x in st.get('heroes', [])]:
        return out
    for f in floors():
        if f['id'] > st['floor']:
            break
        n = len(f['skills']) if f['id'] < st['floor'] else st['skill']
        for t, v in f['skills'][:n]:
            if t not in (0, 1, 2, 3):
                out[int(t)] = out.get(int(t), 0) + v
    return out


# ------------------------------------------------------------------ handler
def _status_cv(player, st, nxt):
    return pb.enc_common_vector(a_long=[st['floor'], st['skill'], st['point'], max_point(st),
                                        perm(st), max(0, nxt), bonus(player, st)])

def h_status(g, player, a, s):
    st = state(player)
    nxt = accrue(player, st)
    g.save_player(player)
    return _status_cv(player, st, nxt)

def h_point(g, player, a, s):
    st = state(player)
    nxt = accrue(player, st)
    g.save_player(player)
    return pb.enc_common_vector(a_long=[st['point'], max(0, nxt)])

def h_unlock_skill(g, player, a, s):
    st = state(player)
    accrue(player, st)
    f = _floor(st['floor'])
    mp = max_point(st)
    if not f or st['skill'] >= len(f['exp']) or st['point'] < mp:
        g.log(f'     huyet chu: chua du diem dot pha ({st["point"]}/{mp})')
        return pb.enc_common_vector()
    st['point'] -= mp
    st['skill'] += 1
    st['tick'] = int(time.time())
    g.save_player(player)
    t, v = f['skills'][st['skill'] - 1]
    g.log(f'     huyet chu: mo ky nang {st["skill"]}/15 cua {f["name"]} (chi so {t} +{v})')
    return pb.enc_common_vector(a_long=[st['floor'], st['skill']])

def h_unlock_floor(g, player, a, s):
    st = state(player)
    accrue(player, st)
    f = _floor(st['floor'])
    nxt = _floor(st['floor'] + 1)
    mp = max_point(st)
    if not f or not nxt or st['skill'] < len(f['exp']):
        return pb.enc_common_vector()
    if int(player.get('level', 1)) < nxt['level']:
        g.log(f'     huyet chu: can cap {nxt["level"]} de len {nxt["name"]}')
        return pb.enc_common_vector()
    if st['point'] < mp:
        g.log(f'     huyet chu: chua du diem len canh gioi ({st["point"]}/{mp})')
        return pb.enc_common_vector()
    st['point'] -= mp
    st['floor'] += 1
    st['skill'] = 0
    st['tick'] = int(time.time())
    g.save_player(player)
    g.log(f'     huyet chu: len canh gioi {st["floor"]} {nxt["name"]}')
    return pb.enc_common_vector(a_long=[st['floor'], st['skill']])

def _fee(st):
    return SLOT_FEE.get(int(st['slot']) + 1, 0)

def h_status_hero(g, player, a, s):
    st = state(player)
    own = {int(h['id']) for h in player['heroes']}
    st['heroes'] = [u for u in st['heroes'] if int(u) in own][:st['slot']]
    rows = [([MAX_SLOT, st['slot'], _fee(st)], [])]
    if st['heroes']:
        rows.append((list(st['heroes']), []))
    return g._lcv(*rows)

def h_add_hero(g, player, a, s):
    st = state(player)
    accrue(player, st)                       # chot diem theo toc do cu truoc khi doi tuong
    own = {int(h['id']) for h in player['heroes']}
    out, seen = [], set()
    for u in a[:st['slot']]:
        u = int(u)
        if u > 0 and u in own and u not in seen:
            seen.add(u); out.append(u)
    st['heroes'] = out
    g.save_player(player)
    g.log(f'     huyet chu: cong huong {out} -> bonus {bonus(player, st)}/phut')
    return pb.enc_common_vector(a_long=out)

def h_unlock_slot(g, player, a, s):
    st = state(player)
    fee = _fee(st)
    if st['slot'] >= MAX_SLOT or not fee or not econ.can_pay(player, gem=fee):
        g.log(f'     huyet chu: khong mo duoc o (o {st["slot"]}/{MAX_SLOT}, phi {fee})')
        return pb.enc_common_vector()
    rec = econ.pay(player, gem=fee)
    st['slot'] += 1
    g.save_player(player)
    g.log(f'     huyet chu: mo o {st["slot"]} (-{fee} KC)')
    return pb.enc_common_vector(a_long=[st['slot'], _fee(st)] + rec)


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((1720, 'h_status'), (1723, 'h_point'), (1722, 'h_unlock_skill'), (1721, 'h_unlock_floor'),
                      (1717, 'h_status_hero'), (1718, 'h_add_hero'), (1719, 'h_unlock_slot')):
        g.HANDLERS[sid] = m(name)
