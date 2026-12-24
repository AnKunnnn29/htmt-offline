# -*- coding: utf-8 -*-
"""skills.py - Ky nang rieng tung tuong cho engine tran (battle.py).

Client KHONG co cong thuc ky nang (chi co mo ta chu trong db_hero_skill; logic nam o server goc). Module nay
doc mo ta tieng Viet va dich thanh "luat" co cau truc theo mau cau, vd:
  "Gay sat thuong (125% Cong) doi dich va co 45% gay Cam lang dich trong 2 luot."
     -> {trig: active, acts: [dmg 1.25 all_enemies, ctrl silence 45% 2 luot -> muc tieu trung]}
  "Khi tan cong thuong se tang 20% Cong trong 2 luot."  -> {trig: normal, acts: [buff atk +0.2 2 luot self]}
  "Tang 20% Cong, 15% Mau va 10% Xuyen thu."             -> {trig: static, acts: [buff ... vinh vien]}
Phan khong dich duoc thi bo qua (coverage() de thong ke).

Nguon ky nang cua 1 tuong:
  db_heroes active/passive1..3; Quy Hoa (germa) ky nang k da mo -> thay bang UpgradeVoidSkillData void_*;
  Tran (bao vat dung tuong): skill 8000x "Cuong hoa <tuyet ky>, <hieu ung them>";
  Thien Phu: talent.skills (2100xx); Sao canh: db_e_skill (eskill.active_ids).
"""
import json, os, re
import gamedata as gd

_cache = {}

# ------------------------------------------------------------------ du lieu
def _variants(name):
    try:
        return gd._variants(name)
    except Exception:
        return [os.path.join(gd.TXT, name)]

def texts():
    """{skillId: (ten, moTa)} tu ban db_hero_skill tieng Viet nhieu dong nhat."""
    if 'txt' in _cache:
        return _cache['txt']
    best = {}
    for p in sorted(set(_variants('db_hero_skill')) | {os.path.join(gd.TXT, f) for f in os.listdir(gd.TXT)
                                                         if f.startswith('db_hero_skill')}):
        try:
            rows = json.load(open(p, encoding='utf-8-sig'))
        except Exception:
            continue
        d = {}
        for r in rows:
            n, ds = r.get('name'), r.get('description')
            if n and ds and re.search(r'[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệịỉĩọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]', ds.lower()):
                d[str(r['id'])] = (_clean(n), _clean(ds))
        if len(d) > len(best):
            best = d
    _cache['txt'] = best
    return best

def _clean(t):
    t = re.sub(r'<[^>]+>', '', str(t or ''))
    return re.sub(r'\s+', ' ', t).strip()

def void_map():
    """{heroKey: [void_active, void_passive1..3]} (Quy Hoa)."""
    if 'void' not in _cache:
        out = {}
        for p in _variants('UpgradeVoidSkillData'):
            try:
                for r in json.load(open(p, encoding='utf-8-sig')):
                    out[int(r['id'])] = [int(r[k]) for k in ('void_active', 'void_passive1', 'void_passive2', 'void_passive3')]
            except Exception:
                pass
        _cache['void'] = out
    return _cache['void']

def eskill_texts():
    if 'esk' not in _cache:
        out = {}
        for p in _variants('db_e_skill'):
            try:
                raw = open(p, encoding='utf-8-sig').read()
            except Exception:
                continue
            for m in re.finditer(r'"e_skill_id":\s*(\d+).*?"desc":\s*"(.*?)",\s*"hero_level"', raw, re.S):
                out[int(m.group(1))] = _clean(m.group(2))
        _cache['esk'] = out
    return _cache['esk']

