# -*- coding: utf-8 -*-
"""arena.py - Dau truong (Vuong mien pha le / CrystalCrownScene) voi doi thu may.

Service (CrystalCrownScene.ProcessKEvent @0x1f387xx, ArenaScene.ProcessKEvent):
  327 ARENA_STATUS       req [] -> CV [?, demNguocPhaLe, trangThaiThachDau, demNguocThachDau, trangThaiVoSong, demNguocVoSong]
  328 CRYSTAL_STATUS     req [] -> LCV
        v0.aLong = [chienLuc, hang, diem, giaVe, veMoiTran]   (PanelPlayerArenaInfo.SetPlayerInfo)
        v1.aLong = uid doi phong thu (1..7 phan tu; rong -> client bat buoc chon doi phong thu)
        -> client goi tiep GetNextArenaRival (333) neu het danh sach doi thu.
  329 CRYSTAL_BATTLE_RECORD req [] -> LCV, moi CV = 1 tran:
        aString[0]=ten doi thu ; aLong=[idDoiThu, battleId, loaiAvatar, avatar, cap, diemThayDoi,
                                        giayTruoc, thang(1/0), laNguoiDanh, khungAvatar]
  331 CRYSTAL_SET_DEFENSE req [uid...] -> CV rong (client tu goi lai 328)
  332 CRYSTAL_BUY_TICKET req [soVe] -> CV [giaVe, soVe (item 4), kimCuong]
  333 CRYSTAL_SEARCH_OPPONENT req [] -> PbListUser (ArenaPlayer: id, name, power, level, avatar[0..1],
        info.aLong[0]=diem, userInfo.aLong[0]=khung avatar (BAT BUOC co), team = PbTeamHeroInfo)
  334 CRYSTAL_BATTLE     req [idDoiThu, uid vi tri 0..5] -> PbListBattleResult (ModePlay 13 = MODE_CRYSTALCROWN)
  340 CRYSTAL_TOP_PLAYER req [] -> PbListUser (hang = thu tu trong danh sach)
  2013 BATTLE_VERIFY_CRYSTAL_CROWN req [] -> LCV [CV qua RECEIVED, CV [diemMinh, +-, diemDoiThu, +-]]
        (BattleEndArenaWin/LoseView chi hien man ket qua khi nhan service nay)
Ve danh = vat pham tieu hao 4 'Giay Thach Dau'. Qua hang ngay theo db_arena_reward (gui thu).
Doi thu la may: danh sach co dinh theo nguoi choi, suc manh tang theo diem.
So ve mien phi, gia ve, diem cong/tru, qua thang la server tu dat.
"""
import datetime, random, time
import econ, gamedata as gd
import battle as bt
import pbwire as pb

ITEM_TICKET = 4          # Giay Thach Dau
ITEM_GLORY = 19          # Xu Chien Truong (cua hang chien truong)
FREE_TICKETS = 5         # moi ngay nap lai toi thieu so ve nay
TICKET_GEM = 20          # gia 1 ve
TICKET_PER_BATTLE = 1
START_POINT = 1000
NUM_BOTS = 50
TOP_SIZE = 50
MODE_CRYSTALCROWN = 13

BOT_NAMES = [
    'Kiếm Sĩ Lang Thang', 'Thợ Săn Quỷ', 'Hơi Thở Gió', 'Lửa Bất Diệt', 'Trăng Khuyết',
    'Bóng Đêm', 'Sấm Sét', 'Hoa Tử Đằng', 'Mặt Trời Mọc', 'Sương Mù', 'Băng Giá', 'Đá Tảng',
    'Sóng Nước', 'Côn Trùng', 'Âm Thanh', 'Rắn Trắng', 'Hồng Liên', 'Tuyết Rơi', 'Gió Bắc',
    'Lá Phong', 'Hắc Kiếm', 'Bạch Hổ', 'Thanh Long', 'Chu Tước', 'Huyền Vũ', 'Kỳ Lân',
    'Lôi Điểu', 'Viêm Đế', 'Thủy Thần', 'Phong Vân', 'Nhật Nguyệt', 'Tinh Tú', 'Ám Ảnh',
    'Hỏa Quyền', 'Vô Ảnh', 'Thiết Bích', 'Lãng Khách', 'Độc Cô', 'Thiên Lang', 'Hàn Băng',
    'Kim Ô', 'Ngân Hà', 'Liệt Hỏa', 'Huyết Nguyệt', 'Tử Vi', 'Bão Tố', 'Mộc Lan', 'Hắc Long',
    'Thiên Sứ', 'Ma Kiếm',
]


