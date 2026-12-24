# -*- coding: utf-8 -*-
"""
battle.py - Engine mo phong tran dau cho server offline.

Client chi PHAT LAI nhat ky tran do server tinh (BattleDataModel.lua:readBattleEvent):
  PbListBattleResult{aBattle:[PbBattleResult{team1,team2,aTurn:[PbHeroTurn{round,team,position,anger,
     aAttack:[PbHeroAttack{team,position,skillIndex,aListEffect:[ListPbEffect{aEffect:[PbEffect]}]}]}]}]}
  PbEffect{id,team,position,typeForClient,info[]}
    typeForClient 3 (IMPACT_CHANGE_HP): info=[1003 DEDUCT_HP | 3 ADD_HP, hpMoi, -satThuong, hitType, shield,
                                             blocked, counter, dodged, immortal, suicide, dmgImmune]
    typeForClient 4 (IMPACT_CHANGE_ENERGY): info=[5 ADD_ENERGY | 1005 DEDUCT_ENERGY, delta, nangLuongMoi]
  skillIndex 0 = danh thuong (+no), 1 = tuyet ky (no >= 100)
  PbBattleHero.point: [Atk, Armor, HP, Speed, Anger, ...14 chi so..., HPmax, AngerMax]  (HeroPointIndex.lua)

simulate() dung engine.py (ky nang rieng tung tuong dich tu mo ta - skills.py); simulate_basic = ban don gian cu:
cong thuc chi so dua tren *_scale_origin trong db_heroes, quai lay tu db_quai.link.
"""
import random
import pbwire as pb
import gamedata as gd

MAX_ROUND = 15
ENERGY_CAP = 100
ENERGY_PER_ATTACK = 50
ENERGY_ON_HIT = 10

# ------------------------------------------------------------------ chi so
def stats_for(hero_key, level, star, power_mul=1.0):
    h = gd.heroes().get(str(hero_key), {})
    lv = max(1, int(level))
    st = max(1, int(star))
    mul = (lv + 20) * (1 + 0.15 * (st - 1)) * power_mul
    atk = gd.num(h.get('attack_scale_origin'), 20) * mul
    hp = gd.num(h.get('hp_scale_origin'), 250) * mul
    armor = gd.num(h.get('armor_scale_origin'), 5) * mul * 0.5
    speed = gd.num(h.get('speed_origin'), 150) + lv * 0.5
    return {'atk': atk, 'hp': hp, 'armor': armor, 'speed': speed}