# ------------------------------------------------------------------ tu dien
STATS = [  # (cum tu, thuoc tinh Unit) - dai truoc
    ('giảm sát thương chí mạng', 'crit_red'), ('giảm st chí mạng', 'crit_red'),
    ('sát thương chí mạng', 'crit_dmg'), ('st chí mạng', 'crit_dmg'), ('kháng chí mạng', 'anti_crit'),
    ('sát thương kỹ năng', 'skill_dmg'), ('st kỹ năng', 'skill_dmg'), ('sát thươngkỹ năng', 'skill_dmg'),
    ('sát thương chuẩn', 'true_pct'), ('st chuẩn', 'true_pct'), ('kháng sát thương chuẩn', 'true_res'),
    ('kháng xuyên thủ', 'anti_pen'), ('kháng xuyên giáp', 'anti_pen'), ('xuyên miễn chống', 'ctrl_pierce'),
    ('xuyên thủ', 'pen'), ('xuyên giáp', 'pen'),
    ('giảm sát thương dot', 'dot_red'), ('giảm st dot', 'dot_red'),
    ('giảm sát thương', 'dmg_red'), ('giảm st', 'dmg_red'), ('kháng sát thương', 'dmg_red'),
    ('miễn chống', 'ctrl_immune'), ('miễn khống chế', 'ctrl_immune'), ('miễn thương', 'dmg_immune'),
    ('chí mạng', 'crit'), ('chặn', 'block'), ('chính xác', 'accuracy'), ('hút máu', 'lifesteal'),
    ('hiệu quả hồi máu', 'heal_recv'), ('khả năng hồi máu', 'heal_recv'), ('hiệu ứng hồi máu', 'heal_recv'), ('nhận hồi máu', 'heal_recv'),
    ('tốc độ', 'speed'), ('tốc', 'speed'),
    ('máu tối đa', 'hp'), ('máu', 'hp'), ('công', 'atk'), ('thủ', 'armor'), ('giáp', 'armor'),
]
CTRL = [('choáng', 'stun'), ('câm lặng', 'silence'), ('hóa đá', 'stone'), ('hoá đá', 'stone'),
        ('đóng băng', 'freeze'), ('tàn phế', 'cripple'), ('sợ hãi', 'fear')]
DOTS = [('thiêu đốt', 'burn'), ('chảy máu', 'bleed'), ('bỏng lạnh', 'burn'), ('trúng độc', 'poison'),
        ('độc', 'poison'), ('đốt', 'burn')]
CLASSES = {'tiên phong': 'warrior', 'hỗ trợ': 'priest', 'sát thủ': 'assassin', 'thợ săn': 'ranger',
           'chỉ huy': 'mage', 'pháp sư': 'mage'}

N = r'(\d+(?:[.,]\d+)?)'

def _num(s):
    return float(str(s).replace(',', '.'))

def _norm(t):
    t = t.lower()
    t = t.replace('lươt', 'lượt').replace('vòng', 'lượt').replace('hiệp', 'lượt')
    t = t.replace('bất kỳ', 'bất kì').replace('sát thường', 'sát thương').replace('chi mạng', 'chí mạng')
    t = t.replace('kẻ thù', 'kẻ địch').replace('đối thủ', 'kẻ địch').replace('quân địch', 'kẻ địch')
    t = re.sub(r'\b(\d+)\s*%\s*', r'\1% ', t)
    t = re.sub(r'\s+,', ',', t)
    t = re.sub(r',(?=[^\s\d])', ', ', t)
    t = t.replace('st(', 'st (').replace('công(', 'công (')
    return t

def _stat_of(phrase):
    p = phrase.strip(' ().,')
    for w, a in STATS:
        if p.startswith(w):
            return a, len(w)
    return None, 0

def _rounds(s, default=2):
    if 'vĩnh viễn' in s or 'đến hết trận' in s or 'cả trận' in s:
        return 99
    m = re.search(r'(\d+)\s*lượt', s)
    return int(m.group(1)) if m else default

