# -*- coding: utf-8 -*-
"""quests.py - Nhiem vu ngay / tuan / thanh tuu (QuestScene).

Service (DataSender, QuestScene.ProcessKEvent, PanelHomeQuest*.SetData):
  852 QUEST_ALL_STATUS        req []  -> CV aLong = [giay toi reset ngay, giay toi reset tuan]
  307 QUEST_DAY_STATUS        req []  -> LCV (xem _lcv_with_points)
  308 QUEST_DAY_RECEIVE       req [questId] (0 = nhan cac moc diem) -> CV aLong = RECEIVED, client goi lai 307
  850 QUEST_WEEKLY_STATUS / 851 QUEST_WEEKLY_RECEIVE  : giong ngay
  309 QUEST_ACHIEVEMENT_STATUS / 310 ..._RECEIVE       : LCV chi co danh sach nhiem vu
LCV ngay/tuan:
  v0 = [diem hien tai, diem toi da]
  v1..vk = moc diem [trangThai, diemCan, *PREVIEW qua]         (dung khi gap vector aLong rong)
  vector rong (ngan cach)
  con lai = nhiem vu [id, trangThai, diTo(DropPositionTypeNew), tienDo, mucTieu, *PREVIEW qua], aString[0] = ten
Trang thai (QuestPointStatus): 0 chua xong, 1 xong chua nhan, 2 da nhan.
Client khong co bang nhiem vu ngay -> danh sach, muc tieu, qua do server tu dat (o day).
Tien do dem trong game.dispatch_action qua on_action() + track() goi tu events.
"""
import datetime, time
import econ
import pbwire as pb

POINT_ITEM = 47          # "Diem soi noi" - chi de hien thi tren qua, server cong vao diem nhiem vu

# Di toi (DropPositionTypeNew)
HOME, HERO_LIST, SHOP, SUMMON, CAMPAIGN, EVENT = 0, 3, 6, 10, 13, 0

# (id, khoa dem, muc tieu, ten, di toi, qua PREVIEW, diem)
DAILY = [
    (1, 'login', 1, 'Đăng nhập trò chơi', HOME, [1, 20000], 20),
    (2, 'battle', 3, 'Vượt ải 3 lần', CAMPAIGN, [1, 30000, 3, 1, 1, 300], 20),
    (3, 'afk', 2, 'Nhận thưởng treo máy 2 lần', CAMPAIGN, [1, 20000], 10),
    (4, 'quick_afk', 1, 'Treo máy nhanh 1 lần', CAMPAIGN, [2, 20], 10),
    (5, 'summon', 3, 'Triệu hồi tướng 3 lần', SUMMON, [3, 1, 14, 1], 20),
    (6, 'levelup', 3, 'Nâng cấp tướng 3 lần', HERO_LIST, [3, 1, 1, 500], 10),
    (7, 'shop', 1, 'Mua hàng ở Cửa hàng 1 lần', SHOP, [1, 20000], 10),
    (8, 'checkin', 1, 'Điểm danh hằng ngày', EVENT, [2, 30], 10),
]
DAILY_CHESTS = [(20, [1, 50000]), (40, [3, 1, 14, 2]), (60, [2, 100]), (80, [3, 1, 2, 50]),
                (100, [3, 1, 15, 1])]

WEEKLY = [
    (101, 'login', 5, 'Đăng nhập 5 ngày trong tuần', HOME, [2, 100], 20),
    (102, 'battle', 30, 'Vượt ải 30 lần', CAMPAIGN, [1, 200000], 20),
    (103, 'summon', 30, 'Triệu hồi tướng 30 lần', SUMMON, [3, 1, 15, 2], 20),
    (104, 'levelup', 30, 'Nâng cấp tướng 30 lần', HERO_LIST, [3, 1, 2, 100], 20),
    (105, 'daily_done', 30, 'Hoàn thành 30 nhiệm vụ ngày', HOME, [2, 200], 20),
]
WEEKLY_CHESTS = [(20, [1, 200000]), (40, [3, 1, 14, 5]), (60, [2, 300]), (80, [3, 1, 15, 2]),
                 (100, [3, 1, 15, 5, 2, 500])]

