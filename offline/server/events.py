# -*- coding: utf-8 -*-
"""events.py - Khung Su kien (API HTTP/JSON rieng, khong qua protobuf).

Cach client goi (doc tu libil2cpp.so, xem offline/re/ildis.py):
  * Dang nhap (LoginScene.ProcessLoginAccount): JSON tra ve
        apiEventRoot    -> HttpEventLoader.URL_BASE va GameContext.m_UrlBase (goc, ghep truoc url su kien)
        apiEventListUrl -> HttpEventLoader.URL_EVENT_LIST (URL day du, thay {serverId} {userId} {type})
  * DataSender.RequestEvent(service, url) = HTTP GET; than response (JSON UTF-8) ve ProcessKEvent(service):
        8000 danh sach  {eventList:[{id, template, name, image, timeRemain, urlNext, group, notice}]}
        8001 chi tiet   URL_BASE + urlNext   (thay {userId} {eventId} {serverId})
        nhan thuong     URL_BASE + urlAction (thay {userId} {eventId} {sessionId} {buttonPos})
  * Loai danh sach (tham so {type}): PopupGameEvents tab0=1, tab1=3, tab2=2; PanelCheckinEvent=2;
    PopupSpecialEvent=4; Popup7Days=7; PanelHome2TopRight.CheckNotifiLogin=2.
  * Template -> parser (HttpEventLoader.ParseEventData): 1-4 TopRacing, 5 GrowthFund, 6 7DaysLogin,
    7 DiscountItem, 9/109 PackValue, 10 MonthCard, 11 ExchangeEquip, 12 ExchangeHero, 13 BrokenSpace,
    14 Travel, 15 Mission, 16 EasterPray, 17 DauDanhTrang, 24 GiftCode, 40-49/104 ExchangeGem,
    102/202/302 Accumulated, 106/206 Checkin, 113 BrokenSpaceNew, 114 QuyTruongThanhV2, 602 FirstPurchase.
    PopupGameEvents.IsEventTemplateValid nhan: 1-3,6-9,10-14,16,17,24,102,104,106,109,113,114,202,206,302,602.

Phan hoi khi nhan thuong (client khong tu hien bang thuong -> qua duoc gui vao Hop thu):
  * Diem danh (PanelCheckinEvent) / Tich luy (PanelAccumulatedEvent): status!=0 -> PopupMessage(desc), roi tai lai.
  * 7 ngay (Panel7DaysLoginEvent): status!=0 -> chi Toast(desc), KHONG tai lai; status 0 -> tai lai.
  * Giftcode (PanelGiftCode / GGGiftCodeEvent): Toast(desc).
"""
import datetime, urllib.parse
import econ, mail, gamedata as gd

URL_DETAIL = '/ev/detail/{eventId}/{serverId}/{userId}'
URL_CLAIM = '/ev/claim/{eventId}/{userId}/{buttonPos}/{sessionId}'
URL_CODE = '/ev/code/{sessionId}/{code}'      # giftcode: GameContext.m_UrlBase + useCodeUrl


def _today():
    return datetime.date.today().toordinal()

def _secs_to_midnight():
    now = datetime.datetime.now()
    nxt = datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time())
    return int((nxt - now).total_seconds())

def _rw(lst):
    """reward la CHUOI chua mang JSON (client JSONNode.Parse lan 2)."""
    return str(list(lst)).replace(' ', '')

def _ev(player):
    return player.setdefault('events', {})

def touch_login(player):
    """Ghi nhan 1 ngay dang nhap (goi tu ENTER_SERVER va khi mo su kien)."""
    e = _ev(player)
    days = e.setdefault('login_days', [])
    t = _today()
    if t not in days:
        days.append(t)
        return True
    return False

def _send(g, player, title, reward, why):
    mail.add_mail(player, title, why, reward)
    g.save_player(player)
    g.log(f'     su kien: {title} {reward} -> gui thu')


