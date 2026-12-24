# -*- coding: utf-8 -*-
"""tower.py - Thap (Tower 1, TowerNewScene).

Service (DataSender, TowerNewScene.ProcessKEvent):
  216 TOWER_STATUS   req [] -> ListCommonVector:
        v0.aLong = [tangHienTai(id db_tower), luotCon, luotToiDa, demNguocMuaLuot, soLanQuet, quetToiDa, giaQuet]
        v1 = (khong doc), v2.. = nhat ky (TowerHistoryLog) -> de trong
  217 TOWER_BATTLE   req [uid tuong theo vi tri 0..5] -> PbListBattleResult (LuaBattleUtils.PlayBattle)
  257 TOWER_BUY_TURN req [soLuot] -> CV [kimCuong (GameContext.m_Gem), luotCon, demNguoc]
  290 TOWER_1_DAILY_SMASH req [] -> CV [soLanQuet, quetToiDa, giaQuet, *RECEIVED] (BoxTowerDailySmashTower1)
  Loai tran: ModePlay.MODE_TOWER_OBLIVION = 3.
Du lieu tang: db_tower (id = tang; monster_id/monster_level; gold; promostone; item; hero_shard_*; bonus_rush = qua quet).
Luot danh, gia mua luot, so lan quet la server tu dat.
"""
import datetime, time
import econ, gamedata as gd
import battle as bt
import pbwire as pb

MAX_TURNS = 10          # luot danh moi ngay (thua moi mat luot)
TURN_GEM = 50           # gia mua 1 luot
SMASH_MAX = 3           # quet moi ngay
SMASH_COST = [0, 50, 100]


def _day():
    return datetime.date.today().toordinal()

def _floor(fid):
    return gd.by_id('db_tower').get(str(fid))

def max_floor():
    return len(gd.table('db_tower'))

def _state(player):
    t = player.setdefault('tower', {'floor': 1})
    if t.get('day') != _day():
        t.update({'day': _day(), 'turns': MAX_TURNS, 'smash': 0})
    return t

def _smash_cost(t):
    return SMASH_COST[min(t['smash'], len(SMASH_COST) - 1)]

def status_lcv(g, player):
    t = _state(player)
    v0 = [t['floor'], t['turns'], MAX_TURNS, 0, t['smash'], SMASH_MAX, _smash_cost(t)]
    return g._lcv((v0, []), ([], []))

def floor_reward(row):
    r = []
    if gd.num(row.get('gold')):
        r += [1, int(gd.num(row['gold']))]
    if gd.num(row.get('promostone')):
        r += [3, 1, econ.ITEM_PROMO_STONE, int(gd.num(row['promostone']))]
    if gd.num(row.get('item')):
        r += [3, 1, int(gd.num(row['item'])), 1]
    if gd.num(row.get('hero_shard_id')) and gd.num(row.get('hero_shard_num')):
        r += [3, 2, int(gd.num(row['hero_shard_id'])), int(gd.num(row['hero_shard_num']))]
    return r


# ------------------------------------------------------------------ handler
def h_status(g, player, a, s):
    res = status_lcv(g, player)
    g.save_player(player)
    return res

def h_battle(g, player, a, s):
    t = _state(player)
    row = _floor(t['floor'])
    if not row:
        g.log('     thap: da het tang')
        return b''
    if t['turns'] <= 0:
        g.log('     thap: het luot')
        return b''
    t1 = bt.team_from_player(player, a[:7]) or \
        bt.team_from_player(player, [h['id'] for h in player['heroes'][:5]])
    ids = gd.jlist(row.get('monster_id'))
    lvs = gd.jlist(row.get('monster_level'))
    t2 = bt.team_from_monsters(ids[0], lvs[0]) if ids and lvs else []
    sim = bt.simulate(t1, t2, seed=int(time.time()))
    win = sim['win']
    bonus = []
    if win == 1:
        bonus = econ.grant(player, econ.parse_preview(floor_reward(row)), g.new_hero)
        t['floor'] = min(int(t['floor']) + 1, max_floor() + 1)
        t['best'] = max(int(t.get('best', 0)), int(t['floor']) - 1)
    else:
        t['turns'] -= 1
    g.save_player(player)
    g.log(f'     thap tang {row["id"]} (cap quai {row.get("level")}): doi1={len(t1)} doi2={len(t2)} '
          f'thang={win == 1} luot con={t["turns"]}')
    res = bt.enc_battle_result(t1, t2, sim)
    g.push(216, status_lcv(g, player))
    return bt.enc_list_battle_result([res], win, bonus=bonus, attacker=g.attacker_cv(player),
                                     defender=pb.enc_common_vector(a_long=[0, 0, 0, int(gd.num(row.get('level'), 1))],
                                                                   a_string=['Tháp tầng %s' % row['id']]),
                                     battle_id=int(time.time()), battle_type=3, battle_mode=1,
                                     atk_power=sum(u.power() for u in t1), def_power=sum(u.power() for u in t2),
                                     star=3 if win == 1 else 0)

def h_buy_turn(g, player, a, s):
    t = _state(player)
    n = max(1, int(a[0])) if a else 1
    cost = TURN_GEM * n
    if econ.can_pay(player, gem=cost):
        econ.pay(player, gem=cost)
        t['turns'] += n
        g.save_player(player)
        g.log(f'     thap: mua {n} luot (-{cost} KC)')
    return pb.enc_common_vector(a_long=[int(player.get('diamond', 0)), t['turns'], 0])

def h_smash(g, player, a, s):
    t = _state(player)
    best = int(t.get('best', int(t['floor']) - 1))
    row = _floor(best) if best >= 1 else None
    rec = []
    cost = _smash_cost(t)
    if row and t['smash'] < SMASH_MAX and econ.can_pay(player, gem=cost):
        if cost:
            rec += econ.pay(player, gem=cost)
        rec += econ.grant(player, econ.parse_preview(gd.jlist(row.get('bonus_rush'))), g.new_hero)
        t['smash'] += 1
        g.save_player(player)
        g.log(f'     thap: quet tang {best} lan {t["smash"]}: {rec}')
    return pb.enc_common_vector(a_long=[t['smash'], SMASH_MAX, _smash_cost(t)] + rec)


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((216, 'h_status'), (217, 'h_battle'), (257, 'h_buy_turn'), (290, 'h_smash')):
        g.HANDLERS[sid] = m(name)