# ------------------------------------------------------------------ chon muc tieu
def _enemy_sel(s, default):
    m = re.search(r'(\d+)\s*(?:kẻ\s*)?(?:địch|mục tiêu|kẻ địch)\s*(?:ngẫu nhiên|bất kì)?\s*(?:ở\s*)?(hàng trước|hàng sau)?', s)
    n = int(m.group(1)) if m and ('ngẫu nhiên' in s or 'bất kì' in s or m.group(2)) else 0
    if not n:
        m2 = re.search(r'ngẫu nhiên\s*(\d+)', s)
        n = int(m2.group(1)) if m2 else 0
    row = 'front' if 'hàng trước' in s else 'back' if 'hàng sau' in s else ''
    if re.search(r'(đội địch|toàn bộ (?:kẻ )?địch|tất cả (?:kẻ )?địch|toàn đội địch|cả đội địch|tất cả đội địch|tất cả kẻ địch|toàn bộ đội địch)', s):
        return ('all', 0, '')
    if 'ít máu nhất' in s or 'máu thấp nhất' in s:
        return ('lowhp', n or 1, row)
    if 'công cao nhất' in s:
        return ('highatk', n or 1, row)
    if 'kẻ tấn công' in s:
        return ('attacker', 1, '')
    if n:
        return ('rand', n, row)
    if row:
        return ('row', 0, row)
    return default

def _ally_sel(s, default=('self', 1, '')):
    m = re.search(r'(\d+)\s*đồng (?:minh|đội)', s)
    if re.search(r'(toàn đội|đội ta|tất cả đồng (?:minh|đội)|toàn bộ đồng (?:minh|đội)|cả đội|đồng đội và bản thân|toàn bộ đội)', s):
        return ('all', 0, '')
    if re.search(r'đồng (?:minh|đội)[^,.]*(?:ít máu nhất|máu thấp nhất)', s):
        return ('lowhp', int(m.group(1)) if m else 1, '')
    if re.search(r'đồng (?:minh|đội)[^,.]*công cao nhất', s):
        return ('highatk', 1, '')
    if m:
        return ('rand', int(m.group(1)), '')
    if re.search(r'đồng (?:minh|đội) hàng trước', s):
        return ('row', 0, 'front')
    if re.search(r'(1 )?đồng (?:minh|đội) (?:bất kì|ngẫu nhiên)', s):
        return ('rand', 1, '')
    if 'bản thân' in s or 'tự ' in s:
        return ('self', 1, '')
    if re.search(r'đồng (?:minh|đội)', s):
        return ('all', 0, '')
    return default