class Unit:
    def __init__(self, team, pos, hero_key, level, star, power_mul=1.0, tier=0):
        self.team, self.pos, self.key, self.level, self.star, self.tier = team, pos, int(hero_key), level, star, tier
        s = stats_for(hero_key, level, star, power_mul)
        self.atk, self.armor, self.speed = s['atk'], s['armor'], s['speed']
        self.hp_max = int(s['hp']); self.hp = self.hp_max
        self.energy = 50
        self.dmg = self.heal = self.taken = 0
        # chi so phu (ti le 0..1) theo PointModel - mac dinh 0 nen tran khong co he moi van tinh y nhu cu
        self.pen = self.anti_pen = 0.0          # 10 Xuyen thu / 95 Khang xuyen thu
        self.skill_dmg = 0.0                    # 5 ST ky nang (don No)
        self.crit = self.anti_crit = 0.0        # 8 Chi mang / 1104 Khang chi mang
        self.crit_dmg = self.crit_red = 0.0     # 9 ST chi mang / 50 Giam ST chi mang
        self.true_pct = 0.0                     # 13 ST chuan (them ST moi don, khong bi giam)
        self.ctrl_immune = self.ctrl_pierce = 0.0   # 11 Mien chong (giam kha nang bi khong che) / 1100 Xuyen mien chong
        self.dmg_red = 0.0                      # 12 Giam ST (toi da 70%)
        self.dmg_immune = 0.0                   # 98 Mien ST: xac suat mien hoan toan (toi da 80%)
        self.dot_dmg = self.dot_red = 0.0       # 1107 ST DOT / 58 Giam ST DOT (engine chua co DOT: chi luu)
        self.heal_recv = 0.0                    # 52 Hieu qua nhan hoi mau (nhan voi Hut mau)
        self.accuracy = self.block = 0.0        # 6 Chinh xac / 7 Chan (chan: giam 50% ST, toi da 75% co hoi)
        self.lifesteal = 0.0                    # 72 Hut mau: hoi % ST gay ra
        self.true_res = 0.0                     # 1118 Khang ST chuan
        self.stun_immune = 0.0                  # 42 Mien Choang + 61 Khang Choang (cong voi Mien chong khi bi choang)
        self.vs_stunned = 0.0                   # 49 ST vao muc tieu bi Choang
        self.pvp_dmg = self.pvp_red = 0.0       # 91 Tang ST PVP / 1105 Giam ST PVP (chi khi 2 ben deu la tuong nguoi choi)
        self.vs_class = {}                      # 35..39 ST vao tuong nghe X {nghe: ti le}
        self.red_class = {}                     # 65..69 Giam ST tu tuong nghe X
        self.red_faction = {}                   # 28/29/89/1116 Giam ST tu tuong he X
        self.ignored = {}                       # chi so chua co co che trong engine (Cam lang, Hoa da...): chi luu
        self.is_player = False
        hd = gd.heroes().get(str(int(hero_key)), {})
        self.cls = str(hd.get('class', '')).lower()
        self.faction = str(hd.get('type', '')).lower()
        self.buffs = []                         # [(chiSo, giaTri, hetHanSauHiep)]
        self.stun_until = 0                     # bi choang den het hiep nay
        self.shield = 0; self.shield_until = 0
        self.origin_active = 0                  # ky nang chu dong Hoi tho khoi nguyen cua doi (origin.py)
        # chi so LUC XUAT TRAN: client spawn tuong bang point[] nay roi moi phat lai cac luot.
        # (loi cu: ma hoa sau mo phong -> mau/no ban dau = trang thai cuoi tran)
        self.spawn_points = self.point_list()

    @property
    def alive(self):
        return self.hp > 0

    def power(self):
        return int(self.atk * 6 + self.hp_max * 0.5 + self.armor * 4)

    def point_list(self):
        p = [0.0] * 16
        p[0], p[1], p[2], p[3], p[4] = self.atk, self.armor, float(self.hp), self.speed, float(self.energy)
        p[5] = 0; p[6] = 0; p[7] = 0; p[8] = 15; p[9] = 150
        p[14] = float(self.hp_max); p[15] = float(ENERGY_CAP)
        return p

# ------------------------------------------------------------------ encoder
def enc_effect(eid, team, pos, typ, info):
    return (pb.w_int(1, eid) + pb.w_int(2, team) + pb.w_int(3, pos) + pb.w_int(4, typ) + pb.w_rep_int(5, info))

def enc_list_effect(effects):
    return b''.join(pb.w_msg(1, e) for e in effects)

def enc_attack(team, pos, skill_index, list_effects, rnd):
    out = pb.w_int(1, team) + pb.w_int(2, pos) + pb.w_int(3, skill_index)
    for le in list_effects:
        out += pb.w_msg(5, le)
    out += pb.w_int(6, rnd)
    return out

def enc_turn(rnd, team, pos, anger, attacks):
    out = pb.w_int(1, rnd) + pb.w_int(2, team) + pb.w_int(3, pos) + pb.w_int(4, anger)
    for a in attacks:
        out += pb.w_msg(5, a)
    return out

def enc_battle_hero(u):
    return (pb.w_int(1, u.key) + pb.w_int(2, u.pos) + pb.w_rep_float(3, u.spawn_points) +
            pb.w_int(4, u.level) + pb.w_int(5, int(getattr(u, 'skin', 0) or 0)) + pb.w_int(6, int(u.dmg)) + pb.w_int(7, int(u.heal)) +
            pb.w_int(8, int(u.taken)) + pb.w_int(9, u.star) + pb.w_int(10, u.tier) + pb.w_int(11, 0))

