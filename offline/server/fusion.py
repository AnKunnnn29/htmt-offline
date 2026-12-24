# -*- coding: utf-8 -*-
"""fusion.py - Nang sao tuong: Ghep/Dot pha (4->5*, 5->6*) va Thuc tinh (6->15*).
Client 4.0.2 toi da 15*: HeroStars.SetStar kep ve 15 (10* + 5 sao 'e1..e5' = 5 sao co canh),
PanelHeroEnable.SetHeroModel hien hop 'max sao' khi sao > 14, GetMaxLevelByStar(>=15) = 330.

Moi muc sao co 'key' tuong rieng: 4*/5*/6* va 10* la cac id khac nhau trong db_heroes (cung avatar + he);
7..9* va 11..14* chi tang truong star cua tuong.

230 HERO_FUSE (FusingStage.ButtonFuseClick -> DataSender.HeroFuse @0x2097108)
    req aLong = uid tat ca tuong trong cac o (o 0 = tuong chinh)
    -> CV RECEIVED [5, uidMoi, keyMoi] (PanelFusing.ProcessKEvent @0x1f5e264: client TU XOA cac tuong nguyen lieu,
       ParseBonusReceived them tuong moi). Cong thuc: db_hero_fusion (hero_id dich; material_hero1 = key tuong chinh;
       material_hero2..4 / number_require2..4; material 0 = tuong cung he cung sao).
206 HERO_AWAKEN (PanelHeroAwaken.ButtonAwakenClick -> DataSender.HeroAwaken @0x2090824)
    req aLong = [uid tuong, *uid nguyen lieu]
    -> CV RECEIVED (tru Da cuong hoa). PanelHeroInfo.ProcessKEvent: client xoa nguyen lieu (PanelHeroAwaken /
       PanelHeroEnable neu sao > 9) roi goi 207 HERO_UPDATE_INFO -> PopupHeroAwakenResult khi sao doi.
    Nguyen lieu theo db_awaken_hero.mAwaken[saoHIENTAI] (key '6' = dieu kien 6->7; 7..10* cai cung trong
    HeroAwakenData.ctor trung voi json, 11..15* do HfxUpStarMaterial.lua nap tu json: mAwaken['10'] cho 11*);
    Da cuong hoa = awakenPromotionStone[saoMoi - 7]. Len 10*: doi key sang tuong 10* cung avatar.
"""
import json, os
import econ, gamedata as gd
import pbwire as pb

MAX_STAR = 15


def _awaken_cfg():
    for p in sorted(gd._variants('db_awaken_hero'), key=lambda p: -os.path.getsize(p)):
        try:
            return json.loads(open(p, 'rb').read().decode('utf-8-sig'))
        except Exception:
            continue
    return {}

def _hero(key):
    return gd.heroes().get(str(key), {})

def key_for_star(key, star):
    """Key tuong cung nhan vat (cung avatar + he) o muc sao `star` (4/5/6/10). Uu tien ban da phat hanh."""
    h = _hero(key)
    cands = [x for x in gd.table('db_heroes')
             if x.get('avatar') == h.get('avatar') and x.get('type') == h.get('type')
             and str(x.get('star')) == str(star)]
    # Chi lay ban da phat hanh: cac dang 10* release=0 la du lieu gia (no = 1) -> client dung the den / ket doi hinh.
    cands = [x for x in cands if str(x.get('release', '1')) not in ('0', '')]
    cands.sort(key=lambda x: int(x['id']))
    return int(cands[0]['id']) if cands else 0

def fusion_target(primary_key):
    for r in gd.table('db_hero_fusion'):
        if str(r.get('material_hero1')) == str(primary_key):
            return int(r['hero_id']), r
    return 0, None

def fusion_need(row):
    return sum(int(gd.num(row.get('number_require%d' % i), 0)) for i in range(1, 5))