# ------------------------------------------------------------------ phan tich cau
TRIGGERS = [  # (regex o dau cau, trigger)
    (r'^(?:khi )?(?:bắt đầu|đầu) trận(?: đấu)?,?', 'battle_start'),
    (r'^(?:vào )?đầu mỗi lượt,?|^mỗi lượt,?', 'round_start'),
    (r'^cuối (?:mỗi )?lượt,?', 'round_end'),
    (r'^lượt thứ (\d+),?', 'round_n'),
    (r'^(?:khi |sau khi )?chết,?|^khi tử vong,?|^khi bản thân bị hạ gục,?', 'death'),
    (r'^khi (?:có )?kẻ địch bị hạ gục,?', 'enemy_death'),
    (r'^khi (?:có )?đồng (?:minh|đội) bị hạ gục,?', 'ally_death'),
    (r'^khi lần đầu xuống (?:dưới )?(\d+)% máu,?', 'lowhp'),
    (r'^khi (?:kẻ )?địch (?:sử dụng|dùng) nộ,?', 'enemy_active'),
    (r'^(?:khi |mỗi khi )?bản thân bị tấn công(?: \([^)]*\))?,?', 'hurt'),
    (r'^(?:khi |nếu )?(?:bản thân )?(?:máu |còn )?dưới (\d+)% máu,?|^(?:khi |nếu )?(?:máu |hp )(?:bản thân )?(?:dưới|thấp hơn) (\d+)%,?|^bản thân dưới (\d+)% máu', 'lowhp'),
    (r'^(?:mỗi khi |khi |mỗi )?(?:có )?(?:1 )?(?:kẻ )?địch chết,?|^mỗi kẻ địch chết,?|^mỗi khi có kẻ địch chết,?', 'enemy_death'),
    (r'^(?:mỗi khi |khi |mỗi )?(?:có )?(?:1 )?đồng (?:đội|minh) chết,?|^khi mỗi đồng đội chết,?', 'ally_death'),
    (r'^(?:bất kì|bất cứ) (?:ai|khi nào)[^,]*nộ[^,]*,', 'any_active'),
    (r'^(?:mỗi khi |khi )?đồng (?:minh|đội) (?:sử dụng|dùng) nộ,?', 'ally_active'),
    (r'^(?:mỗi khi |khi )?đồng (?:minh|đội) (?:đánh thường|tấn công thường)[^,]*,', 'ally_attack'),
    (r'^trong (\d+) lượt đầu(?: trận đấu| trận)?,? cuối mỗi lượt,?', 'round_end'),
    (r'^(?:khi |mỗi khi )?(?:chặn đòn|chặn được)[^,]*?(?: sẽ)?,?\s', 'block'),
    (r'^(?:khi |mỗi khi )?(?:nhận|bị)\s*(?:sát thương|st|tấn công|đánh)(?:\s*(?:từ|bởi|bằng))?(?:\s*(?:đòn |kỹ năng )?(?:đánh thường|tấn công thường|nộ|kỹ năng|tuyệt chiêu|thường|bị động|\(thường|nộ\)|bị động\))\s*(?:hoặc|và|,)?\s*)*(?: sẽ)?,?', 'hurt'),
    (r'^(?:khi )?(?:đánh thường|tấn công thường)(?: hoặc| và) (?:nộ|tuyệt chiêu|kỹ năng)(?: nộ)? (?:gây )?chí mạng(?: sẽ)?,?|^(?:khi )?(?:gây|tạo) chí mạng(?: sẽ)?,?', 'crit'),
    (r'^(?:khi )?(?:đánh thường|tấn công thường)(?: hoặc| và) (?:nộ|tuyệt chiêu|kỹ năng)(?: nộ)?(?: sẽ)?,?|^khi tấn công(?: sẽ)?,?', 'attack'),
    (r'^(?:khi )?(?:sử dụng|dùng|tung) (?:nộ|kỹ năng nộ|tuyệt kỹ|tuyệt chiêu|kỹ năng)[^,]*,', 'self_active'),
    (r'^(?:khi )?(?:đánh thường|tấn công thường)(?: sẽ)?', 'normal'),
]

def _split(desc):
    d = _norm(desc)
    d = re.sub(r'\((?:[^()]*?:[^()]*?)\)', '', d)                         # giai thich "(Tan Phe: ...)"
    d = re.sub(r'\((?:chỉ |kích hoạt |nhiều )[^()]*\)', ' [once] ', d)
    d = d.replace('(kích hoạt 1 lần)', ' [once] ').replace('chỉ kích hoạt 1 lần', ' [once] ')
    parts = re.split(r'(?<=[a-zà-ỹ\)\]%0-9])\.\s+|\.$|;\s*', d)
    return [p.strip(' .,') for p in parts if p and p.strip(' .,')]

