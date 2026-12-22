# -*- coding: utf-8 -*-
"""خانات متغيرة في ذاكرة الترجمة (نسخة ٥٧): company name, dates, years and amounts are blanks; every other word of the
English paragraph must still be exactly the same (his decision, 20-12-2026).

English paragraph  -> skeleton: no spaces, {CO} for the company, {D0} {D1}.. for full dates, {Y0}.. for years,
                      {F0}.. for amounts with a thousands comma. The same value twice gets the same blank.
Saved Arabic       -> the same blanks inside his approved wording.
Never blanks (they stay part of the text that must match): numbers of standards, laws and articles, percentages,
note numbers, «12 months», page numbers."""
import re

MON = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
AR_MON = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
_AM = {m: i for i, m in enumerate(AR_MON)}
_AM.update({'ابريل': 3, 'إبريل': 3, 'اغسطس': 7, 'اكتوبر': 9})
DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩٬٫', '0123456789,.')
_QUOTES = str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"'})
AMOUNT = r'(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,])'
_EN = re.compile(r'(?P<d>(?<!\d)\d{1,2}(?:%s),?20\d\d(?!\d))|(?P<f>%s)|(?P<y>(?<![\d.,])20[2-9]\d(?![\d,]))' % ('|'.join(MON), AMOUNT), re.I)
_AR = re.compile(r'(?P<d>(?<!\d)\d{1,2}\s*(?:%s)\s*,?\s*20\d\d(?!\d))|(?P<f>%s)|(?P<y>(?<![\d.,])20[2-9]\d(?![\d,]))' % ('|'.join(_AM), AMOUNT))
_LAW = re.compile(r'no\.?\(?\d+\)?(?:of|for)$', re.I)
CO = re.compile(r'^(.{3,110}?(?:W\.?\s?L\.?\s?L\b\.?|L\.?\s?L\.?\s?C\b\.?|Q\.?\s?P?\.?\s?S\.?\s?C\b\.?|S\.?A\.?O\.?C\b\.?(?:\s*-\s*\w+ Branch)?|\bBranch\b))')
TOK = re.compile(r'\{(?:CO|[DYF]\d+)\}')


def squash(t):
    """the text without its spaces: some PDFs lose the spaces between words, or put one inside a word"""
    return re.sub(r'\s+', '', t or '').translate(_QUOTES)


def company_en(units):
    """the company's English name as the report's cover writes it"""
    for u in [u for u in units if u.get('id')][:14]:
        m = CO.match(' '.join(u['text'].split()))
        if m and not re.match(r'(?:to|notes|general|independent)\b', m.group(1), re.I):
            return m.group(1).strip()
    return ''


def _date(s):
    m = re.match(r'(\d{1,2})\s*([^\d\s,]+)\s*,?\s*(\d{4})', s)
    w = m.group(2)
    return (int(m.group(1)), MON.index(w.lower()) if w.lower() in MON else _AM[w], int(m.group(3)))


def _fill(rx, text, vals, strict):
    """replace dates/amounts/years by blanks. vals: {'D': [...], 'F': [...], 'Y': [...]} filled here (English) or
    only looked up (Arabic, strict) -> text or None"""
    bad = []

    def f(m):
        k = m.lastgroup.upper()
        if k == 'Y' and not strict and _LAW.search(text[max(0, m.start() - 14):m.start()]):
            return m.group()
        v = _date(m.group()) if k == 'D' else m.group()
        if v not in vals[k]:
            if strict:
                bad.append(v); return m.group()
            vals[k].append(v)
        return '{%s%d}' % (k, vals[k].index(v))
    out = rx.sub(f, text)
    return None if bad else out


def skeleton(en, co=''):
    """-> (skeleton, values)"""
    t = squash(en)
    if co:
        n = re.escape(squash(co).rstrip('.'))
        t = re.sub(n + r'\.?', '{CO}', t, flags=re.I)
    vals = {'D': [], 'F': [], 'Y': []}
    return _fill(_EN, t, vals, False), vals


def _co_rx(co_ar):
    words = (co_ar or '').split()
    return r'\s*'.join(re.escape(re.sub(r'\.+$', '', w)) + r'\.*' for w in words)


def make(en, ar, co_en='', co_ar=''):
    """an approved pair -> (skeleton, Arabic with blanks), or None when the pair can't be reused safely:
    every blank of the English is in the Arabic, and the Arabic has no amount, date or other number that the
    English doesn't have."""
    sk, vals = skeleton(en, co_en)
    a = ' '.join((ar or '').translate(DIG).split())
    if co_ar:
        a = re.sub(_co_rx(co_ar) + r'(?=$|[^\w])', lambda m: '{CO}', a)
    a = _fill(_AR, a, vals, True)
    if a is None or set(TOK.findall(sk)) != set(TOK.findall(a)):
        return None
    left = lambda t: set(re.findall(r'\d+', TOK.sub(' ', t)))
    if left(a) - left(sk):
        return None
    return sk, a


def fill(ar, vals, co_ar=''):
    """saved Arabic + this report's values -> the paragraph. {CO} is left when the name isn't known yet."""
    def f(m):
        k = m.group()[1:-1]
        if k == 'CO':
            return co_ar or m.group()
        v = vals[k[0]][int(k[1:])]
        return '%d %s %d' % (v[0], AR_MON[v[1]], v[2]) if k[0] == 'D' else v
    if co_ar:
        if co_ar.startswith('ال'):
            ar = re.sub(r'(?<![\u0621-\u064A])([وف]?)ل\{CO\}', lambda m: m.group(1) + 'ل' + co_ar[1:], ar)
    return TOK.sub(f, ar)


def mark(en, co=''):
    """the English with the same blanks as skeleton(), but readable (spaces kept): to show what differs"""
    vals = {'D': [], 'F': [], 'Y': []}
    t = ' '.join((en or '').split()).translate(_QUOTES)
    if co:
        t = re.sub(r'\s*'.join(map(re.escape, squash(co).rstrip('.'))) + r'\.?', '{CO}', t, flags=re.I)
    t = re.sub(r'(?<!\d)(\d{1,2})\s*(%s)\s*,?\s*(20\d\d)(?!\d)' % '|'.join(MON), lambda m: m.group(1) + m.group(2) + m.group(3), t, flags=re.I)
    return _fill(_EN, t, vals, False)


def fill_en(t, en, co=''):
    """blanks in a piece of mark(en) -> this report's own dates and amounts (the company stays {CO})"""
    _sk, vals = skeleton(en, co)

    def f(m):
        k = m.group()[1:-1]
        if k == 'CO':
            return m.group()
        v = vals[k[0]][int(k[1:])]
        return '%d %s %d' % (v[0], MON[v[1]].capitalize(), v[2]) if k[0] == 'D' else v
    return TOK.sub(f, t)