def _take(player, uids):
    """Lay cac tuong theo uid (bo trung, chi lay tuong cua nguoi choi)."""
    byid = {int(h['id']): h for h in player['heroes']}
    out, seen = [], set()
    for u in uids:
        u = int(u)
        if u in byid and u not in seen:
            seen.add(u); out.append(byid[u])
    return out

def _remove(player, heroes):
    ids = {int(h['id']) for h in heroes}
    player['heroes'] = [h for h in player['heroes'] if int(h['id']) not in ids]


# ------------------------------------------------------------------ handler
def h_fuse(g, player, a, s):
    mats = _take(player, a)
    if not mats:
        g.log('     ghep: khong co tuong hop le')
        return pb.enc_common_vector()
    primary = mats[0]
    target, row = fusion_target(primary['heroId'])
    if not target and int(primary.get('star', 0)) in (4, 5):
        target = key_for_star(primary['heroId'], int(primary['star']) + 1)
    if not target:
        g.log(f'     ghep: khong co cong thuc cho key {primary["heroId"]}')
        return pb.enc_common_vector()
    need = fusion_need(row) if row else len(mats)
    if len(mats) != need:
        g.log(f'     ghep: so nguyen lieu {len(mats)} khac cong thuc {need} (van ghep)')
    _remove(player, mats)
    star = int(gd.num(_hero(target).get('star'), int(primary.get('star', 5)) + 1))
    h = g.new_hero(player, target, level=int(primary.get('level', 1)), star=star)
    h['tier'] = int(primary.get('tier', 0))
    player['heroes'].append(h)
    g.save_player(player)
    g.log(f'     ghep: {primary["heroId"]}({primary.get("star")}*) + {len(mats) - 1} nguyen lieu -> '
          f'{target} ({_hero(target).get("name")} {star}*), uid {h["id"]}')
    g.push(207, pb.enc_list_hero([h], player))
    return pb.enc_common_vector(a_long=[econ.HERO, h['id'], target])

def h_awaken(g, player, a, s):
    if not a:
        return pb.enc_common_vector()
    hero = _take(player, a[:1])
    if not hero:
        return pb.enc_common_vector()
    hero = hero[0]
    star = int(hero.get('star', 1))
    to = star + 1
    cfg = _awaken_cfg()
    cond = (cfg.get('mAwaken') or {}).get(str(star))
    if star < 6 or to > MAX_STAR or not cond or (to == 10 and not key_for_star(hero['heroId'], 10)):
        g.log(f'     thuc tinh: {hero["heroId"]} {star}* khong len tiep duoc')
        return pb.enc_common_vector()
    mats = [m for m in _take(player, a[1:]) if int(m['id']) != int(hero['id'])]
    need = sum(int(v) for v in cond.values())
    if len(mats) != need:
        g.log(f'     thuc tinh: so nguyen lieu {len(mats)} khac yeu cau {need} {cond} (van thuc hien)')
    stones = cfg.get('awakenPromotionStone') or []
    cost = int(stones[to - 7]) if 0 <= to - 7 < len(stones) else 0
    if not econ.can_pay(player, items={econ.ITEM_PROMO_STONE: cost}):
        g.log(f'     thuc tinh: thieu Da cuong hoa ({econ.count(player, econ.ITEM_PROMO_STONE)}/{cost})')
        return pb.enc_common_vector()
    rec = econ.pay(player, items={econ.ITEM_PROMO_STONE: cost}) if cost else []
    _remove(player, mats)
    old_key = hero['heroId']
    if to == 10:
        k10 = key_for_star(old_key, 10)
        if k10:
            hero['heroId'] = k10
    hero['star'] = to
    hero.pop('maxLevel', None)
    g.save_player(player)
    g.log(f'     thuc tinh: {old_key} {star}* -> {hero["heroId"]} {to}* (-{cost} da, -{len(mats)} tuong)')
    return pb.enc_common_vector(a_long=rec)


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    g.HANDLERS[230] = m('h_fuse')
    g.HANDLERS[206] = m('h_awaken')
