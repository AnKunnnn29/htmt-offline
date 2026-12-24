# -*- coding: utf-8 -*-
"""engine.py - Mo phong tran CO KY NANG rieng tung tuong (luat tu skills.py).

battle.simulate() goi run(); loi bat ky -> battle quay ve ban mo phong don gian (simulate_basic).

Hien thi tren client (BattleDataModel / BattleImpactControllerFactory):
  typeForClient 2 BUFF_ROUND  id = displayId, info = [db_battle_effect id, soLuotConLai] (0 = go icon)
  typeForClient 3 CHANGE_HP   info = [1003 tru | 3 cong, hpMoi, delta, hitType ...]; hitType 3 = DOT, 4 = dac biet
  Luot "he thong" (team 0) cuoi hiep: DOT/HOT + cap nhat icon (client choi impact khong can nguoi danh).
Khong che: choang/hoa da/dong bang/so hai = mat luot; cam lang = khong dung No; tan phe = khong danh thuong.
"""
import battle as B
import skills

DISP_BUFF = {'atk': 1, 'armor': 2, 'speed': 4, 'skill_dmg': 6, 'accuracy': 7, 'block': 8, 'crit': 9,
             'crit_dmg': 10, 'pen': 11, 'ctrl_immune': 12, 'dmg_red': 13, 'true_pct': 14, 'heal_recv': 15,
             'anti_pen': 16, 'anti_crit': 223, 'ctrl_pierce': 155}
DISP_STATUS = {'stun': 50, 'silence': 51, 'stone': 60, 'freeze': 62, 'cripple': 73, 'fear': 72, 'weaken': 66,
               'burn': 52, 'bleed': 53, 'poison': 54, 'hot': 65}
HARD = ('stun', 'stone', 'freeze', 'fear')
ADD_STATS = ('crit', 'crit_dmg', 'crit_red', 'anti_crit', 'skill_dmg', 'true_pct', 'true_res', 'pen', 'anti_pen',
             'ctrl_immune', 'ctrl_pierce', 'dmg_red', 'dmg_immune', 'block', 'accuracy', 'lifesteal', 'heal_recv',
             'dot_red', 'dot_dmg')


class Ctx:
    def __init__(self, t1, t2, rng):
        self.teams = {1: t1, 2: t2}
        self.rng = rng
        self.rnd = 0
        self.dead = []           # chet trong hanh dong hien tai (xu ly trigger sau)
        self.depth = 0

    def foes(self, u):
        return [e for e in self.teams[3 - u.team] if e.alive]

    def mates(self, u):
        return [e for e in self.teams[u.team] if e.alive]


# ------------------------------------------------------------------ chi so
def st(u, a, rnd):
    v = getattr(u, a, 0.0) + B._bv(u, a, rnd)
    if a == 'true_pct':
        v += B._bv(u, 'true', rnd)
    return v

def status_on(u, k, rnd):
    return u.status.get(k, 0) >= rnd

def _init_unit(u, ctx):
    u.status = {}            # loai -> het han sau hiep
    u.dots = []              # [loai, stMoiHiep, hetHan, nguon]
    u.hots = []              # [mauMoiHiep, hetHan]
    u.disp = {}              # displayId -> (effectId, hetHan)
    u.cond_bonus = {}        # trang thai muc tieu -> +% ST
    u.class_extra = {}       # nghe muc tieu -> +x Cong
    u.vs_hp_gt = 0.0         # +% ST len muc tieu co Mau toi da cao hon ban than (Chinh Phuc)
    u.used = set()
    u.extra_dot = 0.0
    if not hasattr(u, 'skill_ids'):
        u.skill_ids = skills.hero_skills(u.key)
    if not hasattr(u, 'rules'):
        u.rules = skills.rules_for(u.skill_ids)
    # bi dong tinh: cong don roi ap 1 lan
    pct = {}
    for r in u.rules:
        if r['trig'] != 'static':
            continue
        for a in r['acts']:
            if a[0] == 'buff':
                pct[a[1]] = pct.get(a[1], 0) + a[2]
            elif a[0] == 'cond_bonus':
                u.cond_bonus[a[1]] = u.cond_bonus.get(a[1], 0) + a[2]
            elif a[0] == 'vs_hp_gt':
                u.vs_hp_gt += a[1]
            elif a[0] == 'vs_class_dmg':
                u.class_extra[a[1]] = u.class_extra.get(a[1], 0) + a[2]
    for k, v in pct.items():
        if k == 'atk':
            u.atk *= 1 + v
        elif k == 'armor':
            u.armor *= 1 + v
        elif k == 'hp':
            u.hp_max = int(u.hp_max * (1 + v)); u.hp = u.hp_max
        elif k == 'speed':
            u.speed += v
        elif k in ADD_STATS:
            setattr(u, k, getattr(u, k, 0.0) + v)
    u.spawn_points = u.point_list()


