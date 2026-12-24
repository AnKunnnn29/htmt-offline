# -*- coding: utf-8 -*-
"""mail.py - Hop thu (PopupMailBox).

219 MAIL_REQUEST_LIST  req [] -> pbdson.PbListMail { 1: repeated PbMail aMail }
      PbMail { 1 id:int32, 2 title, 3 message, 4 bonus: repeated int32 (PREVIEW),
               5 receive:int32 (1 = da nhan), 6 time:int64 (mili giay, Timer.getTimeDisplay2), 7 senderId }
220 MAIL_COLLECT_BONUS req [mailId]  (Nhan tat ca: client gui tung mail / id dac biet)
      -> ListCommonVector: client gop aLong cua moi vector -> ParseBonusReceived -> hien thuong, roi goi lai 219.
221 MAIL_DELETE        req [mailId] -> CommonVector rong (client tu xoa khoi danh sach).
id <= 0 duoc hieu la "tat ca".
"""
import time
import econ
import pbwire as pb

WELCOME = ('Chào mừng đến bản offline',
           'Quà tân thủ cho bạn. Chúc chơi vui!',
           [2, 2000, 1, 500000, 3, 1, 14, 20, 3, 1, 15, 10, 3, 1, 1, 5000])


def _mails(player):
    ms = player.setdefault('mails', [])
    if not player.get('mail_welcome'):
        player['mail_welcome'] = True
        add_mail(player, *WELCOME)
    return ms


def add_mail(player, title, message, bonus=None, sender=0, sync=None):
    """Them thu vao hop (dung cho tinh nang khac: diem danh, su kien...).
    sync: list PREVIEW cac muc (so luong bo qua) can gui lai TONG HIEN TAI khi nhan thu, de client
    cap nhat so du da bi server tru o noi khac (vd doi nguyen lieu qua API su kien HTTP)."""
    ms = player.setdefault('mails', [])
    player['next_mail_id'] = int(player.get('next_mail_id', 0)) + 1
    m = {'id': player['next_mail_id'], 'title': title, 'message': message,
         'bonus': list(bonus or []), 'receive': 0, 'time': int(time.time() * 1000), 'sender': sender}
    if sync:
        m['sync'] = list(sync)
    ms.append(m)
    return player['next_mail_id']


def _sync_entries(sync):
    """PREVIEW -> cac muc so luong 0 (grant tra ve TONG hien tai, luong cong 0)."""
    out = []
    for e in econ.parse_preview(sync):
        if e[0] in (econ.GOLD, econ.GEM, econ.RUBY):
            out.append((e[0], 0))
        elif e[0] == econ.MAT:
            out.append((econ.MAT, e[1], e[2], 0))
    return out


def enc_mail(m):
    out = pb.w_int(1, m['id']) + pb.w_string(2, m['title']) + pb.w_string(3, m['message'])
    out += pb.w_rep_int(4, m['bonus'])
    out += pb.w_int(5, m['receive']) + pb.w_int(6, m['time']) + pb.w_int(7, m.get('sender', 0))
    return out


def h_list(g, player, a_long, a_string):
    ms = _mails(player)
    g.save_player(player)
    out = b''
    for m in sorted(ms, key=lambda x: -x['time']):
        out += pb.w_msg(1, enc_mail(m))
    return out


def h_collect(g, player, a_long, a_string):
    mid = int(a_long[0]) if a_long else 0
    vecs = []
    for m in _mails(player):
        if (mid <= 0 or m['id'] == mid) and m['bonus'] and not m['receive']:
            rec = econ.grant(player, econ.parse_preview(m['bonus']), g.new_hero)
            if m.get('sync'):
                rec += econ.grant(player, _sync_entries(m['sync']))
            m['receive'] = 1
            vecs.append(pb.enc_common_vector(a_long=rec))
            g.log(f'     nhan thu {m["id"]}: {m["bonus"]}')
    g.save_player(player)
    return pb.enc_list_common_vector(vecs or [pb.enc_common_vector()])


def h_delete(g, player, a_long, a_string):
    mid = int(a_long[0]) if a_long else 0
    ms = _mails(player)
    # khong xoa thu con qua chua nhan
    keep = [m for m in ms if not ((mid <= 0 or m['id'] == mid) and (m['receive'] or not m['bonus']))]
    player['mails'] = keep
    g.save_player(player)
    return pb.enc_common_vector()


def register(g):
    import sys
    m = lambda name: (lambda p, a, s: getattr(sys.modules[__name__], name)(sys.modules['game'], p, a, s))
    g.HANDLERS[219] = m('h_list')
    g.HANDLERS[220] = m('h_collect')
    g.HANDLERS[221] = m('h_delete')