def _acts(s, trig, default_enemy):
    """Trich cac hanh dong trong 1 cau (sau khi bo phan trigger)."""
    acts = []
    used = False
    # --- tang ST co dieu kien (bi dong): "tang 75% sat thuong vao muc tieu bi chay mau" / "voi tuong Sat thu"
    m = re.search(r'tăng (?:bản thân |thêm )?' + N + r'% (?:sát thương|st)[^.]*?(?:vào|với|lên|khi tấn công vào|đối với)[^.]*?(?:mục tiêu|kẻ địch|địch|tướng)[^.]*?(?:đang )?bị ([a-zà-ỹ ]+)', s)
    if m:
        cond = _ctrl_or_dot(m.group(2))
        if cond:
            acts.append(('cond_bonus', cond, _num(m.group(1)) / 100)); used = True
    for w, c in CLASSES.items():
        m = re.search(r'(?:nếu|với) (?:tướng )?(?:kẻ )?địch (?:là )?(?:vai trò )?' + w + r'[^.]*?(?:\(\s*)?' + N + r'% công', s)
        if m:
            acts.append(('vs_class_dmg', c, _num(m.group(1)) / 100)); used = True
    # --- sat thuong
    dmg = None
    m = re.search(r'(?:gây|tấn công|đánh|phản công|phản kích)[^.()]*?\(?\s*(?:tổng )?' + N + r'% công', s) if not used else None
    if m and not re.search(r'(chảy máu|thiêu đốt|độc|hồi máu|bỏng)\s*(?:bằng|từ)?\s*\(?\s*$', s[:m.start(1)]):
        mult = _num(m.group(1)) / 100
        sel = _enemy_sel(s, default_enemy)
        extra = {}
        m2 = re.search(N + r'% máu tối đa (?:của )?(?:bản thân|chính mình)', s)
        if m2 and 'hồi' not in s[max(0, m2.start() - 12):m2.start()]:
            extra['self_hp'] = _num(m2.group(1)) / 100
        m2 = re.search(N + r'% máu tối đa (?:của )?(?:mục tiêu|kẻ địch|địch)', s)
        if m2:
            extra['tgt_hp'] = _num(m2.group(1)) / 100
            m3 = re.search(r'tối đa\s*' + N + r'% công', s)
            extra['cap'] = _num(m3.group(1)) / 100 if m3 else 10.0
        if 'chia đều' in s:
            extra['split'] = True
        dmg = ('dmg', mult, sel, extra)
        acts.append(dmg)
    # --- khong che
    for w, kind in CTRL:
        m = re.search(r'(?:(?:có\s*)?' + N + r'%[^.%]{0,40}?)?' + w + r'[^.]*?(\d+)\s*lượt', s)
        if m:
            ch = _num(m.group(1)) / 100 if m.group(1) else 1.0
            acts.append(('ctrl', kind, ch, int(m.group(2)), ('hit', 0, '') if dmg else _enemy_sel(s, default_enemy)))
            break
    if 'suy yếu' in s:
        acts.append(('weaken', _rounds(s), ('hit', 0, '') if dmg else _enemy_sel(s, default_enemy)))
    # --- DOT
    for w, kind in DOTS:
        m = re.search(w + r'[^.%]*?\(?\s*' + N + r'% công\)?', s)
        if m:
            tail = s[m.end():]
            mm = re.search(r'(\d+)\s*lượt', tail) or re.search(r'(\d+)\s*lượt', s)
            ch = 1.0
            mc = re.search(N + r'%\s*(?:cơ hội|tỉ lệ|tỷ lệ)?\s*(?:sẽ\s*)?(?:gây\s*)?(?:hiệu ứng\s*)?' + w, s)
            if mc:
                ch = _num(mc.group(1)) / 100
            acts.append(('dot', kind, _num(m.group(1)) / 100, int(mm.group(1)) if mm else 2, ch,
                         ('hit', 0, '') if dmg else _enemy_sel(s, default_enemy)))
            break
    # --- hoi mau
    m = re.search(r'hồi(?: máu)?[^.%]*?\(?\s*' + N + r'% (công|máu tối đa|máu đã mất|máu mất|sát thương)', s)
    if m:
        kind = m.group(2)
        val = _num(m.group(1)) / 100
        seg = s[max(0, m.start() - 30):m.end() + 40]
        sel = _ally_sel(seg if re.search(r'đồng|đội', seg) else s[max(0, m.start() - 30):m.end() + 40])
        rounds = 0
        mr = re.search(r'(?:trong )?(\d+)\s*lượt', s[m.end():m.end() + 20])
        if mr:
            rounds = int(mr.group(1))
        acts.append(('heal', kind, val, sel, rounds))
    # --- khien
    m = re.search(r'khiên[^.%]*?' + N + r'% máu tối đa', s)
    if m:
        acts.append(('shield', _num(m.group(1)) / 100, _rounds(s[m.end():], 2), _ally_sel(s)))
    # --- no
    m = re.search(r'(?:tăng|hồi|nhận)\s*(?:thêm\s*)?(\d+)\s*(?:điểm )?nộ', s)
    if m:
        acts.append(('energy', int(m.group(1)), _ally_sel(s[max(0, m.start() - 30):m.end() + 20])))
    m = re.search(r'giảm\s*(\d+)\s*(?:điểm )?nộ', s)
    if m:
        acts.append(('energy', -int(m.group(1)), ('hit', 0, '') if dmg else _enemy_sel(s, default_enemy)))
    # --- xoa hieu ung
    if re.search(r'(xóa|loại bỏ|giải trừ)[^.]*(hiệu ứng|khống chế|bất lợi)', s):
        mc = re.search(N + r'%[^.%]{0,30}(?:xóa|loại bỏ|giải trừ)', s)
        acts.append(('cleanse', _num(mc.group(1)) / 100 if mc else 1.0, _ally_sel(s)))
    # --- hoi sinh
    m = re.search(r'hồi sinh[^.%]*?' + N + r'% máu', s)
    if m:
        mc = re.search(N + r'%[^.%]{0,20}hồi sinh', s)
        acts.append(('revive', _num(m.group(1)) / 100, _num(mc.group(1)) / 100 if mc else 1.0))
    # --- tang/giam chi so
    acts += _buffs(s, dmg is not None, default_enemy)
    return acts