def hp_info(effect_id, new_hp, delta, hit_type, shield=0, blocked=0, immune=0):
    # client BattleHitInfo.setHitData: [id, hpMoi, ST, hitType, khienConLai, chan, ?, ne, batTu, tuSat, mienST]
    return [effect_id, int(new_hp), int(delta), hit_type, int(max(0, shield)), int(bool(blocked)), 0, 0, 0, 0,
            int(bool(immune))]

# ------------------------------------------------------------------ buff
def _bv(u, stat, rnd):
    return sum(v for st, v, exp in u.buffs if st == stat and exp >= rnd)

def eff_atk(u, rnd): return u.atk * max(0.0, 1 + _bv(u, 'atk', rnd))
def eff_armor(u, rnd): return u.armor * max(0.0, 1 + _bv(u, 'armor', rnd))
def eff_speed(u, rnd): return u.speed + _bv(u, 'speed', rnd)

# PointModel id -> (thuoc tinh Unit, he so tu don vi db). db_point_view: phan lon 0.1% (= /1000), 8/9 la 0.05%.
POINT_ATTR = {5: ('skill_dmg', 1000), 8: ('crit', 2000), 9: ('crit_dmg', 2000), 10: ('pen', 1000),
              95: ('anti_pen', 1000), 13: ('true_pct', 1000), 1107: ('dot_dmg', 1000), 58: ('dot_red', 1000),
              11: ('ctrl_immune', 1000), 1100: ('ctrl_pierce', 1000), 12: ('dmg_red', 1000),
              98: ('dmg_immune', 1000), 52: ('heal_recv', 1000), 1104: ('anti_crit', 1000), 50: ('crit_red', 1000),
              6: ('accuracy', 2000), 7: ('block', 2000), 72: ('lifesteal', 1000), 1118: ('true_res', 1000),
              42: ('stun_immune', 1000), 61: ('stun_immune', 1000), 49: ('vs_stunned', 1000),
              91: ('pvp_dmg', 1000), 1105: ('pvp_red', 1000)}
# ST vao / Giam ST tu nghe (PointModel: 35 Sat thu, 36 Chi huy, 37 Ho tro, 38 Tho san, 39 Tien phong)
POINT_VS_CLASS = {35: 'assassin', 36: 'mage', 37: 'priest', 38: 'ranger', 39: 'warrior'}
POINT_RED_CLASS = {65: 'warrior', 66: 'mage', 67: 'ranger', 68: 'assassin', 69: 'priest'}
POINT_RED_FACTION = {28: 'abyss', 29: 'forest', 89: 'dark', 1116: 'light'}     # Lua / Gio / Nuoc / Quy

def apply_points(u, pts):
    """pts: {pointId: giaTri theo don vi db}. Chi nhan cac chi so phu (Cong/Thu/Mau/Toc di qua _add_flat)."""
    for k, v in pts.items():
        if int(k) == 4 and v:                   # 4 No: no luc vao tran
            u.energy = min(ENERGY_CAP, u.energy + int(v))
            u.spawn_points = u.point_list()
            continue
        k = int(k)
        if not v:
            continue
        a = POINT_ATTR.get(k)
        if a:
            setattr(u, a[0], getattr(u, a[0]) + float(v) / a[1])
        elif k in POINT_VS_CLASS:
            c = POINT_VS_CLASS[k]; u.vs_class[c] = u.vs_class.get(c, 0) + float(v) / 1000
        elif k in POINT_RED_CLASS:
            c = POINT_RED_CLASS[k]; u.red_class[c] = u.red_class.get(c, 0) + float(v) / 1000
        elif k in POINT_RED_FACTION:
            c = POINT_RED_FACTION[k]; u.red_faction[c] = u.red_faction.get(c, 0) + float(v) / 1000
        elif k > 4 and k not in (100, 101, 102, 103):
            u.ignored[k] = u.ignored.get(k, 0) + v

