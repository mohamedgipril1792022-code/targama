# -*- coding: utf-8 -*-
"""صياغات معتمدة (نسخة ٤٧): Arabic paragraphs the user writes in himself — no English needed.

- Claude gets the ones that look relevant to the report as «approved wording», with the rule: when the English
  says the same thing, write it with this wording (numbers, dates and names from the new report).
- in the review, an item that is close to one of them (but not the same) shows it, with a copy button.
- after delivery, the English it came from is learned into the translation memory as usual (tm.learn).
Kept in %APPDATA%\\Targama\\phrases.json (survives updates, goes in the backup)."""
import datetime, difflib, hashlib, re

from . import memory

PH = memory.os.path.join(memory.BASE, 'phrases.json')
MAX_PROMPT_CHARS = 6000
RULE = ('\n\nصياغات معتمدة كتبها المترجم بنفسه: لو جملة أو فقرة في التقرير الإنجليزي معناها هو نفس معنى صياغة منهم، '
        'اكتبها بنفس الصياغة حرفياً، وغيّر فيها بس الأرقام والتواريخ والأسماء حسب التقرير الجديد. '
        'ما تستخدمش صياغة منهم في مكان معناه مختلف.\n')


def _norm(t):
    t = memory.NUM.sub('#', t or '')
    t = re.sub(r'[ً-ْـ]', '', t)
    t = re.sub('[إأآ]', 'ا', t).replace('ة', 'ه').replace('ى', 'ي')
    return ' '.join(re.sub(r'[^\w#]+', ' ', t).split())


def load():
    return memory._load(PH, {'items': []}).get('items') or []


def _save(items):
    memory._save(PH, {'items': items})


def count():
    return len(load())


def add(text):
    """text: one paragraph, or several separated by an empty line -> how many were new"""
    items = load()
    have = {_norm(x['ar']) for x in items}
    n = 0
    for p in re.split(r'\n\s*\n', (text or '').replace('\r', '')):
        p = ' '.join(p.split())
        if len(p.split()) < 3 or _norm(p) in have:
            continue
        have.add(_norm(p))
        items.append({'id': hashlib.sha1(p.encode('utf-8')).hexdigest()[:10], 'ar': p,
                      'date': datetime.date.today().isoformat()})
        n += 1
    _save(items)
    return n


def edit(i, text):
    items = load()
    text = ' '.join((text or '').split())
    for x in items:
        if x['id'] == i:
            if text:
                x['ar'] = text
            else:
                items.remove(x)
            break
    _save(items)
    return len(items)


def remove(i):
    return edit(i, '')


def for_prompt(template_paragraphs):
    """the phrases to send with this report: all of them if they fit, else the ones closest to the template's text"""
    items = load()
    if not items:
        return ''
    if sum(len(x['ar']) for x in items) > MAX_PROMPT_CHARS:
        tw = set(' '.join(_norm(t) for t in template_paragraphs).split())
        def score(x):
            w = set(_norm(x['ar']).split())
            return len(w & tw) / max(1, len(w))
        items = sorted(items, key=score, reverse=True)
    out, size = [], 0
    for x in items:
        if size + len(x['ar']) > MAX_PROMPT_CHARS:
            continue
        out.append(x['ar']); size += len(x['ar'])
    return RULE + '\n'.join('- ' + t for t in out)


_CACHE = {'key': None, 'items': []}


def _prepared():
    """[(arabic, normalized)] read once and kept until phrases.json changes (نسخة ٥١: the review screen
    read and normalized every phrase again for every item, which made it slow to open)"""
    try:
        st = memory.os.stat(PH)
        key = (st.st_mtime, st.st_size)
    except OSError:
        key = None
    if key is None or key != _CACHE['key']:
        _CACHE['items'] = [(x['ar'], _norm(x['ar'])) for x in load() if x.get('ar')]
        _CACHE['key'] = key
    return _CACHE['items']


def nearest(text, lo=0.72):
    """(phrase, percent) when the text is close to an approved phrase but not the same; else None"""
    k = _norm(text)
    if len(k.split()) < 4:
        return None
    best = None
    for ar, pk in _prepared():
        if pk == k:
            return None
        if min(len(k), len(pk)) < lo * max(len(k), len(pk)):
            continue
        sm = difflib.SequenceMatcher(None, k, pk, autojunk=False)
        if sm.real_quick_ratio() < lo or sm.quick_ratio() < lo:
            continue
        r = sm.ratio()
        if r >= lo and (best is None or r > best[1]):
            best = (ar, r)
    return (best[0], int(round(best[1] * 100))) if best else None


# words that change the meaning: an approved phrase is never put in by itself when they differ (نسخة ٥١)
GUARD = set(_norm(w) for w in (
    'السنة سنة للسنة الفترة فترة للفترة المنتهية من حتى إلى لا غير عدم ليس ليست لم لن بدون '
    'مدينة دائنة مدين دائن ربح أرباح خسارة خسائر الربح الخسارة زيادة نقص الزيادة النقص '
    'موجودات مطلوبات الموجودات المطلوبات المتداولة متداولة قصيرة طويلة الأجل تابعة شقيقة زميلة '
    'المنفصلة منفصلة المنفصل منفصل الموحدة موحدة الموحد المتحفظ متحفظ معدل المعدل '
    'الممتلكات ممتلكات التجهيزات تجهيزات الآلات آلات المباني الأثاث المخزون البضائع الخدمات '
    'الشركة المجموعة الفرع المصنع الشريك الشركاء المساهمين المساهم الملاك المالك المالكين قبل بعد أكثر أقل يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر').split())
AUTO = 0.86


def _forms(w):
    """«للشركه» -> {للشركه, الشركه, شركه}: a meaning word with و / ل / ب / ال in front is still that word"""
    out = {w}
    for pre in ('وال', 'بال', 'فال', 'كال', 'لل', 'ال', 'و', 'ل', 'ب', 'ف'):
        if w.startswith(pre) and len(w) - len(pre) >= 2:
            core = w[len(pre):]
            out |= {core, 'ال' + core}
    return out


def auto(text):
    """the approved phrase to put in by itself in place of this paragraph, or None.
    Only when it is the same paragraph word for word apart from small wording (86%+ the same), the words
    that change the meaning (year/period, not, debit/credit, profit/loss, ...) are the same in both, and the
    numbers can be carried over one by one."""
    k = _norm(text)
    kw = k.split()
    if len(kw) < 4:
        return None
    best = None
    for ar, pk in _prepared():
        if pk == k:                            # the same apart from hamza / tanween / ى: his exact letters
            return ar
        if min(len(k), len(pk)) < AUTO * max(len(k), len(pk)):
            continue
        sm = difflib.SequenceMatcher(None, k, pk, autojunk=False)
        if sm.real_quick_ratio() < AUTO or sm.quick_ratio() < AUTO:
            continue
        r = sm.ratio()
        if r < AUTO or (best and r <= best[1]):
            continue
        pw = pk.split()
        diff = set()
        for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, kw, pw, autojunk=False).get_opcodes():
            if tag != 'equal':
                diff.update(kw[a1:a2]); diff.update(pw[b1:b2])
        if any(_forms(w) & GUARD for w in diff):
            continue
        if len(memory.NUM.findall(ar)) not in (0, len(memory.NUM.findall(text))):
            continue                           # numbers can't be carried over one by one
        if not memory.NUM.findall(ar) and memory.NUM.findall(text):
            continue                           # the paragraph has numbers the phrase would drop
        best = (ar, r)
    return best[0] if best else None