def _ctrl_or_dot(w):
    w = w.strip()
    for k, kind in CTRL + DOTS:
        if w.startswith(k):
            return kind
    return None

def _stat_list(seg):
    """'20% Cong, 15% Mau va 30 Toc do' -> [(attr, val, isPct)]."""
    out = []
    for m in re.finditer(r'\(?\s*' + N + r'\s*(%?)\s*\)?\s*([a-zà-ỹ ]+)', seg):
        attr, _ = _stat_of(m.group(3))
        if not attr:
            continue
        v = _num(m.group(1))
        pct = m.group(2) == '%' or attr != 'speed'
        out.append((attr, v / 100 if pct else v))
    return out

def _buffs(s, has_dmg, default_enemy):
    out = []
    for m in re.finditer(r'(tăng|giảm|đánh cắp|sao chép|nhận)\s+((?:cho\s+)?(?:bản thân|toàn đội|đội ta|tất cả đồng minh|đồng minh|đồng đội|toàn bộ đồng minh|đội địch|kẻ địch|mục tiêu)?\s*)'
                         r'([^.;]*?)(?=$|\.|;| đồng thời| khi | nếu |, gây| và gây| và hồi|, hồi| hồi \d)', s):
        verb, who, body = m.group(1), m.group(2).strip(), m.group(3)
        if re.match(r'\s*(?:thêm\s*)?\d+(?:[.,]\d+)?% (?:sát thương|st)\s*(?:vào|với|lên|khi|đối)', body):
            continue                                     # da xu ly o cond_bonus
        if re.search(r'nộ\b', body) and not re.search(r'tốc độ hồi nộ', body):
            continue
        if re.match(r'\s*thêm (?:sát thương|st)|.*(?:sát thương|st) bằng', body) or 'của mục tiêu' in body:
            continue
        stats = _stat_list(body)
        if not stats:
            continue
        rounds = _rounds(s[m.end() - len(body):], 0)
        if verb == 'giảm':
            tgt = who or body
            sel = ('attacker', 1, '') if 'kẻ tấn công' in s else ('hit', 0, '') if has_dmg else _enemy_sel(tgt + ' ' + s, default_enemy)
            for a, v in stats:
                out.append(('buff', a, -v, rounds or 2, sel))
        elif verb in ('đánh cắp', 'sao chép'):
            for a, v in stats:
                out.append(('steal', a, v, rounds or 2, ('hit', 0, '') if has_dmg else _enemy_sel(s, default_enemy)))
        else:
            sel = _ally_sel(who) if who else _ally_sel(s[max(0, m.start() - 25):m.start()] + ' ' + body, ('self', 1, ''))
            for a, v in stats:
                out.append(('buff', a, v, rounds, sel))
    return out