# Thanh tuu: chuoi bac tang dan; hien bac dau tien chua nhan. id = chuoi*100 + bac
ACHIEVE = [
    (1, 'level', 'Đạt cấp người chơi {n}', HOME, [5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]),
    (2, 'heroes', 'Sở hữu {n} tướng', SUMMON, [5, 10, 20, 30, 50, 80, 100, 150]),
    (3, 'stage', 'Vượt qua ải thứ {n}', CAMPAIGN, [10, 30, 50, 100, 200, 300, 500, 1000, 2000, 3000]),
    (4, 'summon', 'Triệu hồi tổng cộng {n} lần', SUMMON, [10, 50, 100, 300, 500, 1000, 2000]),
    (5, 'levelup', 'Nâng cấp tướng tổng cộng {n} lần', HERO_LIST, [10, 50, 100, 300, 1000, 3000]),
]
def achieve_reward(tier):            # tier: 1..
    return [2, 50 * tier, 1, 50000 * tier] if tier % 3 else [3, 1, 15, tier // 3, 2, 50 * tier]


# ------------------------------------------------------------------ trang thai
def _day():
    return datetime.date.today().toordinal()

def _week():
    y, w, _ = datetime.date.today().isocalendar()
    return y * 100 + w

def _secs_to_midnight():
    now = datetime.datetime.now()
    return int((datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time()) - now)
               .total_seconds())

def _secs_to_week_end():
    now = datetime.datetime.now()
    monday = now.date() + datetime.timedelta(days=7 - now.weekday())
    return int((datetime.datetime.combine(monday, datetime.time()) - now).total_seconds())

def _state(player):
    q = player.setdefault('quests', {})
    if q.get('day') != _day():
        q.update({'day': _day(), 'd': {}, 'd_got': [], 'd_pts': 0, 'd_chest': []})
    if q.get('week') != _week():
        q.update({'week': _week(), 'w': {}, 'w_got': [], 'w_pts': 0, 'w_chest': [], 'w_login': []})
    q.setdefault('total', {}); q.setdefault('ach', {})
    return q

def track(player, key, n=1):
    """Cong tien do cho khoa `key` (ngay, tuan, tong)."""
    q = _state(player)
    if key == 'login':
        if q['d'].get('login'):
            return
        q['d']['login'] = 1
        if _day() not in q['w_login']:
            q['w_login'].append(_day())
        q['w']['login'] = len(q['w_login'])
        return
    for k in ('d', 'w', 'total'):
        q[k][key] = int(q[k].get(key, 0)) + n

def _progress(player, q, key, scope):
    if key == 'level':
        return int(player.get('level', 1))
    if key == 'heroes':
        return len(player.get('heroes', []))
    if key == 'stage':
        return max(0, int(player.get('campaign', {}).get('cur', 1)) - 1)
    return int(q[scope].get(key, 0))


# ------------------------------------------------------------------ danh sach
def _status(done, got):
    return 2 if got else (1 if done else 0)

def _quest_rows(player, q, quests, scope, got):
    rows = []
    for qid, key, target, title, goto, reward, pts in quests:
        cur = min(_progress(player, q, key, scope), target)
        prev = list(reward) + [3, 1, POINT_ITEM, pts]
        rows.append(([qid, _status(cur >= target, qid in got), goto, cur, target] + prev, [title]))
    return rows

def _lcv_with_points(g, player, scope):
    q = _state(player)
    quests, chests = (DAILY, DAILY_CHESTS) if scope == 'd' else (WEEKLY, WEEKLY_CHESTS)
    pts, opened = q[scope + '_pts'], q[scope + '_chest']
    rows = [([pts, chests[-1][0]], [])]
    for i, (need, r) in enumerate(chests):
        rows.append(([_status(pts >= need, i in opened), need] + list(r), []))
    rows.append(([], []))                                    # ngan cach
    rows += _quest_rows(player, q, quests, scope, q[scope + '_got'])
    g.save_player(player)
    return g._lcv(*rows)