# =================================================================== 1. Diem danh 30 ngay (template 106)
DAYS = 30
_CYCLE = [[1, 50000], [3, 1, 1, 500], [2, 50], [3, 1, 2, 30], [3, 1, 14, 2], [3, 1, 3, 50],
          [3, 1, 15, 1, 2, 100]]
def checkin_reward(day):
    if day == DAYS:
        return [3, 1, 15, 3, 2, 300]
    r = list(_CYCLE[(day - 1) % 7])
    if day > 7 and r[0] in (1, 2):
        r[1] = r[1] * (1 + (day - 1) // 7)
    return r

def _ck(player):
    s = player.setdefault('checkin', {'count': 0, 'last': 0})
    if s['count'] >= DAYS and s['last'] < _today():
        s['count'] = 0
    return s

def checkin_detail(g, player):
    s = _ck(player)
    can = s['last'] < _today() and s['count'] < DAYS
    cells = []
    for day in range(1, DAYS + 1):
        c = {'id': day, 'reward': _rw(checkin_reward(day)), 'buttonLabel': '', 'urlNext': '', 'countdown': 0}
        if day <= s['count']:
            pass
        elif day == s['count'] + 1 and can:
            c['buttonLabel'], c['urlNext'] = 'Nhận', URL_CLAIM
        else:
            c['buttonLabel'] = 'Ngày %d' % day
            if day == s['count'] + 1:
                c['countdown'] = _secs_to_midnight()
        cells.append(c)
    return {'title': 'Điểm danh 30 ngày', 'desc': 'Mỗi ngày điểm danh 1 lần. Quà được gửi vào Hộp thư.',
            'image': '', 'sum': s['count'], 'sumDesc': 'Đã điểm danh %d/%d ngày' % (s['count'], DAYS),
            'receiveButtonLabel': 'Điểm danh', 'loginTickRewardList': cells}

def checkin_claim(g, player, pos):
    s = _ck(player)
    day = s['count'] + 1
    if not (s['last'] < _today() and s['count'] < DAYS) or pos != day:
        return {'status': 1, 'desc': 'Hôm nay bạn đã điểm danh rồi.'}
    s['count'], s['last'] = day, _today()
    import quests; quests.track(player, 'checkin')
    _send(g, player, 'Quà điểm danh ngày %d' % day, checkin_reward(day), 'Cảm ơn bạn đã điểm danh!')
    return {'status': 1, 'desc': 'Điểm danh ngày %d thành công! Quà đã được gửi vào Hộp thư.' % day}


# =================================================================== 2. Dang nhap 7 ngay (template 6)
LOGIN7 = [
    [1, 100000, 3, 1, 1, 1000],
    [2, 200],
    [3, 1, 14, 5],
    [3, 1, 2, 100, 3, 1, 3, 100],
    [2, 300],
    [3, 1, 15, 3],
    [3, 1, 15, 10, 2, 500],
]
def login7_detail(g, player):
    touch_login(player)
    e = _ev(player)
    n_days = len(e.get('login_days', []))
    got = e.setdefault('login7', [])
    cells = []
    for i, r in enumerate(LOGIN7, 1):
        c = {'id': i, 'reward': _rw(r), 'buttonLabel': '', 'urlNext': ''}
        if i in got:
            c['buttonLabel'] = 'Đã nhận'
        elif i <= n_days:
            c['buttonLabel'], c['urlNext'] = 'Nhận', URL_CLAIM
        else:
            c['buttonLabel'] = 'Ngày %d' % i
        cells.append(c)
    g.save_player(player)
    return {'title': 'Quà đăng nhập 7 ngày',
            'desc': 'Đăng nhập đủ số ngày để nhận quà. Đã đăng nhập %d ngày. Quà được gửi vào Hộp thư.'
                    % n_days,
            'image': '', 'loginTickRewardList': cells}

def login7_claim(g, player, pos):
    e = _ev(player)
    got = e.setdefault('login7', [])
    if not (1 <= pos <= len(LOGIN7)) or pos in got or pos > len(e.get('login_days', [])):
        return {'status': 1, 'desc': 'Chưa thể nhận quà này.'}
    got.append(pos)
    _send(g, player, 'Quà đăng nhập ngày %d' % pos, LOGIN7[pos - 1], 'Quà đăng nhập 7 ngày.')
    return {'status': 0, 'desc': ''}          # status 0 -> client tai lai su kien


# =================================================================== 3. Moc cap do (template 102, Tich luy)
LEVEL_MARKS = [
    (5, [1, 20000]), (10, [2, 100, 3, 1, 14, 5]), (15, [3, 1, 15, 2]), (20, [2, 300]),
    (30, [3, 1, 15, 5]), (40, [2, 500]), (50, [3, 1, 15, 10]), (60, [2, 1000]),
    (70, [1, 1000000]), (80, [3, 1, 15, 20]),
]
def level_detail(g, player):
    lv = int(player.get('level', 1))
    got = _ev(player).setdefault('level_marks', [])
    cells = []
    for i, (need, r) in enumerate(LEVEL_MARKS, 1):
        c = {'id': i, 'threshold': need, 'sum': min(lv, need), 'reward': _rw(r),
             'thresholdDesc': 'Đạt cấp %d' % need, 'sumDesc': '%d/%d' % (min(lv, need), need),
             'buttonLabel': '', 'urlNext': ''}
        if i in got:
            c['buttonLabel'] = 'Đã nhận'
        elif lv >= need:
            c['buttonLabel'], c['urlNext'] = 'Nhận', URL_CLAIM
        else:
            c['buttonLabel'] = 'Chưa đạt'
        cells.append(c)
    return {'title': 'Mốc cấp độ', 'desc': 'Lên cấp để nhận quà. Quà được gửi vào Hộp thư.',
            'info': 'Cấp hiện tại: %d' % lv, 'image': '', 'sum': lv, 'sumDesc': 'Cấp %d' % lv,
            'accumulatedRewardList': cells}

def level_claim(g, player, pos):
    lv = int(player.get('level', 1))
    got = _ev(player).setdefault('level_marks', [])
    if not (1 <= pos <= len(LEVEL_MARKS)) or pos in got or lv < LEVEL_MARKS[pos - 1][0]:
        return {'status': 1, 'desc': 'Chưa đạt mốc này.'}
    got.append(pos)
    need, r = LEVEL_MARKS[pos - 1]
    _send(g, player, 'Quà mốc cấp %d' % need, r, 'Chúc mừng bạn đạt cấp %d!' % need)
    return {'status': 1, 'desc': 'Đã nhận quà mốc cấp %d. Quà đã được gửi vào Hộp thư.' % need}


# =================================================================== 3b. Qua tieu Ruby (template 102, Tich luy)
# Dem trong econ.grant: moi lan Ruby bi tru (mua ve Kiem si, cua hang...) cong vao events.ruby_spent.
# Khong co du lieu qua cua server su kien cu (server rieng) -> bo qua tu tao. Qua gui vao Hop thu.
RUBY_MARKS = [
    (10,   [3, 1, 101, 10, 3, 1, 15, 10, 2, 1000]),
    (30,   [3, 1, 124, 2, 3, 1, 2, 500, 1, 5000000]),
    (50,   [3, 1, 129, 1, 3, 1, 101, 30]),
    (100,  [5, 462, 3, 1, 58, 1, 2, 5000]),                            # Muzan
    (200,  [3, 1, 131, 1, 3, 1, 116, 2, 3, 1, 101, 60]),
    (300,  [3, 1, 130, 2, 3, 1, 78, 2, 3, 1, 124, 5]),
    (500,  [5, 480, 3, 1, 58, 2, 3, 1, 183, 1, 2, 20000]),            # Kokushibo
    (800,  [3, 1, 131, 2, 3, 1, 129, 2, 3, 1, 101, 150]),
    (1000, [5, 483, 3, 1, 131, 2, 3, 1, 58, 3, 1, 100000000]),       # Yoriichi
    (1500, [3, 1, 130, 5, 3, 1, 78, 5, 3, 1, 116, 5, 2, 50000]),
    (2000, [5, 537, 3, 1, 131, 3, 3, 1, 183, 2, 3, 1, 101, 300]),    # Michikatsu
    (3000, [3, 1, 131, 5, 3, 1, 58, 5, 3, 1, 124, 20, 2, 100000]),
    (5000, [5, 501, 5, 534, 3, 1, 131, 10, 3, 1, 58, 10, 3, 1, 183, 5, 2, 500000]),  # Muzan Kibutsuji, Hantengu
]
def _ruby_spent(player):
    return int(_ev(player).get('ruby_spent', 0))

def ruby_detail(g, player):
    spent = _ruby_spent(player)
    got = _ev(player).setdefault('ruby_marks', [])
    cells = []
    for i, (need, r) in enumerate(RUBY_MARKS, 1):
        c = {'id': i, 'threshold': need, 'sum': min(spent, need), 'reward': _rw(r),
             'thresholdDesc': 'Tiêu %d Ruby' % need, 'sumDesc': '%d/%d' % (min(spent, need), need),
             'buttonLabel': '', 'urlNext': ''}
        if i in got:
            c['buttonLabel'] = 'Đã nhận'
        elif spent >= need:
            c['buttonLabel'], c['urlNext'] = 'Nhận', URL_CLAIM
        else:
            c['buttonLabel'] = 'Chưa đạt'
        cells.append(c)
    return {'title': 'Quà tiêu Ruby',
            'desc': 'Tiêu Ruby (vd. mua vé Triệu hồi Kiếm sĩ) để nhận quà theo mốc. Quà được gửi vào Hộp thư.',
            'info': 'Đã tiêu: %d Ruby' % spent, 'image': '', 'sum': spent, 'sumDesc': '%d Ruby' % spent,
            'accumulatedRewardList': cells}

def ruby_claim(g, player, pos):
    spent = _ruby_spent(player)
    got = _ev(player).setdefault('ruby_marks', [])
    if pos in got:
        return {'status': 1, 'desc': 'Bạn đã nhận quà mốc này rồi.'}
    if not (1 <= pos <= len(RUBY_MARKS)) or spent < RUBY_MARKS[pos - 1][0]:
        return {'status': 1, 'desc': 'Chưa đạt mốc này.'}
    got.append(pos)
    need, r = RUBY_MARKS[pos - 1]
    _send(g, player, 'Quà tiêu %d Ruby' % need, r, 'Cảm ơn bạn đã tiêu %d Ruby!' % need)
    return {'status': 1, 'desc': 'Đã nhận quà mốc tiêu %d Ruby. Quà đã được gửi vào Hộp thư.' % need}


# =================================================================== 4. Giftcode (template 24)
GIFTCODES = {
    'HTMTOFFLINE': ([2, 5000, 1, 1000000], 'Quà bản offline'),
    'TANTHU': ([3, 1, 14, 20, 3, 1, 15, 10], 'Quà tân thủ'),
    'CUONGHOA': ([3, 1, 2, 500, 3, 1, 1, 10000, 3, 1, 3, 500], 'Quà cường hóa'),
}
# Code "kho nguyen lieu": dung lai bao nhieu lan cung duoc (ban offline), moi lan gui 4 thu theo nhom.
def _m(*pairs):
    out = []
    for i, n in pairs:
        out += [3, 1, i, n]
    return out
GIFTCODE_PACKS = {
    'HTMTMAX': [
        ('Ruby, kim cương, vàng', [13, 1000000, 2, 1000000, 1, 100000000] + _m((1, 1000000), (2, 500000), (3, 1000000))),
        ('Vé triệu hồi', _m((15, 1000), (16, 1000), (101, 1000), (104, 1000), (105, 1000), (106, 1000), (180, 1000),
                            (182, 1000), (191, 1000), (226, 1000), (227, 1000), (13, 1000), (10, 1000), (14, 1000))),
        ('Nguyên liệu Cổ ngữ', _m((60000, 100000), (60001, 10000), (60002, 10000), (60003, 10000), (60004, 10000),
                                  (60005, 10000), (152, 100), (172, 100), (183, 100), (153, 100), (171, 100))),
        ('Khí thuật, Thiên phú, Diệt quỷ ấn', _m((1066, 10000), (1067, 10000), (1068, 10000), (1069, 100000), (1070, 10000),
                                                 (206, 100000), (205, 10000), (2000000, 10000), (231, 100), (232, 100), (233, 100),
                                                 (3000, 10000), (3001, 10000), (3002, 10000), (3003, 10000), (3004, 10000),
                                                 (200019, 10000), (2302, 10000), (100, 10000), (103, 10000))),
    ],
}

def _equip_mails(n=10, per=100):
    """Toan bo trang bi (388 mon = 97 set x 4 o), moi mon x n; chia thu per mon (id lien tiep -> giu tron set)."""
    import equip
    ids = sorted(int(i) for i in equip.items())
    out = []
    for k in range(0, len(ids), per):
        part = ids[k:k + per]
        rw = []
        for i in part:
            rw += [6, i, n]
        out.append(('Trang bị %d/%d' % (k // per + 1, (len(ids) + per - 1) // per), rw))
    return out
GIFTCODE_PACKS['HTMTMAX'] += [
    # Len cap 1->600 cho 1 tuong ~29,2 ty vang + 14,4 ty da EXP; len bac / thuc tinh dung vang + da cuong hoa;
    # thuc tinh 6->15 sao can ban sao tuong -> ruong chon tuong 5/6/9/10 sao, SSR, Kiem khach sieu viet, manh 5 sao.
    ('Nâng cấp tướng', [1, 100000000000] + _m((1, 50000000000), (2, 10000000), (3, 10000000),
                                              (110, 100), (109, 100), (108, 50), (107, 50), (129, 200), (53, 200),
                                              (131, 100), (125, 100), (126, 100), (127, 100))),
    # Nang sao trang phuc: moi skin dung chinh vat pham skin (1000000..1000037)
    ('Trang phục', _m(*[(i, 10) for i in range(1000000, 1000038)])),
]
GIFTCODE_PACKS['HTMTMAX'] += _equip_mails()

_NOT_ITEM = ('Tích lũy', 'Nạp', 'Đạt', 'Hoàn thành', 'Tham gia', 'Khiêu chiến', 'Sử dụng', 'Mua ', 'Nhận', 'Tiêu diệt',
             'Quay đội', 'Luyện', 'Chiêu mộ đội', 'Nhiệm vụ', 'User', 'Ép', 'Kết bạn', 'Tặng', 'Vai Trò', 'Cường Hóa Nhóm',
             'Nâng E', 'Lượt đánh', 'Điểm danh', 'EXP ', 'Item mới', 'test', 'Autogen', 'chặn', 'Lực chiến', 'Dùng trong',
             'Đăng nhập', 'Chiến trường', 'Prophet', 'Vòng quay', 'Thẻ thành viên', 'Đặc quyền', 'Phá nhanh')
def _all_item_mails(per=100):
    """Moi vat pham THAT trong db_item_consumable (bo moc nhiem vu/nap/dem): ruong x1000, nguyen lieu x100000."""
    import re, itemuse
    ids = []
    for i, r in sorted(itemuse.consumables().items()):
        name = re.sub(r'<[^>]+>', '', str(r['name'])).strip()
        if i in (1000, 1001, 1002, 1003) or name.startswith(_NOT_ITEM):
            continue
        ids.append((i, 1000 if str(r['type']) in ('2', '3', '4') else 100000))
    out = []
    for k in range(0, len(ids), per):
        out.append(('Kho tài nguyên %d/%d' % (k // per + 1, (len(ids) + per - 1) // per), _m(*ids[k:k + per])))
    return out
GIFTCODE_PACKS['HTMTMAX'] += _all_item_mails()

def _shard_mail(n=10000):
    """29 loai manh (db_item_manh: type 2 = manh tuong, 3 = manh bao vat; 50 manh -> 1), moi loai x n."""
    rw = []
    for r in gd.table('db_item_manh'):
        rw += [3, int(r['type']), int(r['id']), n]
    return [('Mảnh tướng & bảo vật', rw)]
GIFTCODE_PACKS['HTMTMAX'] += _shard_mail()


def giftcode_detail(g, player):
    return {'image': '', 'useCodeUrl': URL_CODE}

def giftcode_use(g, player, code):
    code = code.strip().upper()
    if code in GIFTCODE_PACKS:
        for title, r in GIFTCODE_PACKS[code]:
            mail.add_mail(player, title + ' (' + code + ')', 'Quà từ mã quà tặng.', r)
        g.save_player(player)
        g.log(f'     giftcode {code}: gui {len(GIFTCODE_PACKS[code])} thu')
        return {'status': 0, 'desc': 'Đổi mã thành công! %d thư quà đã được gửi vào Hộp thư.' % len(GIFTCODE_PACKS[code])}
    used = _ev(player).setdefault('giftcodes', [])
    if code not in GIFTCODES:
        return {'status': 1, 'desc': 'Mã quà tặng không đúng.'}
    if code in used:
        return {'status': 1, 'desc': 'Bạn đã dùng mã này rồi.'}
    used.append(code)
    r, title = GIFTCODES[code]
    _send(g, player, title + ' (' + code + ')', r, 'Quà từ mã quà tặng.')
    return {'status': 0, 'desc': 'Đổi mã thành công! Quà đã được gửi vào Hộp thư.'}


# =================================================================== 5. Doi nguyen lieu (template 11, ExchangeEquip)
# Client (CellExchangeEquipEvent): fromItem/toItem = CHUOI mang PREVIEW; remain = so luot con (0 -> "het hang");
# CheckNumberItemEnough to do khi thieu. Nut doi: URL_BASE + urlNext, thay {userId} {eventId} {sessionId}
# {selectedItem} (trang bi duoc chon, rong voi nguyen lieu tieu hao) -> KHONG co {buttonPos} nen id mon nam san
# trong urlNext. Phan hoi: status!=0 -> PopupMessage(desc), sau do client tai lai (8004).
EXCHANGES = [   # (id, tu, thanh, luot/ngay)
    (1, [3, 1, 14, 10], [3, 1, 15, 1], 5),           # 10 cuon thuong -> 1 cuon cao cap
    (2, [3, 1, 1, 5000], [3, 1, 2, 50], 10),         # 5000 da EXP -> 50 da cuong hoa
    (3, [3, 1, 3, 200], [3, 1, 15, 1], 3),           # 200 bui ma thuat -> 1 cuon cao cap
    (4, [1, 1000000], [2, 100], 5),                  # 1 trieu vang -> 100 kim cuong
    (5, [2, 300], [3, 1, 15, 1], 10),                # 300 kim cuong -> 1 cuon cao cap
]
EXCH_BY_ID = {x[0]: x for x in EXCHANGES}

def _exch_used(player):
    e = _ev(player).setdefault('exchange', {'day': 0, 'used': {}})
    if e['day'] != _today():
        e['day'], e['used'] = _today(), {}
    return e['used']

def exchange_detail(g, player):
    used = _exch_used(player)
    lst = []
    for xid, frm, to, lim in EXCHANGES:
        left = lim - int(used.get(str(xid), 0))
        lst.append({'id': xid, 'remain': left, 'sumDesc': 'Còn %d/%d lượt hôm nay' % (left, lim),
                    'buttonLabel': 'Đổi', 'fromItem': _rw(frm), 'toItem': _rw(to),
                    'urlNext': '/ev/exchange/{eventId}/{userId}/%d/{sessionId}?sel={selectedItem}' % xid})
    return {'title': 'Đổi nguyên liệu', 'desc': 'Đổi nguyên liệu dư lấy vật phẩm. Lượt đổi làm mới mỗi ngày. '
            'Vật phẩm nhận được gửi vào Hộp thư.', 'image': '', 'imgType': 0, 'list': lst}

def _can_pay_preview(player, entries):
    gold = sum(e[1] for e in entries if e[0] == 1)
    gem = sum(e[1] for e in entries if e[0] == 2)
    items = {}
    for e in entries:
        if e[0] == 3 and e[1] == 1:
            items[e[2]] = items.get(e[2], 0) + e[3]
        elif e[0] not in (1, 2):
            return None                                 # loai nguyen lieu chua ho tro
    return (gold, gem, items) if econ.can_pay(player, gold=gold, gem=gem, items=items) else False

def exchange_do(g, player, xid):
    x = EXCH_BY_ID.get(xid)
    if not x:
        return {'status': 1, 'desc': 'Món đổi không tồn tại.'}
    _, frm, to, lim = x
    used = _exch_used(player)
    if int(used.get(str(xid), 0)) >= lim:
        return {'status': 1, 'desc': 'Đã hết lượt đổi hôm nay.'}
    cost = _can_pay_preview(player, econ.parse_preview(frm))
    if not cost:
        return {'status': 1, 'desc': 'Không đủ nguyên liệu.'}
    econ.pay(player, gold=cost[0], gem=cost[1], items=cost[2])
    used[str(xid)] = int(used.get(str(xid), 0)) + 1
    mail.add_mail(player, 'Đổi nguyên liệu', 'Vật phẩm bạn đã đổi.', to, sync=frm)
    g.save_player(player)
    g.log(f'     doi nguyen lieu {xid}: {frm} -> {to} (gui thu)')
    return {'status': 1, 'desc': 'Đổi thành công! Vật phẩm đã được gửi vào Hộp thư.'}


# =================================================================== Qua nap lan dau (popup man chinh)
FIRST_PURCHASE = [[2, 500, 1, 1000000], [3, 1, 15, 10, 1, 2000000], [3, 1, 14, 20, 2, 1000]]
def first_purchase_detail():
    cells = [{'id': i, 'threshold': i, 'thresholdDesc': 'Ngày %d' % i, 'desc': '', 'reward': _rw(r),
              'buttonLabel': 'Ngày %d' % i, 'urlNext': ''} for i, r in enumerate(FIRST_PURCHASE, 1)]
    return {'status': 0, 'id': 5090, 'title': 'Quà nạp lần đầu', 'image': '', 'imgType': '',
            'desc': 'Bản offline không có nạp tiền.', 'quUrlNext': '', 'sum': 0, 'sumDesc': '',
            'accumulatedRewardList': cells}


# =================================================================== danh sach su kien
# (id, loai danh sach, template, ten, chi tiet, nhan)
EVENTS = [
    (1, 2, 106, 'Điểm danh', checkin_detail, checkin_claim),
    (2, 2, 6, 'Đăng nhập 7 ngày', login7_detail, login7_claim),
    (3, 1, 102, 'Mốc cấp độ', level_detail, level_claim),
    (9, 1, 102, 'Quà tiêu Ruby', ruby_detail, ruby_claim),
    (4, 1, 24, 'Quà tặng', giftcode_detail, None),
    (5, 1, 11, 'Đổi nguyên liệu', exchange_detail, None),
    # Trieu hoi Diet quy an (demonseal.py): DemonSealPanelSummon chi can danh sach co su kien dang chay
    (6, 20250730, 0, 'Triệu hồi Diệt quỷ ấn', lambda g, pl: {}, None),
    # Khi thuat (breath.py): BABreathArtMainUI doc eventList[1] cua loai 20250310 (goi vong quay Khi linh);
    # danh sach rong -> LuaException 'attempt to index a nil value' khi vao man Khi thuat.
    (7, 20250310, 0, 'Gói Khí linh', lambda g, pl: {}, None),
    # Trieu hoi Kiem si (kiemsi.py): ESL2SummonLimitRoot can eventList khac rong; urlNext = danh sach goi doi ve
    (8, 2023122702, 0, 'Triệu hồi Kiếm sĩ', lambda g, pl: {}, None),
    # Trieu hoi Bao vat (baovat.py): ESL2SummonArtifactRoot, cung kieu Kiem si
    (10, 20240107, 0, 'Triệu hồi Bảo vật', lambda g, pl: {}, None),
]
BY_ID = {e[0]: e for e in EVENTS}

def list_events(g, player, typ):
    import kiemsi, baovat
    out = []
    for eid, t, tpl, name, _, _ in EVENTS:
        if t == typ:
            url = (kiemsi.url_next(player['userId']) if eid == kiemsi.LIST_EVENT_ID else
                   baovat.url_next(player['userId']) if eid == baovat.LIST_EVENT_ID else URL_DETAIL)
            out.append({'id': eid, 'template': tpl, 'name': name, 'image': '', 'timeRemain': 30 * 86400,
                        'group': '', 'notice': 0, 'urlNext': url})
    return {'status': 0, 'eventList': out}


# =================================================================== dinh tuyen HTTP
def _uid_from_session(sess):
    return int(sess[5:]) if sess.startswith('sess_') else int(''.join(c for c in sess if c.isdigit()))

def handle_http(g, path, q):
    """Tra ve dict JSON neu path la API su kien, None neu khong phai."""
    parts = [p for p in path.split('/') if p]
    if not parts or parts[0] not in ('events', 'ev', 'config'):
        return None
    try:
        import kiemsi
        res = kiemsi.handle_http(g, parts)
        if res is not None:
            return res
        import baovat
        res = baovat.handle_http(g, parts)
        if res is not None:
            return res
        if parts[0] == 'config':
            return None
        if parts[0] == 'events' and len(parts) >= 7 and parts[1] == 'type':
            # /events/type/{type}/serverId/{serverId}/userId/{userId}
            return list_events(g, g.load_player(int(parts[6])), int(parts[2]))
        if parts[0] == 'events' and len(parts) >= 2 and parts[1] == 'itemAccumulatedRewards':
            # /events/itemAccumulatedRewards/userId/{uid}/eventId/{id}: popup Qua nap lan dau (Home2Scene.
            # ParseAndShowEventFirstPurchase -> PopupFirstPurchase.LoadEventData doc accumulatedRewardList[0..2]).
            # eventList rong -> ArgumentOutOfRange. Ban offline khong co nap: chi hien qua, nut khong bam.
            return first_purchase_detail()
        if parts[0] == 'ev' and parts[1] == 'detail' and len(parts) >= 5:
            eid, uid = int(parts[2]), int(parts[4])
            ev = BY_ID.get(eid)
            if not ev:
                return {'status': 1, 'desc': 'Sự kiện không tồn tại'}
            res = {'status': 0, 'id': eid}
            res.update(ev[4](g, g.load_player(uid)))
            return res
        if parts[0] == 'ev' and parts[1] == 'claim' and len(parts) >= 5:
            eid, uid, pos = int(parts[2]), int(parts[3]), int(parts[4])
            ev = BY_ID.get(eid)
            if not ev or not ev[5]:
                return {'status': 1, 'desc': 'Sự kiện không tồn tại'}
            return ev[5](g, g.load_player(uid), pos)
        if parts[0] == 'ev' and parts[1] == 'exchange' and len(parts) >= 5:
            # /ev/exchange/{eventId}/{userId}/{id}/{sessionId}?sel=...
            return exchange_do(g, g.load_player(int(parts[3])), int(parts[4]))
        if parts[:4] == ['events', 'giftcode', 'v2', 'use'] and 'code' in parts:
            # Cai dat -> Nhap ma: /events/giftcode/v2/use/userId/{u}/sessionId/{s}/code/{c}
            kv = dict(zip(parts[4::2], parts[5::2]))
            return giftcode_use(g, g.load_player(int(kv['userId'])), urllib.parse.unquote(kv.get('code', '')))
        if parts[0] == 'ev' and parts[1] == 'code' and len(parts) >= 4:
            return giftcode_use(g, g.load_player(_uid_from_session(urllib.parse.unquote(parts[2]))),
                                urllib.parse.unquote(parts[3]))
    except (ValueError, IndexError) as e:
        g.log('  !! URL su kien sai:', path, e)
        return {'status': 1, 'desc': 'URL sự kiện không hợp lệ'}
    g.log('  ?? API su kien chua ho tro:', path)
    return {'status': 0, 'eventList': []}