# ------------------------------------------------------------------ hien thi
def _disp(out, u, eid, left):
    out.append(B.enc_effect(eid, u.team, u.pos, 2, [eid, max(0, int(left))]))

def _mark(out, u, eid, until, rnd):
    old = u.disp.get(eid)
    if old is None or old < until:
        u.disp[eid] = until
        _disp(out, u, eid, until - rnd + 1)

def _hp(out, u, delta, hit_type=0, hit=False, shield=0, blocked=False, immune=False):
    # hit=True: su kien SAT THUONG (ke ca 0 do khien / mien ST) -> luon 1003; neu gui 3 client hien '+0 HP'
    eid = 1003 if hit or delta < 0 else 3
    out.append(B.enc_effect(1, u.team, u.pos, 3, B.hp_info(eid, u.hp, int(delta), hit_type, shield, blocked, immune)))

def _energy(out, u, d):
    if d > 0:
        d = min(d, B.ENERGY_CAP - u.energy)
        if d <= 0:
            return
        u.energy += d
        out.append(B.enc_effect(2, u.team, u.pos, 4, [5, d, u.energy]))
    elif d < 0:
        d = -min(-d, u.energy)
        if d == 0:
            return
        u.energy += d
        out.append(B.enc_effect(2, u.team, u.pos, 4, [1005, d, u.energy]))


# ------------------------------------------------------------------ chon muc tieu
def select(ctx, u, sel, hit, attacker):
    kind, n, row = sel
    if kind == 'hit':
        return [t for t in hit if t.alive]
    if kind == 'attacker':
        return [attacker] if attacker is not None and attacker.alive else []
    if kind == 'self':
        return [u] if u.alive else []
    return []

def sel_enemy(ctx, u, sel, hit, attacker):
    kind, n, row = sel
    if kind in ('hit', 'attacker', 'self'):
        return select(ctx, u, sel, hit, attacker)
    pool = ctx.foes(u)
    if row == 'front':
        pool = [e for e in pool if e.pos < 3] or pool
    elif row == 'back':
        pool = [e for e in pool if e.pos >= 3] or pool
    if kind == 'all':
        return pool
    if kind == 'row':
        return pool
    if kind == 'lowhp':
        return sorted(pool, key=lambda e: e.hp / max(1, e.hp_max))[:max(1, n)]
    if kind == 'highatk':
        return sorted(pool, key=lambda e: -e.atk)[:max(1, n)]
    if kind == 'highhp':
        return sorted(pool, key=lambda e: -e.hp_max)[:max(1, n)]
    if kind == 'rand':
        return ctx.rng.sample(pool, min(n, len(pool)))
    # 'front' mac dinh: 1 muc tieu, uu tien hang truoc
    return sorted(pool, key=lambda e: (e.pos >= 3, e.pos))[:1]

def sel_ally(ctx, u, sel):
    kind, n, row = sel
    pool = ctx.mates(u)
    if kind == 'self':
        return [u] if u.alive else []
    if kind == 'all':
        return pool
    if kind == 'row':
        return [e for e in pool if (e.pos < 3) == (row == 'front')] or pool
    if kind == 'lowhp':
        return sorted(pool, key=lambda e: e.hp / max(1, e.hp_max))[:max(1, n)]
    if kind == 'highatk':
        return sorted(pool, key=lambda e: -e.atk)[:max(1, n)]
    if kind == 'rand':
        return ctx.rng.sample(pool, min(n, len(pool)))
    return [u] if u.alive else []