def parse(sid, kind='passive', text=None):
    """-> list luat {trig, arg, chance, once, acts}. kind: active | passive | tran | eskill."""
    key = (sid, kind, text)
    if key in _cache.setdefault('parsed', {}):
        return _cache['parsed'][key]
    desc = text if text is not None else (texts().get(str(sid), ('', ''))[1])
    rules = []
    if kind == 'tran':
        desc = re.sub(r'^cường hóa\s*"[^"]*"\s*,?\s*', '', _norm(desc))
        desc = re.sub(r'^cường hóa\s*“[^”]*”\s*,?\s*', '', desc)
    desc = re.sub(r'^\[\d+\]\s*', '', desc)
    desc = re.sub(r'^(?:bị động|chủ động|nội tại)\s*:\s*', '', _norm(desc))
    last_trig = None
    pending_sel = None
    for sent in _split(desc):
        once = '[once]' in sent
        sent = sent.replace('[once]', '').strip(' ,.')
        trig, arg = None, None
        for rx, tg in TRIGGERS:
            m = re.match(rx, sent)
            if m:
                trig = tg
                arg = next((g for g in m.groups() if g), None) if m.groups() else None
                sent = sent[m.end():].strip(' ,.:')
                sent = re.sub(r'^(?:sẽ|thì|có thể)\s+', '', sent)
                break
        if trig is None:
            if kind == 'active':
                trig = 'active'
            elif kind == 'tran':
                trig = 'active_extra'
            elif last_trig and re.match(r'^(?:đồng thời|và|sau đó|nếu|gây thêm|tăng thêm)', sent):
                trig = last_trig
            elif re.match(r'^(?:mỗi khi|khi|nếu|trong|sau|lần|cứ|mỗi)\b', sent):
                last_trig = None
                continue                                  # dieu kien chua ho tro -> bo qua
            else:
                trig = 'static'
        if trig == 'lowhp':
            once = True
        chance = 1.0
        mc = re.match(r'^(?:có\s*)?' + N + r'%\s*(?:cơ hội|tỷ lệ|tỉ lệ)?\s*(?!công|máu|thủ|chí|xuyên|sát|tốc|giảm|miễn|chặn|chính)', sent)
        if mc and trig not in ('static', 'active'):
            chance = _num(mc.group(1)) / 100
            sent = sent[mc.end():]
        default_enemy = {'hurt': ('attacker', 1, ''), 'block': ('attacker', 1, '')}.get(trig, ('front', 1, ''))
        if trig == last_trig and rules and rules[-1]['trig'] == trig and any(a[0] in ('dmg', 'normal_dmg') for a in rules[-1]['acts']):
            default_enemy = ('hit', 0, '')
        if pending_sel and trig == pending_sel[0]:
            default_enemy = pending_sel[1]
        acts = _acts(sent, trig, default_enemy)
        if not acts and re.match(r'^tấn công\s', sent):
            pending_sel = (trig, _enemy_sel(sent, default_enemy))
            last_trig = trig
            continue
        if any(a[0] in ('dmg', 'normal_dmg') for a in acts):
            pending_sel = None
        if trig == 'static':
            acts = [a for a in acts if a[0] in ('buff', 'cond_bonus', 'vs_class_dmg')]
            if not acts:
                continue
            acts = [('buff', a[1], a[2], 99, a[4]) if a[0] == 'buff' else a for a in acts]
        if trig == 'normal' and kind != 'active' and not re.search(r'gây thêm|thêm sát thương', sent):
            for i, a in enumerate(acts):
                if a[0] == 'dmg':
                    acts[i] = ('normal_dmg',) + a[1:]
        if acts:
            rules.append({'trig': trig, 'arg': int(arg) if arg and str(arg).isdigit() else arg,
                          'chance': chance, 'once': once, 'acts': acts, 'src': sid})
        last_trig = trig
    _cache['parsed'][key] = rules
    return rules

def coverage(ids_kinds):
    """[(id, kind)] -> (soCau, soCauDich, [cau chua dich])."""
    tot = ok = 0
    miss = []
    for sid, kind in ids_kinds:
        desc = texts().get(str(sid), ('', ''))[1]
        if kind == 'tran':
            desc = re.sub(r'^cường hóa\s*"[^"]*"\s*,?\s*', '', _norm(desc))
        for sent in _split(re.sub(r'^(?:bị động|chủ động)\s*:\s*', '', _norm(desc))):
            tot += 1
            if parse(sid, kind, sent):
                ok += 1
            else:
                miss.append((sid, sent))
    return tot, ok, miss

