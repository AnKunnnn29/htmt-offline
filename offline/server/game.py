# -*- coding: utf-8 -*-
"""game.py - Logic game offline HTMT (handler tung service, trang thai nguoi choi).
Server (server.py) tu nap lai file nay khi no thay doi -> sua handler khong can restart."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pbwire as pb
import gamedata as gd
import econ

STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'state')

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

HERE = os.path.dirname(os.path.abspath(__file__))
# svcspec.json sinh tu dong (offline/re/svcmap.py + gen_spec.py): ten, kieu container, kich thuoc toi thieu
SPEC = {int(k): v for k, v in json.load(open(os.path.join(HERE, 'svcspec.json'), encoding='utf-8')).items()}
SVC = {k: v['name'] for k, v in SPEC.items()}

os.makedirs(STATE_DIR, exist_ok=True)

_PUSHES = []
def push(aid, data):
    """Gui them 1 action (server-initiated) ngay sau response hien tai."""
    _PUSHES.append((aid, data))

def take_pushes():
    out = list(_PUSHES); _PUSHES.clear()
    return out

def svc_name(aid):
    return SVC.get(aid, '???')


def generic_response(aid):
    """Response 'an toan' theo spec: dung kieu container, du phan tu de client khong IndexOutOfRange."""
    s = SPEC.get(aid)
    if not s:
        return pb.enc_common_vector(), 'CV(unknown)'
    t = s['type']
    nl = max(s['nlong'], 0); ns = max(s['nstr'], 0)
    cv = pb.enc_common_vector(a_long=[0] * nl, a_string=[''] * ns)
    if t == 'CommonVector':
        return cv, 'CV[%d,%d]' % (nl, ns)
    if t == 'ListCommonVector':
        n = s['nvec'] if s.get('loop_vec') else max(s['nvec'], 1)
        return pb.enc_list_common_vector([cv] * n), 'LCV[%dx(%d,%d)]' % (n, nl, ns)
    if t == 'BigListCommonVector':
        lcv = pb.enc_list_common_vector([cv] * max(s['nvec'], 1))
        return pb.w_len(1, lcv), 'BLCV'
    # PbListUser / PbListBattleResult / PbListHero / ... : message rong hop le (list rong)
    return b'', t + '(empty)'

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

# ----------------------------------------------------------------------------
# Trang thai nguoi choi (luu ra file JSON de giu qua cac lan choi)
# ----------------------------------------------------------------------------
STARTER_HEROES = [38, 3, 63, 4, 8]   # Tanjiro (luyen tap), Zenitsu, Inosuke, Nezuko nho, Giyu

def new_hero(pl, hero_id, level=1, star=None):
    db = gd.heroes().get(str(hero_id), {})
    pl['next_hero_uid'] = pl.get('next_hero_uid', 1000) + 1
    return {'id': pl['next_hero_uid'], 'heroId': int(hero_id), 'level': level,
            'star': star if star is not None else gd.num(db.get('star'), 1), 'tier': 0,
            'position': 0, 'exp': 0}

def migrate_player(pl):
    """Bo sung truong moi cho file save cu (khong mat du lieu)."""
    changed = False
    if 'heroes' not in pl:
        pl['heroes'] = [new_hero(pl, h) for h in STARTER_HEROES]; changed = True
    if 'campaign' not in pl:
        pl['campaign'] = {'cur': 1, 'auto': 1, 'afk_start': int(time.time())}; changed = True
    if econ.migrate(pl):
        changed = True
    # sua tuong bi nang pham khi chua du cap (ban server cu) -> ha bac, hoan vang/da
    for h in pl.get('heroes', []):
        while int(h.get('tier', 0)) > 0 and int(h.get('level', 1)) < econ.max_level_by_tier(int(h['tier']) - 1):
            r = upgrade_row(econ.max_level_by_tier(int(h['tier']) - 1) + 1)
            econ.grant(pl, [(1, int(gd.num(r.get('upgrade_gold'), 0)))])
            k = '1:%d' % econ.ITEM_PROMO_STONE
            pl.setdefault('items', {})[k] = pl['items'].get(k, 0) + int(gd.num(r.get('upgrade_stones'), 0))
            h['tier'] = int(h['tier']) - 1
            changed = True
    return changed

def load_player(uid):
    p = os.path.join(STATE_DIR, f'player_{uid}.json')
    if os.path.exists(p):
        pl = json.load(open(p, encoding='utf-8'))
    else:
        pl = {
            'userId': uid, 'session': f'sess_{uid}', 'serverId': 1,
            'name': 'NguoiChoi', 'level': 1, 'vip': 15, 'gold': 999999999,
            'diamond': 999999, 'created': False,
        }
        migrate_player(pl); save_player(pl)
        return pl
    if migrate_player(pl):
        save_player(pl)
    return pl

def save_player(pl):
    """Ghi nguyen tu: ghi file tam roi thay the (khong bao gio de lai file save rong/do dang)."""
    p = os.path.join(STATE_DIR, f'player_{pl["userId"]}.json')
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(pl, f, ensure_ascii=False, separators=(',', ':'))   # gon: nhanh hon moi request (khong thut dong)
    os.replace(tmp, p)

# ----------------------------------------------------------------------------
# Handler cho tung service protobuf. Nhan (player, a_long, a_string) -> list[str] JSON/aString
# Tra ve: data bytes cho PbAction (thuong la CommonVector). None = CommonVector rong.
# ----------------------------------------------------------------------------
HANDLERS = {}
def handler(aid):
    def deco(fn): HANDLERS[aid] = fn; return fn
    return deco

# 100 ENTER_SERVER: client gui [username,version,os,cp,lang,udid] + aLong[serverId]
@handler(100)
def h_enter(player, a_long, a_string):
    # Response = pbdson.Login { session, user(PbUser), aHeroId[], aMsg[], aHero[] }
    player['created'] = True
    events.touch_login(player)          # dem ngay dang nhap (su kien 7 ngay)
    save_player(player)
    # avatar/vipInfo: client doc theo index (toi index 1) -> can >=2 phan tu
    # clanInfo (CommonVector.aLong): client doc index 4 -> can >=5 phan tu
    cv_clan = pb.enc_common_vector(a_long=[0] * 8, a_string=[''] * 4)
    cv_info = pb.enc_common_vector(a_long=[0] * 8, a_string=[''] * 4)
    cv_uinfo = pb.enc_common_vector(a_long=[0] * 8, a_string=[''] * 4)
    user = pb.enc_pbuser(
        id=player['userId'], username=player['userId'], name=player['name'],
        gold=player['gold'], gem=player['diamond'], ruby=player.get('ruby', 0), power=0,
        exp=player.get('exp', 0),
        level=player['level'],
        avatar=[1, 0, 0, 0], vipInfo=[player['vip'], 0, 0, 0],
        team=[], clanInfo=cv_clan, info=cv_info, teamPet=[], userInfo=cv_uinfo,
    )
    return pb.enc_login(session=player['session'], user=user, a_hero_id=[], a_msg=[], a_hero=[])

# 113 REQUEST_CONFIG_DATA: config = CommonVector{ aLong[chi phi/cau hinh], aString[clientConfig JSON,...] }
@handler(113)
def h_config(player, a_long, a_string):
    client_config = {
        'home_theme': '', 'refresh_home_chat': 0, 'time_hide_home_chat': 0,
        'pet_ruin_on': 1, 'tower2_unlock': 0, 'hero_mastering_on': 0, 'funny_quiz_on': 0,
        'epic_equipment_on': 0, 'hero_regression_on': 0, 'fb_fanpage': '', 'msg_invalid_iap': '',
        'config_up_void': 0, 'discord_link': '', 'bravetrial1': 0,
    }
    cc = json.dumps(client_config, ensure_ascii=False)
    # 113 = ListCommonVector { aVector: [CommonVector,...] }.
    #   Lua TwkFixMaxHeroStar: aVector[0].aLong[8] = MaxStarHeroAllow
    #   C# PanelInitData: doc aVector[1], aLong[1] (cost/slot), List<object>[10]
    main_long = [0] * 20
    main_long[8] = 15          # max star hero
    def cv(along, astr):
        return pb.enc_common_vector(a_long=along, a_string=astr)
    vectors = [cv(main_long, [cc] + ['0'] * 15)]          # aVector[0]: config chinh + client_config JSON
    for _ in range(13):                                   # them nhieu vector de khong index-crash (toi [10]+)
        vectors.append(cv([0] * 20, [cc] + ['0'] * 15))
    return pb.enc_list_common_vector(vectors)


# 200 HERO_LIST = PbListHero (PanelInitData: GetHeroModelCopy(heroId) -> ImportFromPbHero -> GetPower)
@handler(200)
def h_hero_list(player, a_long, a_string):
    return pb.enc_list_hero(player['heroes'], player)


# 96 REQUEST_HELP_TEXT: aString[0]=key. 'client_config' -> rong (nhu truoc, da chay on).
@handler(96)
def h_help_text(player, a_long, a_string):
    key = a_string[0] if a_string else ''
    if key == 'client_config' or not key:
        return pb.enc_common_vector()
    return pb.enc_common_vector(a_long=[0, 0, 0, 0],
                                a_string=['Hướng dẫn', 'Bản offline: chưa có nội dung hướng dẫn cho mục này.'])


# 279 MODE_PLAY (req aLong=[mode, ?]) -> HeroesFormationRule(ListCommonVector) @0x211FD6C:
#   v0.aLong[0]=countTeam, [1]=countMaxHeroInTeam ; v1..v5: luat rieng (heroes/class/faction/village/...)
#   neu aLong.Count < 2 thi client dung mac dinh -> de rong.
MULTI_TEAM_MODES = {}   # mode -> so doi (bo sung khi gap che do 3 doi)
@handler(279)
def h_mode_play(player, a_long, a_string):
    # v1 class / v2 faction / v3 village: aLong=[permission, gia tri...] (Count>=2 moi dung luat server)
    #   permission: 0 = cam cac gia tri liet ke, 1 = CHI cho phep gia tri liet ke, 2 = NORMAL (khong gioi han)
    #   HeroRuleModel.AddRule @0x2110b98: ket qua 0 -> IsBan -> the tuong bi khoa trong doi hinh.
    #   (Neu de rong, client dung mac dinh permission=1 voi danh sach ma co dinh -> khoa het tuong.)
    # v4 heroes: rong -> mac dinh permission 0, danh sach rong (cho phep tat ca). v5: thong tin SP, de rong.
    mode = a_long[0] if a_long else 0
    teams = MULTI_TEAM_MODES.get(mode, 1)
    normal = ([2, 0], [])
    # countMaxHeroInTeam: khung xep tran co 6 o (battle nhan 6 vi tri). Truoc de 5 -> PanelFormation.GetFreeSlot
    # tra -1 khi da co 5 tuong -> toast MSG_FULL_HERO_FORMATION 'Danh sach tuong ra tran da day'.
    return _lcv(([teams, 6], []), normal, normal, normal, ([], []), ([], []))


# Cac service doc danh sach theo vong lap luc khoi tao: tra RONG (chua co du lieu)
for _sid in (253, 448):
    HANDLERS[_sid] = lambda player, a_long, a_string: pb.enc_common_vector()

# 251 ITEM_CONSUMABLE_LIST (PanelInitData @0x2047a20): CommonVector aLong = bo ba [loai, id, so luong]
@handler(251)
def h_item_list(player, a_long, a_string):
    return pb.enc_common_vector(a_long=econ.item_list_longs(player))

# 250 ITEM_EQUIPMENT_LIST (PanelInitData @0x20483c4): aLong = cap [id trang bi, so luong]
@handler(250)
def h_equip_list(player, a_long, a_string):
    return pb.enc_common_vector(a_long=econ.equip_list_longs(player))


def _lcv(*rows):
    """ListCommonVector tu cac hang (along, astring)."""
    vs = []
    for along, astr in rows:
        vs.append(pb.enc_common_vector(a_long=along, a_string=astr))
    return pb.enc_list_common_vector(vs)


# ---- VUOT AI (CAMPAIGN) ----
# 300 CAMPAIGN_STATUS = ListCommonVector (CampaignScene$$ProcessKEvent @0x2299804):
#   v0.aLong[1] = ai hien tai (m_curLevel @+0xd4) -> GetCampaignLevelInfo, LoadListStage(cur, aLong[3])
#   v0.aLong[2], [3] luu @+0xcc/+0xc8 ; aLong[3] = ai dang auto (khac cur -> client goi CampaignAutoLevel)
#   v0.aLong[4] >=1 -> co dong thuong ; aLong[7] = so giay AFK (moc 20s / 1800s -> hinh dong thuong)
#   phai co v1 (aVector[1]) neu khong client bo qua
@handler(300)
def h_campaign_status(player, a_long, a_string):
    c = player['campaign']
    afk = int(time.time()) - c.get('afk_start', int(time.time()))
    row0 = [0, c['cur'], 0, c['auto'], 1, 0, 0, afk, 0, 0]
    return _lcv((row0, []), ([0] * 4, []))


# ---------------- Nhiem vu chinh (db_home_quest, chuoi 422 buoc) ----------------
# 261 SV_QUEST_STATUS (PanelHome2Quest.ProcessKEvent @0x2008460, CampaignScene @0x2298d10):
#   CV aLong = [status(1 dang lam / 2 xong / 0 het), questId, progress, target]
#   CampaignScene.quest = DbManager.GetHomeQuest(questId); null -> SuggestPickHero NullRef -> man Xep tran hong.
# 262 SV_QUEST_GET_REWARD: req [] -> CV aLong = bonus RECEIVED (ParseBonusReceived + PopupShowBonusEffect).
_HQ = None
def home_quests():
    global _HQ
    if _HQ is None:
        rows = json.load(open(os.path.join(gd.TXT, 'db_home_quest'), encoding='utf-8'))
        _HQ = {int(r['id']): r for r in rows}
    return _HQ

def quest_progress(player, q):
    """(progress, target). Loai chua co tinh nang offline (thap, bang...) tinh la xong de chuoi khong ket."""
    t = int(q['quest_type']); data = gd.jlist(q.get('data')) or [1]
    if t == 3:                                   # vuot ai: da qua ai data[0]
        target = int(data[0])
        return min(int(player['campaign']['cur']) - 1, target), target
    if t == 2:                                   # co data[0] tuong dat cap >= data[1]
        need, lv = int(data[0]), int(data[1]) if len(data) > 1 else 1
        have = sum(1 for h in player['heroes'] if int(h.get('level', 1)) >= lv)
        return min(have, need), need
    if t == 4:                                   # cap nguoi choi
        target = int(data[0])
        return min(int(player.get('level', 1)), target), target
    target = int(data[0]) if data else 1
    return target, target

def quest_state(player):
    qid = int(player.setdefault('quest', {}).setdefault('id', 1))
    q = home_quests().get(qid)
    if not q:
        return 0, qid, 0, 0, None
    p, t = quest_progress(player, q)
    return (2 if p >= t else 1), qid, p, t, q

@handler(261)
def h_quest_status(player, a_long, a_string):
    st, qid, p, t, _ = quest_state(player)
    return pb.enc_common_vector(a_long=[st, qid, p, t])

@handler(262)
def h_quest_reward(player, a_long, a_string):
    st, qid, p, t, q = quest_state(player)
    if st != 2:
        return pb.enc_common_vector()
    rec = econ.grant(player, econ.parse_preview(gd.jlist(q.get('bonus'))), new_hero)
    player['quest']['id'] = qid + 1
    save_player(player)
    log(f'     nhiem vu {qid} xong -> sang {qid + 1}')
    push(261, h_quest_status(player, [], []))
    return pb.enc_common_vector(a_long=rec)


def afk_level_row(player):
    """AFK tinh theo ai da qua gan nhat (cur-1)."""
    cur = int(player['campaign']['cur'])
    return campaign_level(max(1, cur - 1)) or campaign_level(1)

# 354 CAMPAIGN_QUICK_BONUS_STATUS (BoxFightAndCollect @0x2295124) -> CampaignQuickRewardModel:
#   v0.aLong = [m_CountMadePurchase, m_TotalPurchase, m_CountdownMonthlyPack, m_NumberFreePurchase]
#   v1.aLong = m_ListGemPurchaseCost   v2.aLong[0] = m_RubyPackCost   v3.aLong = bonus PREVIEW (2 gio AFK)
@handler(354)
def h_campaign_quick_bonus(player, a_long, a_string):
    q = econ.quick_state(player)
    prev = econ.preview_longs(econ.afk_entries(afk_level_row(player), econ.QUICK_SECONDS))
    return _lcv(([q['used'], len(econ.QUICK_COSTS), 0, econ.QUICK_FREE], []),
                (list(econ.QUICK_COSTS), []), ([0], []), (prev, []))

# 352 CAMPAIGN_GET_QUICK_BONUS: CommonVector aLong = bonus RECEIVED (ParseBonusReceived)
@handler(352)
def h_campaign_get_quick_bonus(player, a_long, a_string):
    q = econ.quick_state(player)
    if q['used'] >= len(econ.QUICK_COSTS):
        return pb.enc_common_vector()
    cost = econ.QUICK_COSTS[q['used']] if q['used'] >= econ.QUICK_FREE else 0
    if not econ.can_pay(player, gem=cost):
        return pb.enc_common_vector()
    rec = econ.pay(player, gem=cost) if cost else []
    rec += econ.grant(player, econ.afk_entries(afk_level_row(player), econ.QUICK_SECONDS)
                      + econ.afk_equip_entries(afk_level_row(player), econ.QUICK_SECONDS))
    q['used'] += 1
    save_player(player)
    log(f'     nhan nhanh lan {q["used"]} (ton {cost} KC)')
    return pb.enc_common_vector(a_long=rec)

# 302 CAMPAIGN_COLLECT_AUTO_AWARDS (CampaignScene @0x229977c): ListCommonVector, v0.aLong = bonus RECEIVED
@handler(302)
def h_campaign_collect_afk(player, a_long, a_string):
    secs = econ.afk_seconds(player)
    rec = econ.grant(player, econ.afk_entries(afk_level_row(player), secs)
                     + econ.afk_equip_entries(afk_level_row(player), secs))
    player['campaign']['afk_start'] = int(time.time())
    save_player(player)
    log(f'     nhan thuong AFK {secs}s -> {rec}')
    return _lcv((rec, []))


# 1001 CAMPAIGN_AUTO_FIGHT_STATUS = CommonVector: GetListValue[0..3], GetRange(4,..) -> bonus preview
@handler(1001)
def h_campaign_autofight(player, a_long, a_string):
    return pb.enc_common_vector(a_long=[0, 0, 0, 0], a_string=[])

# ---------------------------------------------------------------- TRAN DAU
import battle as bt

def campaign_level(level_id):
    for r in gd.campaign_levels():
        if str(r.get('id')) == str(level_id):
            return r
    return None

def attacker_cv(player):
    # BattleDataListModel.funReadBattlePlayerInfo: aLong[1]=avatarType [2]=avatarId [3]=level ; aString[0]=ten
    return pb.enc_common_vector(a_long=[player['userId'], 0, 1, player['level']], a_string=[player['name']])


# 304 CAMPAIGN_BATTLE: req aLong = [uid vi tri 0..5, pet] -> PbListBattleResult
@handler(304)
def h_campaign_battle(player, a_long, a_string):
    c = player['campaign']
    lv = campaign_level(c['cur']) or campaign_level(1)
    mids = gd.jlist(lv.get('monster_id'))
    mlvs = gd.jlist(lv.get('monster_level'))
    t1 = bt.team_from_player(player, a_long[:7])     # [6] = pet
    if not t1:   # khong chon tuong -> dung 5 tuong dau
        t1 = bt.team_from_player(player, [h['id'] for h in player['heroes'][:5]])
    t2 = []
    for wave_ids, wave_lv in zip(mids, mlvs):    # hien tai: gop cac wave thanh 1 tran
        t2 += bt.team_from_monsters(wave_ids, wave_lv)
        break
    sim = bt.simulate(t1, t2, seed=int(time.time()))
    win = sim['win']
    bonus = []
    if win == 1:
        # db_vuotai.win_reward = bonus PREVIEW (vd [4,101, 1,3500, 3,1,1,350, 6,1,1] = exp, vang, da exp, trang bi)
        bonus = econ.grant(player, econ.parse_preview(gd.jlist(lv.get('win_reward'))), new_hero)
        c['cur'] = int(c['cur']) + 1
        c['auto'] = c['cur']
        save_player(player)
    log(f'     tran Vuot ai {lv.get("stage")}: doi1={len(t1)} doi2={len(t2)} rounds={sim["rounds"]} thang={win == 1}')
    res = bt.enc_battle_result(t1, t2, sim)
    return bt.enc_list_battle_result([res], win, bonus=bonus, attacker=attacker_cv(player),
                                     defender=pb.enc_common_vector(a_long=[0, 0, 0, 1], a_string=['Quai']),
                                     battle_id=int(time.time()), battle_type=2, battle_mode=1,
                                     atk_power=sum(u.power() for u in t1), def_power=sum(u.power() for u in t2),
                                     star=3 if win == 1 else 0)


# ---------------------------------------------------------------- NANG CAP TUONG
def find_hero(player, uid):
    for h in player['heroes']:
        if int(h['id']) == int(uid):
            return h
    return None

_UPG = None
def upgrade_row(level):
    """db_hero_upgrade: dong 'level'=L = chi phi len cap L (gold, spirit); upgrade_gold/stones = chi phi
    nang bac de vuot cap L-1 (cac moc 31/41/51/61/81/101)."""
    global _UPG
    if _UPG is None:
        _UPG = {int(r['level']): r for r in gd.table('db_hero_upgrade')}
    return _UPG.get(int(level), {})

def level_up_once(player, h):
    """Len 1 cap neu du tai nguyen va chua cham tran cap theo bac. Tra ve list RECEIVED (tru phi) hoac None."""
    lv = int(h.get('level', 1))
    if lv >= econ.hero_level_cap(h):
        return None
    r = upgrade_row(lv + 1)
    gold, spirit = int(gd.num(r.get('gold'), 0)), int(gd.num(r.get('spirit'), 0))
    if not econ.can_pay(player, gold=gold, items={econ.ITEM_SPIRIT: spirit}):
        return None
    h['level'] = lv + 1
    return econ.pay(player, gold=gold, items={econ.ITEM_SPIRIT: spirit})

def merge_received(rec):
    """Gop nhieu doan RECEIVED cung loai (giu tong cuoi, cong don luong thay doi)."""
    out, idx = [], {}
    i = 0
    while i < len(rec):
        t = rec[i]
        if t in (1, 2, 13):
            key, ent = (t,), [t, rec[i + 1], rec[i + 2]]; i += 3
            if key in idx:
                e = out[idx[key]]; e[1] = ent[1]; e[2] += ent[2]; continue
        elif t == 3:
            key, ent = (3, rec[i + 1], rec[i + 2]), list(rec[i:i + 5]); i += 5
            if key in idx:
                e = out[idx[key]]; e[3] = ent[3]; e[4] += ent[4]; continue
        elif t == 6:                                   # trang bi [6, id, tong, them]
            key, ent = (6, rec[i + 1]), list(rec[i:i + 4]); i += 4
            if key in idx:
                e = out[idx[key]]; e[2] = ent[2]; e[3] += ent[3]; continue
        elif t == 7:                                   # bao vat [7, ma, sao, tong, them]
            key, ent = (7, rec[i + 1], rec[i + 2]), list(rec[i:i + 5]); i += 5
            if key in idx:
                e = out[idx[key]]; e[3] = ent[3]; e[4] += ent[4]; continue
        elif t == 5:                                   # tuong moi [5, uid, heroKey] - khong gop
            out.append(list(rec[i:i + 3])); i += 3; continue
        elif t == 4:                                   # exp [4, cap, expTong, expCong] - khong gop
            out.append(list(rec[i:i + 4])); i += 4; continue
        else:
            break
        idx[key] = len(out); out.append(ent)
    return [x for e in out for x in e]

# 470 HERO_UPGRADE_LEVEL_NEW: req [uid, soCap] -> CV aLong = [cap, bac, *RECEIVED..., 4 co thong bao]
#   (PanelHeroInfo @0x1fddae0: GetListValue(0/1) -> UpdateHeroLevel; aLong[2:len-4] -> ParseBonusReceived)
@handler(470)
def h_hero_level_up(player, a_long, a_string):
    h = find_hero(player, a_long[0]) if a_long else None
    if not h:
        return pb.enc_common_vector(a_long=[1, 0, 0, 0, 0, 0])
    n = max(1, int(a_long[1])) if len(a_long) > 1 else 1
    rec = []
    for _ in range(n):
        r = level_up_once(player, h)
        if r is None:
            break
        rec += r
    save_player(player)
    log(f'     tuong {h["id"]} -> cap {h["level"]}')
    return pb.enc_common_vector(a_long=[h['level'], h.get('tier', 0)] + merge_received(rec) + [0, 0, 0, 0])

# 471 HERO_UPGRADE_LEVEL_MAX (Lua HfxPopupHeroUpMax): req [uid, toLevel, toTier, gold, spirit, stone]
# Phan hoi = ListCommonVector (PanelHeroInfo.ProcessKEvent @0x1fdde28): v0 [cap, bac] -> UpdateHeroLevel roi client
# tu goi 207; v1 RECEIVED; v2 4 so (nhu 4 so cuoi cua 470). Tra CV/rong -> ProtoException "Invalid wire-type"
# -> client xu ly lai goi moi khung hinh (ket). Ca khi that bai cung phai tra du 3 vector.
def _lv_max_resp(h, rec=()):
    lv, tier = (int(h['level']), int(h.get('tier', 0))) if h else (1, 0)
    return _lcv(([lv, tier], []), (list(rec), []), ([0, 0, 0, 0], []))

@handler(471)
def h_hero_level_max(player, a_long, a_string):
    h = find_hero(player, a_long[0]) if a_long else None
    if len(a_long) < 6 or not h:
        return _lv_max_resp(h)
    gold, spirit, stone = a_long[3], a_long[4], a_long[5]
    if not econ.can_pay(player, gold=gold, items={econ.ITEM_SPIRIT: spirit, econ.ITEM_PROMO_STONE: stone}):
        log(f'     tuong {h["id"]}: thieu tai nguyen len cap nhanh')
        return _lv_max_resp(h)
    to_tier = max(int(h.get('tier', 0)), min(int(a_long[2]), 6))
    # HfxPopupHeroUpMax.lua bo qua kiem tra len bac o cap dau tien (i == level+1) -> neu cap do la moc len bac
    # (vd 40 -> 41) client dem THIEU 1 bac. Tu suy bac nho nhat du cho cap dich.
    want = min(int(a_long[1]), 100)
    while to_tier < 6 and econ.max_level_by_tier(to_tier) < want:
        to_tier += 1
    to_level = max(int(h.get('level', 1)),
                   min(int(a_long[1]), econ.hero_level_cap(dict(h, tier=to_tier))))
    rec = econ.pay(player, gold=gold, items={econ.ITEM_SPIRIT: spirit, econ.ITEM_PROMO_STONE: stone})
    h['level'], h['tier'] = to_level, to_tier
    save_player(player)
    log(f'     tuong {h["id"]} -> cap {h["level"]} bac {h["tier"]}')
    return _lv_max_resp(h, rec)

def tier_cost(h):
    # PopupHeroUpTier.LoadUpgradeInfo @0x1fe68d8: GetLevelUpgradeRequirement(m_Level + 1) -> upgrade_gold/stones
    r = upgrade_row(int(h.get('level', 1)) + 1)
    return int(gd.num(r.get('upgrade_gold'), 0)), int(gd.num(r.get('upgrade_stones'), 0))

# 205 HERO_UPGRADE_TIER (nang pham): req [uid]. Client gui roi tu hien PopupHeroUpTierResult; PanelHeroLevelUp
# chi reset nut. Model tuong chi doi khi nhan 207 (NetworkController -> PlayerInventory.UpdateHeroData)
# -> tra RECEIVED (tru vang/da) + day kem 207 voi tuong moi.
@handler(205)
def h_hero_tier_up(player, a_long, a_string):
    h = find_hero(player, a_long[0]) if a_long else None
    if not h:
        return pb.enc_common_vector()
    tier, lv = int(h.get('tier', 0)), int(h.get('level', 1))
    if tier >= 6 or lv < econ.max_level_by_tier(tier):
        log(f'     tuong {h["id"]} chua du cap de nang pham (cap {lv}, bac {tier})')
        push(207, pb.enc_list_hero([h], player))
        return pb.enc_common_vector()
    gold, stones = tier_cost(h)
    if not econ.can_pay(player, gold=gold, items={econ.ITEM_PROMO_STONE: stones}):
        log(f'     tuong {h["id"]} thieu tai nguyen nang pham ({gold} vang, {stones} da)')
        push(207, pb.enc_list_hero([h], player))
        return pb.enc_common_vector()
    rec = econ.pay(player, gold=gold, items={econ.ITEM_PROMO_STONE: stones})
    h['tier'] = tier + 1
    save_player(player)
    log(f'     tuong {h["id"]} len bac {h["tier"]} (-{gold} vang, -{stones} da)')
    push(207, pb.enc_list_hero([h], player))
    return pb.enc_common_vector(a_long=rec)

# 239 HERO_PREVIEW_UPGRADE_TIER: req [uid] -> CV aLong = [atkMoi, giapMoi, mauMoi] (PopupHeroUpTier @0x1fe7724)
@handler(239)
def h_hero_tier_preview(player, a_long, a_string):
    h = find_hero(player, a_long[0]) if a_long else None
    if not h:
        return pb.enc_common_vector(a_long=[0, 0, 0])
    st = bt.stats_for(h['heroId'], h.get('level', 1), h.get('star', 1), 1.0 + 0.1 * (int(h.get('tier', 0)) + 1))
    return pb.enc_common_vector(a_long=[int(st['atk']), int(st['armor']), int(st['hp'])])

# 207 HERO_UPDATE_INFO: req aLong = danh sach uid -> PbListHero
@handler(207)
def h_hero_update_info(player, a_long, a_string):
    want = {int(x) for x in a_long}
    hs = [h for h in player['heroes'] if not want or int(h['id']) in want]
    return pb.enc_list_hero(hs, player)


# ---------------- Trieu hoi tuong (SummonScrollScene.ProcessKEvent @0x20d29c0) ----------------
# 211 SUMMON_PERFORM req [summonType] (DataSender.SummonHero @0x208dfb8):
#   1 thuong mien phi, 2 thuong 1 cuon (item 14), 3 thuong 10 cuon,
#   4 cao cap mien phi, 5 cao cap x1 (cuon 15 hoac KC), 6 cao cap x10; 9/10 tinh ban (chua ho tro)
#   -> CV aLong = bonus RECEIVED ([5,uid,heroKey] moi tuong + phi am).
# 210 SUMMON_STATUS -> LCV:
#   v0 = [cdThuong, cdCaoCap, kc1, kc10, -, -, -, -, -, diemBaoHiem, diemHienTai, daNhan1, daNhan2, daNhan3]
#   v1 = 3 moc diem;  v2..v4 = PREVIEW thuong cua tung moc
# 814 SUMMON_POINT_GET_BONUS req [indexPoint] -> RECEIVED. Ti le: db_summon_rate (normal / elite).
SUMMON_FREE_CD = {1: 8 * 3600, 4: 24 * 3600}
SUMMON_GEM_1, SUMMON_GEM_10 = 300, 2700
SUMMON_POINT_MARKS = [10, 30, 50]
SUMMON_POINT_REWARDS = [[2, 300], [3, 1, 15, 10], [2, 1000]]
_RATES = None
def summon_rates(kind):
    global _RATES
    if _RATES is None:
        _RATES = {}
        for r in json.load(open(os.path.join(gd.TXT, 'db_summon_rate'), encoding='utf-8')):
            _RATES.setdefault(r['summon_type'], []).append(
                (int(r['hero_id']), float(str(r['percent']).rstrip('%') or 0)))
    return _RATES.get(kind, [])

def roll_hero(kind):
    import random
    pool = summon_rates(kind)
    ids, w = zip(*pool)
    return random.choices(ids, weights=w, k=1)[0]

def summon_state(player):
    s = player.setdefault('summon', {})
    s.setdefault('free_at', {}); s.setdefault('points', 0); s.setdefault('claimed', [0, 0, 0])
    return s

def summon_cd(s, t):
    return max(0, int(s['free_at'].get(str(t), 0)) - int(time.time()))

@handler(210)
def h_summon_status(player, a_long, a_string):
    s = summon_state(player)
    v0 = [summon_cd(s, 1), summon_cd(s, 4), SUMMON_GEM_1, SUMMON_GEM_10, 0, 0, 0, 0, 0,
          SUMMON_POINT_MARKS[-1], s['points']] + list(s['claimed'])
    vecs = [(v0, []), (list(SUMMON_POINT_MARKS), [])] + [(list(r), []) for r in SUMMON_POINT_REWARDS]
    return _lcv(*vecs)

@handler(211)
def h_summon_perform(player, a_long, a_string):
    t = int(a_long[0]) if a_long else 0
    s = summon_state(player)
    kind = 'normal' if t in (1, 2, 3) else 'elite' if t in (4, 5, 6) else None
    if not kind:
        log(f'     trieu hoi loai {t} chua ho tro')
        return pb.enc_common_vector()
    n = 10 if t in (3, 6) else 1
    rec = []
    if t in SUMMON_FREE_CD:
        if summon_cd(s, t) > 0:
            return pb.enc_common_vector()
        s['free_at'][str(t)] = int(time.time()) + SUMMON_FREE_CD[t]
    elif kind == 'normal':
        if not econ.can_pay(player, items={14: n}):
            return pb.enc_common_vector()
        rec += econ.pay(player, items={14: n})
    else:
        if econ.can_pay(player, items={15: n}):
            rec += econ.pay(player, items={15: n})
        else:
            gem = SUMMON_GEM_10 if n == 10 else SUMMON_GEM_1
            if not econ.can_pay(player, gem=gem):
                return pb.enc_common_vector()
            rec += econ.pay(player, gem=gem)
    ids = [roll_hero(kind) for _ in range(n)]
    rec += econ.grant(player, [(econ.HERO, hid) for hid in ids], new_hero)
    if kind == 'elite':
        s['points'] += n
    save_player(player)
    log(f'     trieu hoi loai {t}: {ids}')
    push(210, h_summon_status(player, [], []))
    return pb.enc_common_vector(a_long=rec)

@handler(814)
def h_summon_point_bonus(player, a_long, a_string):
    s = summon_state(player)
    i = int(a_long[0]) if a_long else 1
    i = i - 1 if 1 <= i <= 3 else i
    if not (0 <= i < 3) or s['claimed'][i] or s['points'] < SUMMON_POINT_MARKS[i]:
        return pb.enc_common_vector()
    s['claimed'][i] = 1
    rec = econ.grant(player, econ.parse_preview(SUMMON_POINT_REWARDS[i]), new_hero)
    if all(s['claimed']):                       # het 3 moc -> vong moi
        s['points'] -= SUMMON_POINT_MARKS[-1]; s['claimed'] = [0, 0, 0]
    save_player(player)
    push(210, h_summon_status(player, [], []))
    return pb.enc_common_vector(a_long=rec)


LAST_RAW = b''

# Dich vu da kiem chung KHONG doi save (chay tren ban sao, so sanh truoc/sau) -> khong ghi file sau khi xu ly.
# Can thiet vi client co the ban hang tram request 750 (hotfix Quy Hoa An) -> ghi file moi lan rat cham.
# CHU Y: nhieu *_STATUS khac (210, 216, 219, 319, 327, 328, 344, 354, 1220, 1720, 1724) CO doi save -> khong dua vao.
READ_ONLY = {200, 207, 236, 239, 250, 251, 253, 261, 300, 307, 309, 360, 448, 750, 850, 852, 900, 1001, 1040,
             1043, 1044, 1114, 1126, 1207, 264, 267, 473, 15, 996, 13, 1218, 1223, 1717, 1734, 1735, 1739, 1740, 1900}

def dispatch_action(player, aid, data):
    """Giai ma 1 PbAction request -> tra ve data bytes cho PbAction response."""
    global LAST_RAW
    LAST_RAW = data              # request dang ListCommonVector (vd 278) -> handler tu doc
    a_long, a_string = [], []
    try:
        for fn, wt, v in pb.parse_fields(data):
            if fn == 1 and wt == 0: a_long.append(pb._signed(v))
            elif fn == 2 and wt == 2:
                try: a_string.append(v.decode('utf-8'))
                except UnicodeDecodeError: a_string.append(v.hex())
    except Exception:
        pass
    h = HANDLERS.get(aid)
    tag = svc_name(aid)
    if h:
        log(f'  -> service {aid} [{tag}] aLong={a_long} aString={a_string}  (CO handler)')
        try:
            res = h(player, a_long, a_string) or pb.enc_common_vector()
        except Exception as e:
            log(f'  !! handler {aid} loi: {e}')
            return pb.enc_common_vector()
        try:                                   # dem tien do nhiem vu ngay/tuan/thanh tuu
            sys.modules['quests'].on_action(player, aid, a_long, res)
            if aid not in READ_ONLY:           # dich vu chi doc (da kiem chung) -> khong ghi file
                save_player(player)
        except Exception as e:
            log(f'  !! dem nhiem vu loi: {e}')
        return res
    else:
        data, desc = generic_response(aid)
        log(f'  -> service {aid} [{tag}] aLong={a_long} aString={[s[:60] for s in a_string]}  (GENERIC {desc})')
        return data



# 264/267 Trang bi dac biet (EpicEquipment) - CHUA lam he nay. PanelHeroInfo.ParseDataEpicEquip doc v0[0..11]
# + v1..v8; neu chi co DUNG 1 vector va v0[0]==0 -> "chua mo khoa", khong doc them. Phan hoi chung (vector rong)
# -> ArgumentOutOfRange moi khung hinh. Tra trang thai khoa cho an toan.
@handler(267)
def h_epic_info(player, a_long, a_string):
    return _lcv(([0], []))

# 12 CLIENT_SET_CACHE [key, value] / 13 CLIENT_GET_CACHE [key] -> CV aString [value]
# (Home2Scene.ProcessKEvent case 13: aString[0] -> int.Parse -> CheckTutUnlockIfHas). Truoc day khong luu ->
# moi lan dang nhap client tuong tai khoan moi (trang thai mo khoa huong dan ve 0).
@handler(12)
def h_client_set_cache(player, a_long, a_string):
    if len(a_string) >= 2:
        player.setdefault('client_cache', {})[a_string[0]] = a_string[1]
    return pb.enc_common_vector()

@handler(13)
def h_client_get_cache(player, a_long, a_string):
    v = (player.get('client_cache') or {}).get(a_string[0]) if a_string else None
    return pb.enc_common_vector(a_string=[v] if v is not None else [])

# 996 SPECIAL_ACTIVITIES_STATUS (Khu vuc dac biet, SAPanelHome.lua): vector thu i -> nut con thu i cua TfButton:
# [id, status (1 mo / 0 dong), countdown]. id quyet dinh scene khi bam. Phan hoi chung chi co 1 vector [0,0,0] ->
# cac nut con lai giu "Coming soon" -> khong vao duoc Hoi tho khoi nguyen (origin.py). Thu tu nut = thu tu tren man
# hinh (hang ngang): 1 Cau ca, 2 Khieu chien tru cot, 6 Hoi tho khoi nguyen, 8 Thu thach kiem si,
# 5 Thong thao tuong, 3 Boss server, 7 Tieu diet quy vuong, 4 Mini game. Chi mo he da lam.
SPECIAL_ORDER = [1, 2, 6, 8, 5, 3, 7, 4]
SPECIAL_OPEN = {6, 1}            # 1 Cau ca (fishing.py)

@handler(996)
def h_special_status(player, a_long, a_string):
    return _lcv(*[([i, 1 if i in SPECIAL_OPEN else 0, 30 * 86400 if i in SPECIAL_OPEN else 0], [])
                  for i in SPECIAL_ORDER])

# 15 (HfxSetGraphicQuality.SERVICE_GET_DEFAULT_GRAPHIC): Lua doc aLong[0] = muc do hoa 0..5. Phan hoi chung
# khong co phan tu -> LuaException o man chinh. Tra -1 = giu cai dat cua may.
@handler(15)
def h_default_graphic(player, a_long, a_string):
    return pb.enc_common_vector(a_long=[-1])

# 473 HERO_EFFECT_SKIN_STATUS: HESHeroEffectSkinData.pareHeroSkinList doc bo ba [skinId, star, usedStar].
# Phan hoi chung (5 so) -> doc lech chi so -> LuaException. Chua lam nang sao trang phuc -> danh sach rong.
@handler(473)
def h_skin_effect_status(player, a_long, a_string):
    out = []
    for sid, st in (player.get('skin_star') or {}).items():
        out += [int(sid), int(st[0]), int(st[1])]
    return pb.enc_common_vector(a_long=out)

# 472 HERO_SELECT_SKIN [uidTuong, maSkin]: PanelHeroInfo.ProcessKEvent chi goi ReloadHeroInfo (-> 207), khong doc
# phan hoi. Skin dang mac = PbHero.skin (truong 13 -> HeroModel.m_SkinIdActive) lay tu h['skinUse'].
@handler(472)
def h_select_skin(player, a_long, a_string):
    if len(a_long) >= 2:
        h = find_hero(player, int(a_long[0]))
        if h:
            h['skinUse'] = int(a_long[1])
            save_player(player)
            log(f'     skin: tuong {h["id"]} -> {h["skinUse"]}')
    return pb.enc_common_vector(a_long=list(a_long[:2]))

@handler(264)
def h_epic_unlock(player, a_long, a_string):
    return _lcv(([0], []))


# ---- Tinh nang tach module rieng (tu dang ky handler; server nap lai tung module khi file doi) ----
import shop, mail, events, quests, tower, arena, lucky, fusion, bloodspell, demonseal, germa, eskill, talent, equip, breath, origin, gem, artifact, hstone
shop.register(sys.modules[__name__])
mail.register(sys.modules[__name__])
quests.register(sys.modules[__name__])
tower.register(sys.modules[__name__])
arena.register(sys.modules[__name__])
lucky.register(sys.modules[__name__])
fusion.register(sys.modules[__name__])
bloodspell.register(sys.modules[__name__])
demonseal.register(sys.modules[__name__])
germa.register(sys.modules[__name__])
eskill.register(sys.modules[__name__])
talent.register(sys.modules[__name__])
equip.register(sys.modules[__name__])
hstone.register(sys.modules[__name__])
artifact.register(sys.modules[__name__])
gem.register(sys.modules[__name__])
origin.register(sys.modules[__name__])
breath.register(sys.modules[__name__])
import badge
badge.register(sys.modules[__name__])
import itemuse
itemuse.register(sys.modules[__name__])
import skinstar
skinstar.register(sys.modules[__name__])
import kiemsi
kiemsi.register(sys.modules[__name__])
import baovat
baovat.register(sys.modules[__name__])
import pet
pet.register(sys.modules[__name__])
import fishing
fishing.register(sys.modules[__name__])