def _day():
    return datetime.date.today().toordinal()

def _secs_to_week_end():
    now = datetime.datetime.now()
    nxt = (now + datetime.timedelta(days=7 - now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((nxt - now).total_seconds()))


# ------------------------------------------------------------------ doi thu may
# BOT MANH (v2): doi hinh top dung tu du lieu game - moi he (abyss/dark/forest/light) chon 6 tuong hang 6 dang cao
# nhat (db star 10) luc chien cao nhat, co it nhat 1 Tien phong (dung dau) va 1 Ho tro (hoi mau), cung he -> hao quang.
# Tuong bot build NHU tuong nguoi choi: 15 sao, bac 6, Thuc tinh, set VIP + than khi co TRAN 12 sao, va cac he cuong
# hoa toan tai khoan (copy tu nguoi choi). Sau do nhan chi so theo hang: _bot_mul (hang thap yeu, top manh hon minh).
BOT_VER = 4                                   # v3: cap 330, Thuc tinh/Thien phu ngau nhien, QHA full, an, Huyet chu; bo Inosuke
BOT_MUL_LOW, BOT_MUL_TOP = 1.0, 5.0   # v4 (an bot theo luat game):            # he so chi so bot diem ~640 .. ~2600 (do bang mo phong: ngang diem minh
                                              # thang ~4/6, top 10 thang ~1-3/6)
BOT_LV_LOW = 260
FACTIONS = ('abyss', 'dark', 'forest', 'light')

BOT_LV = 600                                  # 5 sao canh (15 sao) -> cap toi da
INT32_MAX = 2 ** 31 - 1                       # client hien luc chien doi thu dang int32 (vuot -> so am)

def _bot_level(point):
    return BOT_LV

def _bot_mul(point):
    """He so chi so theo diem: ~640 -> BOT_MUL_LOW, ~2600 -> BOT_MUL_TOP."""
    f = max(0.0, min(1.0, (int(point) - 640) / 1960))
    return BOT_MUL_LOW + (BOT_MUL_TOP - BOT_MUL_LOW) * f

_C = {}

def _hero_power(hid):
    return bt.Unit(1, 0, int(hid), 330, 15, 1.0, 6).power()

def _faction_pool(fac):
    k = ('pool', fac)
    if k not in _C:
        pool = [h for h in gd.released_heroes() if str(h.get('star')) == '10' and int(gd.num(h.get('rank'), 0)) >= 6
                and h.get('type') == fac and str(h['id']) not in getattr(gd, 'EXTRA_RELEASE', ())]   # Inosuke: thieu anh
        _C[k] = sorted(pool, key=lambda h: -_hero_power(h['id']))
    return _C[k]

def _lineup(pool, rnd=None):
    """6 tuong: Tien phong manh nhat + Ho tro manh nhat + 4 tuong manh nhat con lai; Tien phong xep vi tri dau."""
    pool = list(pool)
    if rnd:                                       # bien the: bo ngau nhien vai tuong trong top 12
        pool = pool[:12]
        rnd.shuffle(pool)
        pool = sorted(pool[:9], key=lambda h: -_hero_power(h['id']))
    pick = []
    for cls in ('warrior', 'priest'):
        h = next((x for x in pool if x.get('class') == cls and x not in pick), None)
        if h:
            pick.append(h)
    for h in pool:
        if len(pick) >= 6:
            break
        if h not in pick:
            pick.append(h)
    order = {'warrior': 0, 'assassin': 1, 'mage': 2, 'ranger': 2, 'priest': 3}
    pick.sort(key=lambda h: order.get(h.get('class'), 2))
    return [int(h['id']) for h in pick]

def top_teams():
    """Doi hinh top moi he."""
    return {f: _lineup(_faction_pool(f)) for f in FACTIONS}

def _all_pool():
    if 'allpool' not in _C:
        _C['allpool'] = sorted((h for f in FACTIONS for h in _faction_pool(f)), key=lambda h: -_hero_power(h['id']))
    return _C['allpool']

def _mixed_lineup(rnd, top_n):
    """Doi hon hop nhieu he: 1 Tien phong + 1 Ho tro + 4 tuong ngau nhien trong top_n manh nhat."""
    pool = _all_pool()[:top_n]
    pick = []
    for cls in ('warrior', 'priest'):
        c = [h for h in pool if h.get('class') == cls]
        if c:
            pick.append(rnd.choice(c))
    rest = [h for h in pool if h not in pick]
    rnd.shuffle(rest)
    pick += rest[:6 - len(pick)]
    order = {'warrior': 0, 'assassin': 1, 'mage': 2, 'ranger': 2, 'priest': 3}
    pick.sort(key=lambda h: order.get(h.get('class'), 2))
    return [int(h['id']) for h in pick]

def _make_bots(player, old=None):
    """50 bot, moi bot 1 doi rieng: 1/2 doi cung he (6 tuong ngau nhien trong top 12 cua he), 1/2 doi hon hop
    (Tien phong + Ho tro + 4 tuong ngau nhien trong top 40 / top 70 toan bo). Top 4 = doi manh nhat moi he."""
    rnd = random.Random(int(player.get('userId', 1)) * 7919 + 17)
    tops = top_teams()
    bots, seen = [], set()
    for i in range(NUM_BOTS):
        point = 2600 - i * (2000 // NUM_BOTS) + rnd.randint(-15, 15)    # ~2600 .. ~640
        if old and i < len(old):
            point = int(old[i].get('point', point))
        fac = FACTIONS[i % len(FACTIONS)]
        for _ in range(20):
            if i < 4:
                heroes = tops[fac]
            elif rnd.random() < 0.5:
                heroes = _lineup(_faction_pool(fac), rnd)
            else:
                heroes = _mixed_lineup(rnd, 40 if i < 25 else 70)
            if tuple(sorted(heroes)) not in seen:
                break
        seen.add(tuple(sorted(heroes)))
        bots.append({'id': 900001 + i, 'name': BOT_NAMES[i % len(BOT_NAMES)], 'point': point,
                     'heroes': heroes, 'stars': [15] * len(heroes), 'v': BOT_VER,
                     'avatar': int(gd.heroes().get(str(rnd.choice(heroes)), {}).get('avatar') or 1)})
    return bots

def _bot_gear(hid):
    """[4 do + ma than khi + sao]: set VIP diem cao nhat (uu tien set mang ten tuong) + than khi co TRAN neu co."""
    if ('gear', hid) in _C:
        return _C[('gear', hid)]
    import equip, artifact as A, re
    H = gd.heroes(); hr = H.get(str(hid), {})
    av = str(hr.get('avatar'))
    a = [0] * 6
    for k in range(4):
        cand = [e for e in equip.items().values() if e['slot'] == k]
        best = max(cand, key=lambda e: (equip.score(e['id'], hid), any(str(x.get('hero_avatar')) == av for x in e['points']),
                                        e['quality'], e['star']))
        a[k] = best['id']
    fac = A.FACTION.get(str(hr.get('type', '')).lower(), 0); cls = A.CLASS.get(str(hr.get('class', '')).lower(), 0)
    W = {0: 2.5, 1: 6.6, 2: 0.33, 3: 5.0}
    best = (-1, 0, 0)
    for key, it in A.items().items():
        if not it['release'] or re.sub('<.*?>', '', it['name']).strip() in ('', 'NA'):
            continue
        st = next((s for s in range(12, 0, -1) if it['eff'].get(s)), 0)
        if not st:
            continue
        sc = 0.0
        for e in it['eff'][st]:
            if int(e.get('faction', 0) or 0) not in (0, fac) or int(e.get('clazz', 0) or 0) not in (0, cls):
                continue
            if 'hero_avatar' in e:
                if str(e['hero_avatar']) != av:
                    continue
                sc += 1e9
            p = e.get('point') or []
            sc += sum(v * W.get(int(kk), 20.0) for kk, v in zip(p[::2], p[1::2]))
        if (sc, st, key) > best:
            best = (sc, st, key)
    a[4], a[5] = best[2], best[1]
    _C[('gear', hid)] = a
    return a

def _best_gemsets(player, cls=None):
    """Bo Co ngu (gemsets) manh nhat cua tuong nguoi choi CUNG VAI TRO -> bot mac cung bo (an dung chung kho)."""
    k = ('gemsets', id(player), cls)
    if k not in _C:
        import gem
        H = gd.heroes()
        best, sc = None, -1
        for h in player.get('heroes', []):
            if not h.get('gemsets'):
                continue
            if cls and str(H.get(str(h['heroId']), {}).get('class', '')).lower() != cls:
                continue
            s = sum(abs(v) for v in gem._all_points(player, h).values())
            if s > sc:
                best, sc = h['gemsets'], s
        _C[k] = best if best or not cls else _best_gemsets(player)
    return _C[k]

GEM_SETS_ROLE = {                              # bo Co ngu (Cuc) hop vai tro - bot chon ngau nhien 2 bo (4 + 2 an)
    'assassin': [20, 21, 23, 26, 25], 'mage': [20, 21, 23, 26, 25], 'ranger': [20, 21, 23, 26, 25],
    'warrior': [25, 29, 30, 22, 28], 'priest': [24, 27, 28, 22, 30]}

def _bot_gems(b, i, hid, cls, items):
    """6 an pham Do (q6) cho tuong bot: 4 an bo chinh + 2 an bo phu, chi so goc = gem.roll_base (dung luat game,
    khong phai an 'hack' cua nguoi choi). Them vao `items` (kho ao cua bot), tra ve gemsets."""
    import gem
    rnd = random.Random(b['id'] * 977 + i * 31 + int(hid))
    sets = GEM_SETS_ROLE.get(cls) or GEM_SETS_ROLE['assassin']
    main, sub = rnd.sample(sets, 2)
    ids = []
    for k in range(gem.SLOTS):
        gid = -(b['id'] * 100 + i * 10 + k)
        items[str(gid)] = {'set': main if k < 4 else sub, 'cls': gem.CLASS_ID.get(cls, 1), 'q': 6,
                           'base': gem.roll_base(6, rnd), 'hero': 0, 'slot': 0, 'v': gem.GEM_VER}
        ids.append(gid)
    return {'cur': 1, 'sets': [ids] + [[0] * gem.SLOTS for _ in range(gem.SETS - 1)], 'names': ['Bo 1', 'Bo 2', 'Bo 3', 'Bo 4']}

def _bot_extras(b, i, hid):
    """Tinh nang rieng tung tuong bot (ngau nhien co dinh theo bot): Thuc tinh, Thien phu cap toi da."""
    import eskill, talent
    rnd = random.Random(b['id'] * 131 + i * 7 + int(hid))
    gr = eskill.groups()
    skills = [rnd.randrange(max(1, len(gr.get(eskill.FIRST_STAR + g, [0])))) for g in range(eskill.GROUPS)]
    tb, _, _ = talent.tables()
    table = rnd.choice(sorted(tb))
    tal = {'level': talent.level_max(), 'star': 6, 'table': table, 'skills': [rnd.choice(x) for x in tb[table]],
           'addLevel': 270, 'changed': 1, 'spent': {}}
    return skills, tal

def _bot_player(player, b):
    """Nguoi choi ao cho bot: chung cac he cuong hoa toan tai khoan cua nguoi choi, tuong = doi hinh bot,
    moi tuong: 15 sao cap 330 bac 6, set VIP + tran, Thuc tinh + Thien phu ngau nhien, Quy Hoa An full,
    bo an manh nhat cua nguoi choi, ca doi trong Huyet chu."""
    import germa
    lv = _bot_level(b['point'])
    bp = dict(player)
    H = gd.heroes()
    heroes = []
    pg = player.get('gems') or {}
    gitems = dict(pg.get('items') or {})
    bp['gems'] = {'next': pg.get('next', 1), 'items': gitems}       # kho an ao: an nguoi choi + an bot
    for i, hid in enumerate(b['heroes']):
        gs = _bot_gems(b, i, hid, str(H.get(str(hid), {}).get('class', '')).lower(), gitems)
        sk, tal = _bot_extras(b, i, hid)
        h = {'id': b['id'] * 10 + i, 'heroId': hid, 'level': lv, 'star': 15, 'tier': 6, 'position': i,
             'aItem': list(_bot_gear(hid)), 'skills': sk, 'talent': tal, 'skinUse': _bot_skin(b, i, hid)}
        if gs:
            h['gemsets'] = gs
        heroes.append(h)
    bp['heroes'] = heroes
    voids, _ = germa._void_db(); G = germa.germa_heroes()
    gm = dict(player.get('germa') or {})
    for h in heroes:
        if int(h['heroId']) in G:
            gm[str(h['id'])] = {'v': [len(voids[k]['buff']) for k in range(12)], 's': [1] * 4, 'spent': {}}
    bp['germa'] = gm
    if player.get('bloodspell'):
        bs = dict(player['bloodspell'])
        bs['heroes'] = [h['id'] for h in heroes][:max(5, int(bs.get('slot', 5)))]
        bp['bloodspell'] = bs
    return bp


def _state(player):
    _C['player'] = player                                 # bot dung chung he cuong hoa toan tai khoan
    a = player.setdefault('arena', {})
    if 'bots' not in a:
        a.update({'point': START_POINT, 'bots': _make_bots(player), 'records': [], 'defense': []})
    elif any(b.get('v') != BOT_VER for b in a['bots']):         # bot cu (5 tuong 5-6 sao) -> doi hinh top, giu diem
        a['bots'] = _make_bots(player, a['bots'])
    if not a.get('defense'):                               # doi phong thu mac dinh: 5 tuong dau tien
        a['defense'] = [h['id'] for h in player['heroes'][:5]] + [0]
    if a.get('day') != _day():
        if a.get('day'):
            _daily_reward(player, a)
        a['day'] = _day()
        have = econ.count(player, ITEM_TICKET)
        if have < FREE_TICKETS:
            econ.grant(player, [(econ.MAT, 1, ITEM_TICKET, FREE_TICKETS - have)])
    return a

def _bot(a, bid):
    return next((b for b in a['bots'] if b['id'] == int(bid)), None)

def _bot_team(b, team=2, player=None):
    if player is None:
        player = _C.get('player') or {'heroes': []}
    bp = _bot_player(player, b)
    out = bt.team_from_player(bp, [h['id'] for h in bp['heroes']])
    mul = _bot_mul(b['point'])
    for u in out:
        u.team = team
        u.is_player = True          # doi thu dau truong = nguoi choi -> ap Tang/Giam ST PVP (91/1105)
        u.atk *= mul; u.armor *= mul
        u.hp_max = int(u.hp_max * mul); u.hp = u.hp_max
        u.spawn_points = u.point_list()
    return out

def _bot_power(b, player=None):
    k = ('pw', b['id'], b['point'], int(time.time()) // 300)     # lam moi moi 5 phut (he cuong hoa nguoi choi doi)
    if k not in _C:
        _C[k] = sum(u.power() for u in _bot_team(b, player=player))
    return _C[k]

def _player_power(player, a):
    return sum(u.power() for u in bt.team_from_player(player, a['defense']))

def _ranking(player, a):
    """[(diem, laNguoiChoi, bot|None)] sap xep giam dan; nguoi choi dung truoc bot cung diem."""
    rows = [(b['point'], 0, b) for b in a['bots']] + [(a['point'], 1, None)]
    rows.sort(key=lambda r: (-r[0], -r[1]))
    return rows

def _my_rank(player, a):
    return next(i for i, r in enumerate(_ranking(player, a), 1) if r[2] is None)

def _daily_reward(player, a):
    rank = _my_rank(player, a)
    row = next((r for r in gd.table('db_arena_reward') if rank <= int(gd.num(r.get('limit_rank'), 0))), None)
    if not row:
        return
    bonus = [2, int(gd.num(row.get('diamonds')))]
    if gd.num(row.get('magic_dust')):
        bonus += [3, 1, econ.ITEM_MAGIC_DUST, int(gd.num(row['magic_dust']))]
    if gd.num(row.get('glory_coin')):
        bonus += [3, 1, ITEM_GLORY, int(gd.num(row['glory_coin']))]
    import mail
    mail.add_mail(player, 'Thưởng Đấu trường', 'Phần thưởng hạng %d Đấu trường hôm qua.' % rank, bonus)


# ------------------------------------------------------------------ ma hoa
def enc_team_hero(hid, level, star, uid=0, tier=0, skin=0):
    """pbdson.PbTeamHeroInfo {1 id, 2 heroId, 3 level, 4 star, 5 point[], 6 skin, 7 tier}"""
    return pb.w_int(1, uid) + pb.w_int(2, hid) + pb.w_int(3, level) + pb.w_int(4, star) + \
        pb.w_int(6, int(skin or 0)) + pb.w_int(7, tier)

def _bot_skin(b, i, hid):
    """Skin bot mac (ngau nhien co dinh): 60% tuong co skin se mac 1 skin."""
    import skinstar
    sk = skinstar.hero_skins(hid)
    rnd = random.Random(b['id'] * 53 + i)
    return rnd.choice(sk) if sk and rnd.random() < 0.6 else 0

def _user_bot(b):
    lv = _bot_level(b['point'])
    team = [enc_team_hero(h, lv, s, uid=b['id'] * 10 + i, tier=6, skin=_bot_skin(b, i, h))
            for i, (h, s) in enumerate(zip(b['heroes'], b['stars']))]
    return pb.enc_pbuser(id=b['id'], username=str(b['id']), name=b['name'], power=min(INT32_MAX, _bot_power(b)),
                         level=min(100, lv), avatar=[0, int(b.get('avatar') or 1)], vipInfo=[0, 0, 0, 0], team=team,
                         clanInfo=pb.enc_common_vector(a_string=['']),
                         info=pb.enc_common_vector(a_long=[b['point']]),
                         userInfo=pb.enc_common_vector(a_long=[0]))

def _user_me(player, a):
    byid = {h['id']: h for h in player['heroes']}
    team = [enc_team_hero(byid[u]['heroId'], byid[u].get('level', 1), byid[u].get('star', 1), uid=u,
                          tier=byid[u].get('tier', 0), skin=byid[u].get('skinUse', 0)) for u in a['defense'] if u in byid]
    return pb.enc_pbuser(id=player['userId'], username=str(player['userId']), name=player['name'],
                         power=min(INT32_MAX, _player_power(player, a)), level=player['level'], avatar=[0, 1],
                         vipInfo=[player.get('vip', 0), 0, 0, 0], team=team,
                         clanInfo=pb.enc_common_vector(a_string=['']),
                         info=pb.enc_common_vector(a_long=[a['point']]),
                         userInfo=pb.enc_common_vector(a_long=[0]))

def enc_list_user(users, my_rank=0):
    """pbdson.PbListUser {1 aUser[], 2 name, 3 myRank, 4 myInfo}"""
    out = b''.join(pb.w_msg(1, u) for u in users)
    return out + pb.w_int(3, my_rank)

def status_lcv(g, player):
    a = _state(player)
    v0 = [_player_power(player, a), _my_rank(player, a), a['point'], TICKET_GEM, TICKET_PER_BATTLE]
    return g._lcv((v0, []), ([int(u) for u in a['defense']], []))


# ------------------------------------------------------------------ handler
def h_arena_status(g, player, a, s):
    _state(player)
    w = _secs_to_week_end()
    return pb.enc_common_vector(a_long=[0, w, 0, w, 0, 0])

def h_status(g, player, a, s):
    res = status_lcv(g, player)
    g.save_player(player)
    return res

def h_set_defense(g, player, a, s):
    st = _state(player)
    mine = {h['id'] for h in player['heroes']}
    uids = [int(u) if int(u) in mine else 0 for u in a[:6]]
    if any(uids):
        st['defense'] = uids
        g.save_player(player)
        g.log(f'     dau truong: doi phong thu {uids}')
    return pb.enc_common_vector()

def h_buy_ticket(g, player, a, s):
    _state(player)
    n = max(1, int(a[0])) if a else 1
    cost = TICKET_GEM * n
    if econ.can_pay(player, gem=cost):
        econ.pay(player, gem=cost)
        econ.grant(player, [(econ.MAT, 1, ITEM_TICKET, n)])
        g.save_player(player)
        g.log(f'     dau truong: mua {n} ve (-{cost} KC)')
    return pb.enc_common_vector(a_long=[TICKET_GEM, econ.count(player, ITEM_TICKET), int(player.get('diamond', 0))])

def h_search(g, player, a, s):
    st = _state(player)
    me = st['point']
    bots = sorted(st['bots'], key=lambda b: abs(b['point'] - me))[:12]
    rnd = random.Random()
    pick = sorted(rnd.sample(bots, min(6, len(bots))), key=lambda b: -b['point'])
    return enc_list_user([_user_bot(b) for b in pick], _my_rank(player, st))

def h_top(g, player, a, s):
    st = _state(player)
    users = []
    for _, is_me, b in _ranking(player, st)[:TOP_SIZE]:
        users.append(_user_me(player, st) if is_me else _user_bot(b))
    return enc_list_user(users, _my_rank(player, st))

def h_records(g, player, a, s):
    st = _state(player)
    now = int(time.time())
    vecs = []
    for r in reversed(st.get('records', [])):
        vecs.append(pb.enc_common_vector(
            a_long=[r['opp'], r['battle'], 0, 1, r['level'], r['change'], max(0, now - r['time']),
                    1 if r['win'] else 0, 1, 0],
            a_string=[r['name']]))
    return pb.enc_list_common_vector(vecs)

def _point_change(me, opp, win):
    if win:
        return max(5, min(40, 20 + (opp - me) // 25))
    return -max(3, min(30, 15 + (me - opp) // 25))

def h_battle(g, player, a, s):
    st = _state(player)
    b = _bot(st, a[0]) if a else None
    if not b:
        g.log('     dau truong: khong thay doi thu')
        return b''
    if econ.count(player, ITEM_TICKET) < TICKET_PER_BATTLE:
        g.log('     dau truong: het ve')
        return b''
    econ.pay(player, items={ITEM_TICKET: TICKET_PER_BATTLE})
    uids = a[1:8]                       # 6 tuong + pet
    t1 = bt.team_from_player(player, uids) or bt.team_from_player(player, st['defense'])
    t2 = _bot_team(b, player=player)
    sim = bt.simulate(t1, t2, seed=int(time.time()))
    win = sim['win'] == 1
    me_old, opp_old = st['point'], b['point']
    d = _point_change(me_old, opp_old, win)
    st['point'] = max(0, me_old + d)
    b['point'] = max(0, opp_old - d)
    reward = [(econ.MAT, 1, ITEM_GLORY, 2 if win else 1)]
    if win:
        reward.append((econ.GOLD, 20000))
    bonus = econ.grant(player, reward, g.new_hero)
    st['seq'] = int(st.get('seq', 0)) + 1
    bid = st['seq']
    st['last'] = [st['point'], d, b['point'], -d]
    st.setdefault('records', []).append({'opp': b['id'], 'name': b['name'], 'battle': bid,
                                         'level': min(100, _bot_level(b['point'])), 'change': d,
                                         'time': int(time.time()), 'win': win})
    st['records'] = st['records'][-20:]
    g.save_player(player)
    g.log(f'     dau truong vs {b["name"]} (diem {opp_old}, cap {_bot_level(opp_old)}): thang={win} '
          f'diem {me_old}->{st["point"]} ve con={econ.count(player, ITEM_TICKET)}')
    res = bt.enc_battle_result(t1, t2, sim)
    g.push(328, status_lcv(g, player))
    return bt.enc_list_battle_result(
        [res], sim['win'], bonus=bonus, attacker=g.attacker_cv(player),
        defender=pb.enc_common_vector(a_long=[b['id'], 0, 1, min(100, _bot_level(opp_old))], a_string=[b['name']]),
        battle_id=bid, battle_type=MODE_CRYSTALCROWN, battle_mode=1,
        atk_power=sum(u.power() for u in t1), def_power=sum(u.power() for u in t2),
        star=3 if win else 0)

def h_lineup(g, player, a, s):
    """119 COMMON_GET_PLAYER_LINEUP [userId, loai] -> PbUser (PopupPlayerInfoLua: ten, avatar, luc chien, team 6/doi)."""
    st = _state(player)
    uid = int(a[0]) if a else 0
    b = _bot(st, uid)
    if b:
        return _user_bot(b)
    return _user_me(player, st)

def h_verify(g, player, a, s):
    st = _state(player)
    last = st.get('last') or [st['point'], 0, 0, 0]
    return g._lcv(([], []), (last, []))


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((327, 'h_arena_status'), (328, 'h_status'), (329, 'h_records'), (331, 'h_set_defense'),
                      (332, 'h_buy_ticket'), (333, 'h_search'), (334, 'h_battle'), (340, 'h_top'),
                      (2013, 'h_verify'), (119, 'h_lineup')):
        g.HANDLERS[sid] = m(name)