# ------------------------------------------------------------------ ky nang cua 1 tuong
def hero_skills(hero_key, h=None, player=None):
    """-> list (skillId, kind) cho tuong (dung ban Quy Hoa neu da mo, + tran/thien phu/sao canh)."""
    hr = gd.heroes().get(str(int(hero_key)), {})
    ids = [(hr.get('active'), 'active'), (hr.get('passive1'), 'passive'), (hr.get('passive2'), 'passive'),
           (hr.get('passive3'), 'passive')]
    ids = [(int(i), k) for i, k in ids if i and str(i).isdigit() and int(i)]
    if h is not None:
        vm = void_map().get(int(hero_key))
        g = ((player or {}).get('germa') or {}).get(str(h.get('id'))) or {}
        opened = g.get('s') or []
        if vm and opened:
            for k, st in enumerate(opened[:4]):
                if int(st or 0) >= 1 and k < len(ids):
                    ids[k] = (vm[k], ids[k][1])
        try:
            import artifact
            for e in artifact.active_effects(h):
                sk = e.get('skill')
                if 'hero_avatar' in e and sk:
                    for s in (sk if isinstance(sk, list) else [sk]):
                        ids.append((int(s), 'tran'))
        except Exception:
            pass
        t = h.get('talent') or {}
        for s in (t.get('skills') or []):
            if int(s or 0):
                ids.append((int(s), 'passive'))
    return ids

ESKILL_FIXED = {   # sao canh co cau dac biet (db_e_skill)
    4: [{'trig': 'static', 'acts': [('buff', 'crit_red', 0.15, 99, ('self', 1, ''))]}],
    5: [{'trig': 'static', 'acts': [('buff', 'dot_red', 0.15, 99, ('self', 1, ''))]}],
    6: [{'trig': 'static', 'acts': [('buff', 'heal_recv', 0.15, 99, ('self', 1, ''))]}],
    7: [{'trig': 'round_end', 'acts': [('heal', 'máu mất', 0.15, ('self', 1, ''), 0)]}],
    15: [{'trig': 'self_active', 'chance': 0.3, 'acts': [('energy', 100, ('self', 1, ''))]}],
}

TALENT_FIXED = {  # Thien phu ma mo ta khong parse duoc tu dong
    210019: [{'trig': 'self_active', 'acts': [('buff', 'pen', 0.30, 3, ('self', 1, ''))]}],            # Lien Xa
    210028: [{'trig': 'static', 'acts': [('vs_hp_gt', 0.30)]}],                                        # Chinh Phuc
    210023: [{'trig': 'self_active', 'chance': 0.5, 'acts': [('buff', 'dmg_red', 0.30, 2, ('self', 1, ''))]}],  # Hoa Ve
    210044: [{'trig': 'battle_start', 'acts': [('buff', 'dmg_red', -0.25, 5, ('highhp', 1, ''))]}],    # Doc Duoc (Kiet Suc)
}

def _fix(r, sid):
    r = dict(r); r.setdefault('arg', None); r.setdefault('chance', 1.0); r.setdefault('once', False); r['src'] = sid
    return r

def rules_for(skill_ids, h=None):
    out = []
    for sid, kind in skill_ids:
        try:
            if sid in TALENT_FIXED:
                out += [_fix(r, sid) for r in TALENT_FIXED[sid]]
                continue
            out += parse(sid, kind)
        except Exception:
            pass
    if h is not None:
        try:
            import eskill
            et = eskill_texts()
            for eid in eskill.active_ids(h):
                if eid in getattr(eskill, 'HANDLED', ()):
                    continue                 # chi so: da tinh trong eskill.apply_battle / extra_points
                if eid in ESKILL_FIXED:
                    out += [_fix(r, ('e', eid)) for r in ESKILL_FIXED[eid]]
                elif eid in et:
                    out += parse(('e', eid), 'passive', et[eid])
        except Exception:
            pass
    return out