def crit_chance(u, t):
    return 0.15 + u.crit - t.anti_crit

def calc_damage(u, t, mult, crit, rnd, roll, use_skill):
    """Sat thuong u -> t. Khong co chi so phu thi ra dung cong thuc cu."""
    pen = max(0.0, u.pen + _bv(u, 'pen', rnd) - (t.anti_pen + _bv(t, 'anti_pen', rnd)))
    raw = max(1.0, eff_atk(u, rnd) * mult * roll - eff_armor(t, rnd) * 0.6 * max(0.0, 1 - pen))
    if use_skill and (u.skill_dmg or _bv(u, 'skill_dmg', rnd)):
        raw *= max(0.0, 1 + u.skill_dmg + _bv(u, 'skill_dmg', rnd))
    if crit:
        raw *= 1 + max(0.0, 0.5 + u.crit_dmg + _bv(u, 'crit_dmg', rnd)) * max(0.0, 1 - t.crit_red - _bv(t, 'crit_red', rnd))
    red = raw
    bonus = u.vs_class.get(t.cls, 0)
    if t.stun_until >= rnd:
        bonus += u.vs_stunned
    if u.is_player and t.is_player:
        bonus += u.pvp_dmg
    red *= 1 + bonus
    cut = t.dmg_red + _bv(t, 'dmg_red', rnd) + t.red_class.get(u.cls, 0) + t.red_faction.get(u.faction, 0)
    if u.is_player and t.is_player:
        cut += t.pvp_red
    if cut:
        red *= 1 - min(0.7, cut)
    tp = max(0.0, u.true_pct + _bv(u, 'true', rnd) - t.true_res)
    return max(1, int(red + raw * tp))

IMMUNE_CAP = 0.25

def immune_chance(v):
    """Mien ST (98) -> xac suat mien hoan toan, giam dan: v/(v+1) x 25% (100% -> 12,5%, 200% -> 16,7%, toi da 25%).
    Truoc day min(0.8, v): chi so cong don > 80% nen 4/5 don danh khong mat mau."""
    return IMMUNE_CAP * v / (v + 1.0) if v > 0 else 0.0

def block_chance(u, t):
    """Chan (7) cua muc tieu tru Chinh xac (6) cua ben danh; toi da 75%."""
    return min(0.75, max(0.0, t.block - u.accuracy))

def ctrl_hits(rng, src, tgt, rnd):
    """Hieu ung khong che src -> tgt co trung khong (Mien chong tgt - Xuyen mien chong src)."""
    res = tgt.ctrl_immune - (src.ctrl_pierce + _bv(src, 'ctrl_pierce', rnd))
    return res <= 0 or rng.random() >= min(1.0, res)