def _achieve_rows(player, q):
    rows = []
    for cid, key, title, goto, tiers in ACHIEVE:
        t = int(q['ach'].get(str(cid), 0))                   # so bac da nhan
        if t >= len(tiers):
            need, t_show, got = tiers[-1], len(tiers), True
        else:
            need, t_show, got = tiers[t], t + 1, False
        cur = min(_progress(player, q, key, 'total'), need)
        rows.append(([cid * 100 + t_show, _status(cur >= need, got), goto, cur, need]
                     + achieve_reward(t_show), [title.format(n=need)]))
    return rows


# ------------------------------------------------------------------ nhan thuong
def _grant(g, player, preview):
    return econ.grant(player, econ.parse_preview(preview), g.new_hero)

def _receive(g, player, scope, qid):
    q = _state(player)
    quests, chests = (DAILY, DAILY_CHESTS) if scope == 'd' else (WEEKLY, WEEKLY_CHESTS)
    rec = []
    if qid == 0:                                             # mo cac ruong diem du dieu kien
        for i, (need, r) in enumerate(chests):
            if q[scope + '_pts'] >= need and i not in q[scope + '_chest']:
                q[scope + '_chest'].append(i)
                rec += _grant(g, player, r)
    else:
        x = next((x for x in quests if x[0] == qid), None)
        if x and qid not in q[scope + '_got'] and _progress(player, q, x[1], scope) >= x[2]:
            q[scope + '_got'].append(qid)
            q[scope + '_pts'] += x[6]
            rec += _grant(g, player, x[5])
            if scope == 'd':
                for k in ('w', 'total'):
                    q[k]['daily_done'] = int(q[k].get('daily_done', 0)) + 1
    g.save_player(player)
    g.log(f'     nhiem vu {scope} nhan {qid}: {rec}')
    return pb.enc_common_vector(a_long=rec)

def _receive_achieve(g, player, qid):
    q = _state(player)
    cid, tier = divmod(int(qid), 100)
    a = next((x for x in ACHIEVE if x[0] == cid), None)
    t = int(q['ach'].get(str(cid), 0))
    rec = []
    if a and tier == t + 1 and t < len(a[4]) and _progress(player, q, a[1], 'total') >= a[4][t]:
        q['ach'][str(cid)] = t + 1
        rec = _grant(g, player, achieve_reward(tier))
    g.save_player(player)
    g.log(f'     thanh tuu nhan {qid}: {rec}')
    return pb.enc_common_vector(a_long=rec)


# ------------------------------------------------------------------ handler
def h_all(g, player, a, s):
    _state(player)
    return pb.enc_common_vector(a_long=[_secs_to_midnight(), _secs_to_week_end()])

def h_day(g, player, a, s):
    return _lcv_with_points(g, player, 'd')

def h_day_recv(g, player, a, s):
    return _receive(g, player, 'd', int(a[0]) if a else 0)

def h_week(g, player, a, s):
    return _lcv_with_points(g, player, 'w')

def h_week_recv(g, player, a, s):
    return _receive(g, player, 'w', int(a[0]) if a else 0)

def h_ach(g, player, a, s):
    rows = _achieve_rows(player, _state(player))
    g.save_player(player)
    return g._lcv(*rows)

def h_ach_recv(g, player, a, s):
    return _receive_achieve(g, player, int(a[0]) if a else 0)


# Dem tien do theo service vua xu ly thanh cong (goi tu game.dispatch_action)
def on_action(player, aid, a_long, result):
    if not result:
        return
    if aid == 100:
        track(player, 'login')
    elif aid == 304:
        track(player, 'battle')
    elif aid == 302:
        track(player, 'afk')
    elif aid == 352:
        track(player, 'quick_afk')
    elif aid == 211:
        t = int(a_long[0]) if a_long else 0
        track(player, 'summon', 10 if t in (3, 6) else 1)
    elif aid in (470, 471):
        track(player, 'levelup')
    elif aid == 121:
        track(player, 'shop')


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    for sid, name in ((852, 'h_all'), (307, 'h_day'), (308, 'h_day_recv'), (850, 'h_week'),
                      (851, 'h_week_recv'), (309, 'h_ach'), (310, 'h_ach_recv')):
        g.HANDLERS[sid] = m(name)
