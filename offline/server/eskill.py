# -*- coding: utf-8 -*-
"""eskill.py - Ky nang sao canh (ESkill; PopupHeroESkill / PanelHeroESkill C#).

Moi sao canh 11..15 la 1 nhom gom 3 noi tai (db_e_skill: hero_level = sao, order = thu tu trong nhom).
Tuong dat sao do thi chon 1 trong 3; doi lua chon thoai mai (client co nut doi, khong ton phi).

Request 243 HERO_PICK_ESKILL [heroUid, nhom (0 = 11 sao), thuTuSkill (0..2)]  (DataSender.HeroPickESkill)
Response: client bo qua noi dung (PopupHeroESkill.ProcessKEvent 0xf3 -> SetSkillActive), roi tu goi 207.
Luu: PbHero.skills (field 12) = [thuTu nhom 0, thuTu nhom 1, ...], -1 = chua chon
     (HeroModel.ImportFromPbHero: sao >= 11 -> m_ListIndexESkillActive.AddRange(pb.skills)).
Tran dau: chi cong cac noi tai chi so (% mau, % cong, + toc do); noi tai dac biet chua mo phong.
"""
import os, re
import gamedata as gd
import pbwire as pb

FIRST_STAR = 11
GROUPS = 5
# e_skill_id -> (loai, gia tri): 'hp%' / 'atk%' / 'speed'
STAT_SKILLS = {1: [('hp%', 12)], 2: [('atk%', 10)], 3: [('speed', 30)],
               12: [('speed', 100)], 13: [('atk%', 20)], 14: [('hp%', 20)]}
# Chi so phu cua noi tai -> PointModel id (don vi db: 150 = 15%) -> hien tren bang chi so + ap trong tran (battle.POINT_MODS)
POINT_SKILLS = {4: {50: 150},     # giam 15% ST khi bi chi mang
                5: {58: 150},     # giam 15% ST dot/doc/chay mau
                6: {52: 150},     # +15% hieu qua nhan hoi mau
                13: {11: 100},    # +10% mien chong
                14: {12: 100}}    # +10% giam sat thuong
# Cac noi tai do server tinh bang chi so (STAT_SKILLS + POINT_SKILLS) -> skills.rules_for bo qua de khong cong 2 lan
HANDLED = set(STAT_SKILLS) | set(POINT_SKILLS)
_cache = {}


def groups():
    """{sao: [e_skill_id theo order]} doc tu db_e_skill (file JSON co ngoac kep chua escape -> tach bang regex)."""
    if 'g' in _cache:
        return _cache['g']
    best = {}
    for p in gd._variants('db_e_skill'):
        try:
            s = open(p, encoding='utf-8-sig').read()
        except Exception:
            continue
        rows = re.findall(r'"e_skill_id":\s*(\d+).*?"hero_level":\s*(\d+),\s*"order":\s*(\d+)', s, re.S)
        if len(rows) > sum(len(v) for v in best.values()):
            g = {}
            for i, lv, o in rows:
                g.setdefault(int(lv), []).append((int(o), int(i)))
            best = {k: [i for _, i in sorted(v)] for k, v in g.items()}
    _cache['g'] = best
    return best

# Tu mo theo sao: nhom nao tuong da du sao ma chua chon -> mac dinh skill thu tu DEFAULT_PICK[nhom].
DEFAULT_PICK = [0, 0, 0, 0, 0]
# THUC TINH cong don: moi o sao canh da mo nhan Cong & Mau tren TONG chi so (sau moi he khac) x AWAKEN_MULT.
# 5 o (15 sao) = x AWAKEN_MULT**5. Doi so nay de chinh do manh.
AWAKEN_MULT = 2.0


def opened(h):
    """So o sao canh da mo theo sao (11 sao = 1 ... 15 sao = 5)."""
    return max(0, min(GROUPS, int(h.get('star', 1)) - FIRST_STAR + 1))


def effective(h):
    """Lua chon sao canh thuc te: [thuTu nhom 0, ...] cho cac nhom da mo; nhom chua chon -> DEFAULT_PICK."""
    n = opened(h)
    sk = [int(x) for x in (h.get('skills') or [])][:n]
    sk += [-1] * (n - len(sk))
    g = groups()
    for gi in range(n):
        grp = g.get(FIRST_STAR + gi) or []
        if not (0 <= sk[gi] < len(grp)):
            sk[gi] = DEFAULT_PICK[gi] if DEFAULT_PICK[gi] < len(grp) else 0
    return sk


def active_ids(h):
    """Danh sach e_skill_id dang bat cua tuong."""
    g = groups()
    out = []
    for gi, idx in enumerate(effective(h)):
        grp = g.get(FIRST_STAR + gi) or []
        if 0 <= idx < len(grp):
            out.append(grp[idx])
    return out


def h_pick(g, player, a, s_):
    if len(a) < 3:
        return pb.enc_common_vector()
    # Client gui nhom 1-BASED: PopupHeroESkill log 'Set skill active 3-1' (nhom 14 sao) nhung DataSender.HeroPickESkill
    # gui [uid, 4, 1]. -> tru 1 de ra chi so nhom 0-based (0 = 11 sao) dung voi PbHero.skills.
    uid, gi, idx = int(a[0]), int(a[1]) - 1, int(a[2])
    h = next((x for x in player['heroes'] if int(x['id']) == uid), None)
    grp = groups().get(FIRST_STAR + gi)
    if gi < 0 or not h or not grp or not (0 <= idx < len(grp)) or int(h.get('star', 1)) < FIRST_STAR + gi:
        g.log(f'     sao canh: khong chon duoc nhom {gi} skill {idx} cho tuong {uid}')
        return pb.enc_common_vector()
    sk = effective(h)
    sk += [-1] * (gi + 1 - len(sk))
    sk[gi] = idx
    h['skills'] = sk
    g.save_player(player)
    g.log(f'     sao canh: tuong {uid} nhom {FIRST_STAR + gi} sao chon skill {grp[idx]} -> {sk}')
    return pb.enc_common_vector(a_long=[uid, gi, idx])


def apply_battle(h, u):
    """Thuc tinh: goi SAU CUNG (sau moi he cong chi so) -> % Cong/Mau va he so thuc tinh nhan tren TONG chi so."""
    hp_pct = atk_pct = speed = 0
    for sid in active_ids(h):
        for kind, v in STAT_SKILLS.get(sid, []):
            if kind == 'hp%':
                hp_pct += v
            elif kind == 'atk%':
                atk_pct += v
            else:
                speed += v
    mult = AWAKEN_MULT ** opened(h)
    if not (hp_pct or atk_pct or speed) and mult == 1:
        return
    u.atk = u.atk * (100 + atk_pct) / 100 * mult
    u.speed += speed
    u.hp_max = int(u.hp_max * (100 + hp_pct) / 100 * mult); u.hp = u.hp_max
    u.spawn_points = u.point_list()


def extra_points(player, h):
    """{pointId: giaTri} tu noi tai sao canh dang bat (battle.POINT_MODS)."""
    out = {}
    if int(h.get('star', 1)) < FIRST_STAR:
        return out
    for sid in active_ids(h):
        for k, v in POINT_SKILLS.get(sid, {}).items():
            out[k] = out.get(k, 0) + v
    return out


def register(g):
    import sys
    g.HANDLERS[243] = lambda p, a, s: sys.modules[__name__].h_pick(sys.modules['game'], p, a, s)