def _origin_round_start(team, foes, rnd, rng, out):
    """Ky nang chu dong Hoi tho khoi nguyen (origin.py) dau moi hiep. out: hieu ung hien len client."""
    live = [u for u in team if u.alive]
    if not live:
        return
    sk = live[0].origin_active
    if not sk:
        return
    enemies = [e for e in foes if e.alive]
    if sk == 500000 and rnd == 1:                      # Da [1]: +100% Thu, +100% Khang xuyen thu, 1 luot
        for u in live: u.buffs += [('armor', 1.0, 1), ('anti_pen', 1.0, 1)]
    elif sk == 500001 and rnd == 1:                    # Sam Set [1]: +100 Toc do, 1 luot
        for u in live: u.buffs.append(('speed', 100, 1))
    elif sk == 500003 and rnd % 2 == 1:                # Da [2]: hiep le, khien 25% mau toi da, 1 luot
        for u in live: u.shield, u.shield_until = int(u.hp_max * 0.25), rnd
    elif sk == 500004 and rnd == 1:                    # Sam Set [2]: -35% Cong 3 dich cong cao nhat, 3 luot
        for e in sorted(enemies, key=lambda e: -e.atk)[:3]: e.buffs.append(('atk', -0.35, 3))
    elif sk == 500005 and rnd % 2 == 0:                # Suong Mu [2]: hiep chan, +15 No toan doi
        for u in live:
            if u.energy < ENERGY_CAP:
                d = min(15, ENERGY_CAP - u.energy); u.energy += d
                out.append(enc_effect(2, u.team, u.pos, 4, [5, d, u.energy]))
    elif sk == 500006 and rnd == 1:                    # Da [3]: +30% Cong, +50% Xuyen thu, 1 luot
        for u in live: u.buffs += [('atk', 0.30, 1), ('pen', 0.50, 1)]
    elif sk == 500007 and rnd == 1:                    # Sam Set [3]: +75 Toc do, +50% Xuyen mien chong, 1 luot
        for u in live: u.buffs += [('speed', 75, 1), ('ctrl_pierce', 0.50, 1)]
    elif sk == 500008 and rnd == 5:                    # Suong Mu [3]: dau luot 5, +35% Cong/Mau/Thu den het tran
        for u in live:
            u.buffs += [('atk', 0.35, MAX_ROUND), ('armor', 0.35, MAX_ROUND)]
            add = int(u.hp_max * 0.35); u.hp_max += add; u.hp += add
            out.append(enc_effect(1, u.team, u.pos, 3, hp_info(3, u.hp, add, 0)))
    elif sk == 500009 and rnd % 2 == 0:                # Da [4]: hiep chan, 75% xoa 1 khong che cho moi dong minh
        for u in live:
            if u.stun_until >= rnd and rng.random() < 0.75:
                u.stun_until = 0
    elif sk == 500010 and rnd % 2 == 1 and enemies:   # Sam Set [4]: hiep le, choang 2 luot 1 / 2 (35%) / 6 (5%) dich
        r = rng.random()
        n = 6 if r < 0.05 else 2 if r < 0.35 else 1
        for e in rng.sample(enemies, min(n, len(enemies))):
            if ctrl_hits(rng, live[0], e, rnd) and not (e.stun_immune and rng.random() < min(1.0, e.stun_immune)):
                e.stun_until = max(e.stun_until, rnd + 1)
    elif sk == 500011:                                 # Suong Mu [4]: moi hiep +20% ST chuan, cong don den het tran
        for u in live: u.buffs.append(('true', 0.20, MAX_ROUND))

def _origin_battle_start(team):
    """Hieu ung truoc tran (anh huong no/chi so luc xuat tran)."""
    live = [u for u in team if u.alive]
    if live and live[0].origin_active == 500002:       # Suong Mu [1]: +25 No ban dau
        for u in live:
            u.energy = min(ENERGY_CAP, u.energy + 25)
            u.spawn_points = u.point_list()

# ------------------------------------------------------------------ mo phong
SKILLS_ON = True
LAST_ERROR = None

def simulate(team1, team2, seed=None):
    """team1/team2: list[Unit] -> {win, turns, rounds}. Dung engine ky nang (engine.py); loi -> ban don gian."""
    global LAST_ERROR
    if SKILLS_ON:
        import copy, sys
        try:
            import engine
            b1, b2 = copy.deepcopy(team1), copy.deepcopy(team2)
            res = engine.run(team1, team2, random.Random(seed))
            return res
        except Exception as e:
            import traceback
            LAST_ERROR = traceback.format_exc()
            try:
                sys.modules['game'].log(f'  !! engine ky nang loi, dung ban don gian: {e}')
            except Exception:
                pass
            team1[:], team2[:] = b1, b2
    return simulate_basic(team1, team2, seed)