def _targets(ctx, u, act_kind, sel, hit, attacker, beneficial):
    if sel[0] in ('hit', 'attacker'):
        return select(ctx, u, sel, hit, attacker)
    return sel_ally(ctx, u, sel) if beneficial else sel_enemy(ctx, u, sel, hit, attacker)


# ------------------------------------------------------------------ gay sat thuong
def damage(ctx, u, t, mult, out, hit_type=None, use_skill=False, extra=None, n_split=1, main=False):
    """u gay ST len t (mult x Cong + phan them). Tra ve (st, chiMang, chan)."""
    rnd, rng = ctx.rnd, ctx.rng
    extra = extra or {}
    crit = rng.random() < 0.15 + st(u, 'crit', rnd) - st(t, 'anti_crit', rnd)
    dmg = B.calc_damage(u, t, mult / n_split, crit, rnd, rng.uniform(0.92, 1.08), use_skill)
    if extra.get('self_hp'):
        dmg += int(u.hp_max * extra['self_hp'] / n_split * (1 - min(0.7, st(t, 'dmg_red', rnd))))
    if extra.get('tgt_hp'):
        dmg += int(min(t.hp_max * extra['tgt_hp'], B.eff_atk(u, rnd) * extra.get('cap', 10.0)))
    bonus = 0.0
    for k, v in u.cond_bonus.items():
        if status_on(t, k, rnd) or any(d[0] == k for d in t.dots):
            bonus += v
    if u.vs_hp_gt and t.hp_max > u.hp_max:
        bonus += u.vs_hp_gt
    if bonus:
        dmg = int(dmg * (1 + bonus))
    if u.class_extra.get(t.cls):
        dmg += int(B.eff_atk(u, rnd) * u.class_extra[t.cls])
    if status_on(t, 'weaken', rnd):
        dmg = int(dmg * 1.5)
    blocked = immune = False
    if st(t, 'block', rnd) and rng.random() < min(0.75, max(0.0, st(t, 'block', rnd) - st(u, 'accuracy', rnd))):
        dmg = max(1, dmg // 2); blocked = True
    if t.dmg_immune and rng.random() < B.immune_chance(st(t, 'dmg_immune', rnd)):
        dmg = 0; immune = True
    return apply_damage(ctx, u, t, dmg, out, (2 if crit else 0) if hit_type is None else hit_type,
                        blocked=blocked, immune=immune), crit, blocked

def apply_damage(ctx, u, t, dmg, out, hit_type, blocked=False, immune=False):
    rnd = ctx.rnd
    dmg = max(0, int(dmg))
    ab = 0
    if t.shield and t.shield_until >= rnd:
        ab = min(t.shield, dmg); t.shield -= ab; dmg -= ab
    dealt = min(t.hp, dmg)
    t.hp = max(0, t.hp - dmg)
    if u is not None:
        u.dmg += dmg
    t.taken += dmg
    left = t.shield if (t.shield and t.shield_until >= rnd) else 0
    _hp(out, t, -(dmg + ab), hit_type, hit=True, shield=left, blocked=blocked, immune=immune)   # so hien = ca phan khien do
    if u is not None and u.alive and st(u, 'lifesteal', rnd) and dealt > 0 and u.hp < u.hp_max:
        heal(ctx, u, int(dealt * st(u, 'lifesteal', rnd)), out)
    if not t.alive and t not in ctx.dead:
        ctx.dead.append(t)
    return dmg

def heal(ctx, t, amount, out):
    if not t.alive or amount <= 0:
        return 0
    amount = int(amount * max(0.0, 1 + st(t, 'heal_recv', ctx.rnd)))
    add = min(t.hp_max - t.hp, amount)
    if add > 0:
        t.hp += add; t.heal += add
        _hp(out, t, add, 0)
    return add


# ------------------------------------------------------------------ thuc thi hanh dong
def run_acts(ctx, u, rule, out, hit, attacker=None, use_skill=False, main=False):
    """Thuc thi cac hanh dong cua 1 luat. hit = muc tieu vua trung (cap nhat khi co dmg). Tra ve hit moi."""
    rnd, rng = ctx.rnd, ctx.rng
    for a in rule['acts']:
        k = a[0]
        if k in ('dmg', 'normal_dmg'):
            _, mult, sel, extra = a
            tg = sel_enemy(ctx, u, sel, hit, attacker)
            if not tg:
                continue
            n = len(tg) if extra.get('split') else 1
            for t in tg:
                if t.alive:
                    damage(ctx, u, t, mult, out, None if main else 4, use_skill, extra, n, main)
            hit = tg
        elif k == 'ctrl':
            _, kind, ch, rounds, sel = a
            for t in _targets(ctx, u, k, sel, hit, attacker, False):
                if t.team == u.team or not t.alive or rng.random() >= ch:
                    continue
                if not B.ctrl_hits(rng, u, t, rnd):
                    continue
                if kind == 'stun' and t.stun_immune and rng.random() < min(1.0, t.stun_immune):
                    continue
                until = rnd + rounds - 1
                t.status[kind] = max(t.status.get(kind, 0), until)
                if kind == 'stun':
                    t.stun_until = max(t.stun_until, until)
                _mark(out, t, DISP_STATUS[kind], until, rnd)
        elif k == 'weaken':
            _, rounds, sel = a
            for t in _targets(ctx, u, k, sel, hit, attacker, False):
                if t.team != u.team:
                    t.status['weaken'] = max(t.status.get('weaken', 0), rnd + rounds - 1)
                    _mark(out, t, 66, t.status['weaken'], rnd)
        elif k == 'dot':
            _, kind, mult, rounds, ch, sel = a
            per = B.eff_atk(u, rnd) * mult * (1 + st(u, 'dot_dmg', rnd))
            for t in _targets(ctx, u, k, sel, hit, attacker, False):
                if t.team == u.team or not t.alive or rng.random() >= ch:
                    continue
                until = rnd + rounds - 1
                t.dots.append([kind, per, until, u])
                _mark(out, t, DISP_STATUS[kind], until, rnd)
        elif k == 'heal':
            _, kind, val, sel, rounds = a
            for t in sel_ally(ctx, u, sel):
                if kind == 'công':
                    amt = B.eff_atk(u, rnd) * val
                elif kind in ('máu mất', 'máu đã mất'):
                    amt = (t.hp_max - t.hp) * val
                elif kind == 'sát thương':
                    continue
                else:
                    amt = t.hp_max * val
                if rounds > 1:
                    t.hots.append([amt, rnd + rounds - 1])
                    _mark(out, t, 65, rnd + rounds - 1, rnd)
                else:
                    heal(ctx, t, amt, out)
        elif k == 'shield':
            _, p, rounds, sel = a
            for t in sel_ally(ctx, u, sel):
                t.shield = max(t.shield if t.shield_until >= rnd else 0, int(t.hp_max * p))
                t.shield_until = rnd + rounds - 1
        elif k == 'energy':
            _, n, sel = a
            tg = sel_ally(ctx, u, sel) if n > 0 else _targets(ctx, u, k, sel, hit, attacker, False)
            for t in tg:
                _energy(out, t, n)
        elif k == 'cleanse':
            _, ch, sel = a
            if rng.random() >= ch:
                continue
            for t in sel_ally(ctx, u, sel):
                for kind in HARD + ('silence', 'cripple', 'weaken'):
                    if status_on(t, kind, rnd):
                        t.status[kind] = 0
                        if kind == 'stun':
                            t.stun_until = 0
                        u_disp = DISP_STATUS[kind]
                        t.disp.pop(u_disp, None); _disp(out, t, u_disp, 0)
                        break
                else:
                    if t.dots:
                        d = t.dots.pop(0)
                        if not any(x[0] == d[0] for x in t.dots):
                            t.disp.pop(DISP_STATUS[d[0]], None); _disp(out, t, DISP_STATUS[d[0]], 0)
        elif k in ('buff', 'steal'):
            _, stat, val, rounds, sel = a
            if rounds <= 0:
                rounds = 99 if rule['trig'] in ('enemy_death', 'ally_death', 'round_end') else 2
            if k == 'steal':
                tg = _targets(ctx, u, k, sel, hit, attacker, False)
                for t in tg:
                    _buff(t, stat, -val, rounds, rnd, out)
                if tg:
                    _buff(u, stat, val, rounds, rnd, out)
                continue
            ben = val > 0
            tg = _targets(ctx, u, k, sel, hit, attacker, ben)
            for t in tg:
                if not ben and t.team == u.team:
                    continue
                _buff(t, stat, val, rounds, rnd, out)
    return hit

def _buff(t, stat, val, rounds, rnd, out):
    if not t.alive:
        return
    until = rnd + rounds - 1 if rounds < 99 else B.MAX_ROUND + 5
    if stat == 'hp':
        if val > 0:
            add = int(t.hp_max * val); t.hp_max += add; t.hp += add
            out.append(B.enc_effect(1, t.team, t.pos, 3, B.hp_info(3, t.hp, add, 0)))
        return
    key = 'true' if stat == 'true_pct' else stat
    t.buffs.append((key, val, until))
    eid = DISP_BUFF.get(stat)
    if eid and rounds < 99:
        _mark(out, t, eid if val > 0 else eid + 1000, until, rnd)


def fire(ctx, u, trig, out, hit=None, attacker=None, arg=None):
    """Kich hoat cac luat trig cua u (bi dong)."""
    if ctx.depth > 3 or u is None:
        return
    ctx.depth += 1
    try:
        for i, r in enumerate(u.rules):
            if r['trig'] != trig:
                continue
            if trig == 'round_n' and r.get('arg') != arg:
                continue
            if trig == 'round_end' and r.get('arg') and ctx.rnd > r['arg']:
                continue
            if r.get('once'):
                if (i, trig) in u.used:
                    continue
            if ctx.rng.random() >= r.get('chance', 1.0):
                continue
            if r.get('once'):
                u.used.add((i, trig))
            try:
                run_acts(ctx, u, r, out, list(hit or []), attacker)
            except Exception:
                pass
    finally:
        ctx.depth -= 1

def check_lowhp(ctx, u, out):
    if not u.alive:
        return
    for i, r in enumerate(u.rules):
        if r['trig'] == 'lowhp' and (i, 'lowhp') not in u.used and u.hp < u.hp_max * (r.get('arg') or 50) / 100:
            u.used.add((i, 'lowhp'))
            if ctx.rng.random() < r.get('chance', 1.0):
                try:
                    run_acts(ctx, u, r, out, [], None)
                except Exception:
                    pass

def process_deaths(ctx, out):
    guard = 0
    while ctx.dead and guard < 20:
        guard += 1
        d = ctx.dead.pop(0)
        fire(ctx, d, 'death', out, [], None)
        for e in ctx.teams[3 - d.team]:
            if e.alive:
                fire(ctx, e, 'enemy_death', out)
        for m in ctx.teams[d.team]:
            if m.alive:
                fire(ctx, m, 'ally_death', out)


# ------------------------------------------------------------------ 1 luot hanh dong
def act(ctx, u, use_skill):
    rnd, rng = ctx.rnd, ctx.rng
    hits, after = [], []
    main_hit = []
    crit_any = False
    targets_hurt = []
    if use_skill:
        rules = [r for r in u.rules if r['trig'] in ('active', 'active_extra')]
        has_dmg = any(a[0] == 'dmg' for r in rules if r['trig'] == 'active' for a in r['acts'])
        if not has_dmg:
            enemies = ctx.foes(u)
            mult = 1.6 if len(enemies) > 1 else 2.6
            for t in enemies:
                dm, c, b = damage(ctx, u, t, mult, hits, None, True, main=True)
                crit_any |= c; targets_hurt.append((t, b))
            main_hit = enemies
        for r in rules:
            if r['trig'] == 'active_extra' or rng.random() < r.get('chance', 1.0):
                buf = []
                before = set(id(x) for x in main_hit)
                h = run_acts(ctx, u, r, buf, main_hit, None, True, main=True)
                if any(a[0] == 'dmg' for a in r['acts']):
                    hits += buf
                    for t in h:
                        if id(t) not in before:
                            targets_hurt.append((t, False))
                    main_hit = h
                else:
                    after += buf
    else:
        rep = next((r for r in u.rules if r['trig'] == 'normal' and any(a[0] == 'normal_dmg' for a in r['acts'])), None)
        if rep:
            dm_act = next(a for a in rep['acts'] if a[0] == 'normal_dmg')
            tg = sel_enemy(ctx, u, dm_act[2], [], None)
            n = len(tg) if dm_act[3].get('split') else 1
            for t in tg:
                dm, c, b = damage(ctx, u, t, dm_act[1], hits, None, False, dm_act[3], n, True)
                crit_any |= c; targets_hurt.append((t, b))
            main_hit = tg
        else:
            front = sel_enemy(ctx, u, ('front', 1, ''), [], None)
            for t in front:
                dm, c, b = damage(ctx, u, t, 1.0, hits, None, False, main=True)
                crit_any |= c; targets_hurt.append((t, b))
            main_hit = front
        for r in u.rules:
            if r['trig'] != 'normal' or rng.random() >= r.get('chance', 1.0):
                continue
            r2 = dict(r); r2['acts'] = [a for a in r['acts'] if a[0] != 'normal_dmg']
            if r2['acts']:
                run_acts(ctx, u, r2, after, main_hit, None)
    # nang luong
    if use_skill:
        u.energy = 0
        after.append(B.enc_effect(2, u.team, u.pos, 4, [1005, -B.ENERGY_CAP, 0]))
    else:
        _energy(after, u, B.ENERGY_PER_ATTACK)
    for t, _ in targets_hurt:
        if t.alive:
            _energy(after, t, B.ENERGY_ON_HIT)
    # trigger sau don danh
    fire(ctx, u, 'attack', after, main_hit)
    if crit_any:
        fire(ctx, u, 'crit', after, main_hit)
    if use_skill:
        fire(ctx, u, 'self_active', after, main_hit)
        for x in ctx.teams[1] + ctx.teams[2]:
            if x.alive:
                fire(ctx, x, 'any_active', after)
                if x is not u:
                    fire(ctx, x, 'ally_active' if x.team == u.team else 'enemy_active', after)
    else:
        for m in ctx.mates(u):
            if m is not u:
                fire(ctx, m, 'ally_attack', after)
    for t, blocked in targets_hurt:
        if t.alive:
            fire(ctx, t, 'hurt', after, [u], u)
            if blocked:
                fire(ctx, t, 'block', after, [u], u)
            check_lowhp(ctx, t, after)
    check_lowhp(ctx, u, after)
    process_deaths(ctx, after)
    return hits, after


def round_end(ctx, out):
    rnd = ctx.rnd
    for u in ctx.teams[1] + ctx.teams[2]:
        if not u.alive:
            continue
        for d in list(u.dots):
            kind, per, until, src = d
            if until < rnd:
                continue
            dmg = int(per * max(0.0, 1 - st(u, 'dot_red', rnd)))
            apply_damage(ctx, src if src is not None and src.alive else None, u, dmg, out, 3)
            if not u.alive:
                break
        if u.alive:
            for h in u.hots:
                if h[1] >= rnd:
                    heal(ctx, u, h[0], out)
        u.dots = [d for d in u.dots if d[2] > rnd]
        u.hots = [h for h in u.hots if h[1] > rnd]
    for u in ctx.teams[1] + ctx.teams[2]:
        if u.alive:
            fire(ctx, u, 'round_end', out)
            check_lowhp(ctx, u, out)
    process_deaths(ctx, out)
    # cap nhat icon (so luot con lai)
    for u in ctx.teams[1] + ctx.teams[2]:
        if not u.alive:
            u.disp.clear()
            continue
        for eid, until in list(u.disp.items()):
            left = until - rnd
            if left <= 0:
                del u.disp[eid]
            _disp(out, u, eid, left)


# ------------------------------------------------------------------ linh thu (pet)
PET_POS = 6          # client: position + 1 = PET_POSITION_ID 7
PET_GAIN = 50        # no moi hiep; du 100 -> ra chieu cuoi hiep


def pet_act(ctx, tm, pet, out):
    """Pet doi tm ra chieu (pet.parse_skill). Sat thuong co dinh theo mo ta, chi bi giam boi giam ST."""
    rnd, rng = ctx.rnd, ctx.rng
    sk = pet['skill']
    foes = [e for e in ctx.teams[3 - tm] if e.alive]
    mates = [e for e in ctx.teams[tm] if e.alive]
    if not foes:
        return
    if sk.get('row') == 'front':
        pool = [e for e in foes if e.pos < 3] or foes
        tg = pool[:sk.get('n', 3)]
    else:
        tg = rng.sample(foes, min(max(1, sk.get('n', 1)), len(foes)))
    for t in tg:
        dmg = sk['dmg'] * rng.uniform(0.95, 1.05) * (1 - min(0.7, max(0.0, st(t, 'dmg_red', rnd))))
        pet['dmg'] = pet.get('dmg', 0) + apply_damage(ctx, None, t, dmg, out, 0)
    hit = [t for t in tg if t.alive]
    if sk.get('ctrl'):
        kind, ch, rounds = sk['ctrl']
        for t in hit:
            if rng.random() >= ch or rng.random() < min(0.9, max(0.0, st(t, 'ctrl_immune', rnd))):
                continue
            if kind == 'stun' and t.stun_immune and rng.random() < min(1.0, t.stun_immune):
                continue
            until = rnd + rounds          # pet danh cuoi hiep -> hieu luc sang hiep sau
            t.status[kind] = max(t.status.get(kind, 0), until)
            if kind == 'stun':
                t.stun_until = max(t.stun_until, until)
            _mark(out, t, DISP_STATUS[kind], until, rnd)
    if sk.get('dot'):
        kind, per, rounds = sk['dot']
        for t in hit:
            until = rnd + rounds
            t.dots.append([kind, per, until, None])
            _mark(out, t, DISP_STATUS[kind], until, rnd)
    for stat, val, rounds in sk.get('debuffs', []):
        for t in hit:
            _buff(t, stat, val, rounds + 1, rnd, out)
    if sk.get('heal'):
        n, pct = sk['heal']
        for t in rng.sample(mates, min(n, len(mates))):
            pet['heal'] = pet.get('heal', 0) + heal(ctx, t, t.hp_max * pct, out)
    if sk.get('energy'):
        n, val = sk['energy']
        for t in rng.sample(mates, min(n, len(mates))):
            _energy(out, t, val)
    for n, stat, val, rounds in sk.get('buffs', []):
        for t in rng.sample(mates, min(n, len(mates))):
            _buff(t, stat, val, rounds + 1, rnd, out)
    if sk.get('cond'):
        n, kind, val, rounds = sk['cond']
        for t in rng.sample(mates, min(n, len(mates))):
            t.cond_bonus[kind] = t.cond_bonus.get(kind, 0) + val
            ctx.cond_tmp.append((t, kind, val, rnd + rounds))
    process_deaths(ctx, out)


def pets_round_end(ctx, pets, turns, end):
    """Cuoi hiep: pet +no; du 100 -> luot rieng cua pet (team tm, position 6)."""
    rnd = ctx.rnd
    for tm in (1, 2):
        pet = pets.get(tm)
        if not pet or not ctx.foes_of(tm) or not ctx.teams_alive(tm):
            continue
        before = pet['energy']
        gain = min(PET_GAIN, 100 - before)
        pet['energy'] = before + gain
        if pet['energy'] < 100:
            if gain:
                end.append(B.enc_effect(2, tm, PET_POS, 4, [5, gain, pet['energy']]))
            continue
        out = []
        if gain:
            out.append(B.enc_effect(2, tm, PET_POS, 4, [5, gain, 100]))
        out.append(B.enc_effect(2, tm, PET_POS, 4, [1005, -100, 0]))
        pet['energy'] = 0
        pet_act(ctx, tm, pet, out)
        atk = B.enc_attack(tm, PET_POS, 0, [B.enc_list_effect(out)], rnd)
        turns.append(B.enc_turn(rnd, tm, PET_POS, 100, [atk]))


def _expire_cond(ctx):
    keep = []
    for t, kind, val, until in ctx.cond_tmp:
        if until < ctx.rnd:
            t.cond_bonus[kind] = t.cond_bonus.get(kind, 0) - val
        else:
            keep.append((t, kind, val, until))
    ctx.cond_tmp = keep


def run(team1, team2, rng):
    ctx = Ctx(team1, team2, rng)
    ctx.cond_tmp = []
    ctx.foes_of = lambda tm: [e for e in ctx.teams[3 - tm] if e.alive]
    ctx.teams_alive = lambda tm: [e for e in ctx.teams[tm] if e.alive]
    pets = {1: getattr(team1, 'pet', None), 2: getattr(team2, 'pet', None)}
    for p in pets.values():
        if p:
            p['energy'] = p.get('energy0', 50); p['dmg'] = 0; p['heal'] = 0
    turns = []
    alive = lambda t: [u for u in t if u.alive]
    for u in team1 + team2:
        _init_unit(u, ctx)
    B._origin_battle_start(team1); B._origin_battle_start(team2)
    pre = []
    ctx.rnd = 1
    for u in team1 + team2:
        fire(ctx, u, 'battle_start', pre)
    ctx.rnd = 0
    while ctx.rnd < B.MAX_ROUND and alive(team1) and alive(team2):
        ctx.rnd += 1
        rnd = ctx.rnd
        _expire_cond(ctx)
        B._origin_round_start(team1, team2, rnd, rng, pre)
        B._origin_round_start(team2, team1, rnd, rng, pre)
        for u in alive(team1) + alive(team2):
            fire(ctx, u, 'round_start', pre)
            fire(ctx, u, 'round_n', pre, arg=rnd)
        process_deaths(ctx, pre)
        order = sorted(alive(team1) + alive(team2), key=lambda u: (-B.eff_speed(u, rnd), u.team, u.pos))
        for u in order:
            if not u.alive:
                continue
            if any(status_on(u, k, rnd) for k in HARD) or u.stun_until >= rnd:
                continue
            if not ctx.foes(u):
                break
            anger_before = u.energy
            use_skill = u.energy >= B.ENERGY_CAP and not status_on(u, 'silence', rnd)
            if not use_skill and status_on(u, 'cripple', rnd):
                continue
            hits, after = act(ctx, u, use_skill)
            lists = [B.enc_list_effect(hits), B.enc_list_effect(after)]
            if pre:
                lists.insert(0, B.enc_list_effect(pre)); pre = []
            atk = B.enc_attack(u.team, u.pos, 1 if use_skill else 0, lists, rnd)
            turns.append(B.enc_turn(rnd, u.team, u.pos, anger_before, [atk]))
            if not alive(team1) or not alive(team2):
                break
        end = list(pre); pre = []
        if alive(team1) and alive(team2) and (pets[1] or pets[2]):
            pets_round_end(ctx, pets, turns, end)
        if alive(team1) and alive(team2):
            round_end(ctx, end)
        if end:
            atk = B.enc_attack(0, 0, 0, [B.enc_list_effect(end)], rnd)
            turns.append(B.enc_turn(rnd, 0, 0, 0, [atk]))
    win = 1 if alive(team1) and not alive(team2) else 2
    return {'win': win, 'turns': turns, 'rounds': ctx.rnd}