def simulate_basic(team1, team2, seed=None):
    """team1/team2: list[Unit]. Tra ve dict {win, turns(bytes list), rounds}."""
    rng = random.Random(seed)
    turns = []
    rnd = 0
    def alive(t): return [u for u in t if u.alive]
    _origin_battle_start(team1); _origin_battle_start(team2)
    while rnd < MAX_ROUND and alive(team1) and alive(team2):
        rnd += 1
        pre = []                                   # hieu ung dau hiep -> gan vao luot dau tien cua hiep
        _origin_round_start(team1, team2, rnd, rng, pre)
        _origin_round_start(team2, team1, rnd, rng, pre)
        order = sorted(alive(team1) + alive(team2), key=lambda u: (-eff_speed(u, rnd), u.team, u.pos))
        for u in order:
            if not u.alive:
                continue
            if u.stun_until >= rnd:                # bi choang: mat luot
                continue
            enemies = alive(team2 if u.team == 1 else team1)
            if not enemies:
                break
            anger_before = u.energy
            use_skill = u.energy >= ENERGY_CAP
            if use_skill:
                targets = enemies[:]                     # tuyet ky: danh ca doi
                mult = 1.6 if len(targets) > 1 else 2.6
            else:
                front = sorted(enemies, key=lambda e: (e.pos % 3, e.pos))   # uu tien hang truoc
                targets = [front[0]]
                mult = 1.0
            hits = []
            for t in targets:
                crit = rng.random() < crit_chance(u, t)
                dmg = calc_damage(u, t, mult, crit, rnd, rng.uniform(0.92, 1.08), use_skill)
                if t.block and rng.random() < block_chance(u, t):            # Chan: giam 50% ST
                    dmg = max(1, dmg // 2)
                if t.dmg_immune and rng.random() < immune_chance(t.dmg_immune):   # Mien ST: mien hoan toan
                    dmg = 0
                if t.shield and t.shield_until >= rnd:   # khien hap thu truoc
                    ab = min(t.shield, dmg); t.shield -= ab; dmg -= ab
                dealt = min(t.hp, dmg)
                t.hp = max(0, t.hp - dmg)
                u.dmg += dmg; t.taken += dmg
                hits.append(enc_effect(1, t.team, t.pos, 3, hp_info(1003, t.hp, -dmg, 2 if crit else 0)))
                if u.lifesteal and dealt > 0 and u.hp < u.hp_max:         # Hut mau (x Hieu qua nhan hoi mau)
                    add = min(u.hp_max - u.hp, int(dealt * u.lifesteal * (1 + u.heal_recv)))
                    if add > 0:
                        u.hp += add; u.heal += add
                        hits.append(enc_effect(1, u.team, u.pos, 3, hp_info(3, u.hp, add, 0)))
            after = []
            if use_skill:
                u.energy = 0
                after.append(enc_effect(2, u.team, u.pos, 4, [1005, -ENERGY_CAP, 0]))
            else:
                u.energy = min(ENERGY_CAP, u.energy + ENERGY_PER_ATTACK)
                after.append(enc_effect(2, u.team, u.pos, 4, [5, ENERGY_PER_ATTACK, u.energy]))
            for t in targets:
                if t.alive and t.energy < ENERGY_CAP:
                    t.energy = min(ENERGY_CAP, t.energy + ENERGY_ON_HIT)
                    after.append(enc_effect(2, t.team, t.pos, 4, [5, ENERGY_ON_HIT, t.energy]))
            lists = [enc_list_effect(hits), enc_list_effect(after)]
            if pre:
                lists.insert(0, enc_list_effect(pre)); pre = []
            atk = enc_attack(u.team, u.pos, 1 if use_skill else 0, lists, rnd)
            turns.append(enc_turn(rnd, u.team, u.pos, anger_before, [atk]))
    win = 1 if alive(team1) and not alive(team2) else 2
    return {'win': win, 'turns': turns, 'rounds': rnd}

def enc_battle_result(team1, team2, sim):
    out = pb.w_int(1, sim['win'])
    for u in team1:
        out += pb.w_msg(2, enc_battle_hero(u))
    for u in team2:
        out += pb.w_msg(3, enc_battle_hero(u))
    for t in sim['turns']:
        out += pb.w_msg(4, t)
    import sys
    pm = sys.modules.get('pet')
    for fno, tm in ((13, team1), (14, team2)):          # atkPet / defPet
        if pm and getattr(tm, 'pet', None):
            out += pb.w_msg(fno, pm.enc_pet_hero(pb, tm.pet))
    out += pb.w_int(7, 3 if sim['win'] == 1 else 0)
    out += pb.w_int(9, MAX_ROUND)
    out += pb.w_int(15, sum(u.power() for u in team1))
    out += pb.w_int(16, sum(u.power() for u in team2))
    return out

def enc_list_battle_result(battle_bytes_list, win, bonus=None, attacker=None, defender=None,
                           battle_id=1, battle_type=2, battle_mode=1, atk_power=0, def_power=0,
                           hero_exp=None, star=0):
    out = bytearray()
    for b in battle_bytes_list:
        out += pb.w_msg(1, b)
    out += pb.w_int(2, win)
    out += pb.w_rep_int(3, bonus)
    if attacker is not None: out += pb.w_msg(4, attacker)
    if defender is not None: out += pb.w_msg(5, defender)
    out += pb.w_int(6, battle_id)
    out += pb.w_int(7, battle_type)
    out += pb.w_int(10, battle_mode)
    out += pb.w_int(11, atk_power)
    out += pb.w_int(12, def_power)
    out += pb.w_rep_int(13, hero_exp)
    out += pb.w_int(14, star)
    return bytes(out)

# ------------------------------------------------------------------ doi hinh
class Team(list):
    """Doi hinh (list Unit) + pet (dict tu pet.battle_pet, None neu khong mang pet)."""
    pet = None


def team_from_player(player, uids):
    """uids: danh sach theo vi tri 0..5 (0 = trong); uids[6] (neu co) = id pet mang theo."""
    byid = {h['id']: h for h in player['heroes']}
    team = Team()
    bp = None
    if len(uids) > 6 and uids[6]:
        import sys
        pm = sys.modules.get('pet')
        if pm:
            try:
                bp = pm.battle_pet(player, uids[6])
            except Exception:
                bp = None
    for pos, uid in enumerate(uids[:6]):
        h = byid.get(int(uid)) if uid else None
        if h:
            u = Unit(1, pos, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
            u.is_player = True
            u.skin = int(h.get('skinUse') or 0)          # PbBattleHero.skin (5): skin dang mac hien trong tran
            try:
                import skills
                u.skill_ids = skills.hero_skills(h['heroId'], h, player)
                u.rules = skills.rules_for(u.skill_ids, h)
            except Exception:
                pass
            _apply_equip(h, u)
            _apply_bloodspell(player, h, u)
            _apply_demonseal(player, h, u)
            _apply_germa(player, h, u)
            _apply_talent(h, u)
            _apply_extra(player, h, u)
            _apply_origin(player, h, u)
            _apply_points(player, h, u)
            _apply_eskill(h, u)             # thuc tinh: nhan tren tong chi so -> de cuoi
            if bp:
                sys.modules['pet'].apply_aura(u, bp['aura'])
                u.spawn_points = u.point_list()
            team.append(u)
    if team and bp:
        team.pet = bp
    return team

def _add_flat(u, b):
    if not any(b.values()):
        return
    u.atk += b['atk']; u.armor += b['armor']; u.speed += b['speed']
    u.hp_max += int(b['hp']); u.hp = u.hp_max
    u.spawn_points = u.point_list()

def _apply_bloodspell(player, h, u):
    """Chi so Huyet chu thuat (bloodspell.py) cho tuong cong huong."""
    import sys
    bs = sys.modules.get('bloodspell')
    if bs and player.get('bloodspell'):
        _add_flat(u, bs.bonus_for(player, h['id']))

def _apply_equip(h, u):
    """Chi so trang bi dang mac (equip.py)."""
    import sys
    eq = sys.modules.get('equip')
    if eq and any((h.get('aItem') or [])[:4]):
        _add_flat(u, eq.bonus_for(h))

def _apply_eskill(h, u):
    """Noi tai sao canh (eskill.py): % mau, % cong, + toc do."""
    import sys
    es = sys.modules.get('eskill')
    if es and int(h.get('star', 1)) >= 11:
        es.apply_battle(h, u)

# Cac he tang suc manh moi: module co ham hero_bonus(player, h) -> {'atk','armor','hp','speed'}
EXTRA_MODS = ['breath', 'origin', 'gem', 'artifact', 'hstone', 'badge', 'vforge', 'sword', 'pet', 'mastery', 'skinstar', 'clanskill', 'fishing']

def _apply_extra(player, h, u):
    import sys
    for name in EXTRA_MODS:
        m = sys.modules.get(name)
        f = getattr(m, 'hero_bonus', None) if m else None
        if f:
            try:
                b = f(player, h)
            except Exception:
                b = None
            if b:
                _add_flat(u, {k: b.get(k, 0) for k in ('atk', 'armor', 'hp', 'speed')})

def _apply_origin(player, h, u):
    """Ky nang Hoi tho khoi nguyen (origin.py): bi dong chi so phu + chu dong dau hiep."""
    import sys
    og = sys.modules.get('origin')
    if og and player.get('origin'):
        og.apply_battle(player, h, u)

POINT_MODS = ['artifact', 'origin', 'badge', 'skinstar', 'gem', 'equip', 'hstone', 'bloodspell', 'demonseal', 'fishing', 'eskill']

def extra_points(player, h):
    """Tong chi so phu {pointId: giaTri db} tu cac module co extra_points(player, h)."""
    import sys
    out = {}
    for name in POINT_MODS:
        m = sys.modules.get(name)
        f = getattr(m, 'extra_points', None) if m else None
        if f:
            try:
                for k, v in (f(player, h) or {}).items():
                    out[int(k)] = out.get(int(k), 0) + v
            except Exception:
                pass
    return out

def _apply_points(player, h, u):
    apply_points(u, extra_points(player, h))

def _apply_talent(h, u):
    """Chi so cap Thien Phu (talent.py)."""
    import sys
    tl = sys.modules.get('talent')
    if tl and h.get('talent'):
        _add_flat(u, tl.bonus_for(h))

def _apply_germa(player, h, u):
    """Chi so cac void Quy Hoa An (germa.py) cua tuong nay."""
    import sys
    gm = sys.modules.get('germa')
    if gm and player.get('germa'):
        _add_flat(u, gm.bonus_for(player, h['id']))

def _apply_demonseal(player, h, u):
    """Chi so 'Tat ca tuong tang' cua Quy thuat (demonseal.py: moc kho + dung ngo), ca % tren chi so goc."""
    import sys
    ds = sys.modules.get('demonseal')
    if ds and player.get('demonseal'):
        add = dict(ds.global_bonus(player))
        pct = ds.pct_bonus(player) if hasattr(ds, 'pct_bonus') else {}
        if any(pct.values()):
            b = Unit(1, 0, h['heroId'], h.get('level', 1), h.get('star', 1), 1.0, h.get('tier', 0))
            add['atk'] += int(b.atk * pct.get(100, 0) / 1000); add['armor'] += int(b.armor * pct.get(101, 0) / 1000)
            add['hp'] += int(b.hp_max * pct.get(102, 0) / 1000); add['speed'] += int(b.speed * pct.get(103, 0) / 1000)
        _add_flat(u, add)

def team_from_monsters(monster_ids, monster_levels, team=2):
    q = gd.by_id('db_quai')
    out = []
    for pos, (mid, lv) in enumerate(zip(monster_ids, monster_levels)):
        if not mid or not int(lv or 0):          # cap 0 = o trong (db_tower tang 2, db_vuotai)
            continue
        m = q.get(str(mid))
        if not m:
            continue
        out.append(Unit(team, pos, gd.num(m.get('link')), int(lv) or 1, gd.num(m.get('star'), 1), 0.55))
    return out
