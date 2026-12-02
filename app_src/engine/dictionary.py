# -*- coding: utf-8 -*-
"""User dictionary: wrong word -> right word, applied to the whole report after translation.
Stored in %APPDATA%\\Targama\\dictionary.json, so it survives new program versions."""
import json, os, re

APPDIR = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Targama')
PATH = os.path.join(APPDIR, 'dictionary.json')

_OBLIG = ['الوفاء بالتزاماتها', 'الوفاء بالتزاماته', 'الوفاء بالالتزامات', 'بيان الالتزام', 'عدم الالتزام',
          'التزامات الأداء', 'التزامات الاداء', 'التزام الأداء', 'التزام الاداء', 'الالتزامات المحتملة', 'التزامات محتملة',
          'الالتزامات التعاقدية', 'التزامات تعاقدية', 'التزام حالي', 'التزام قانوني', 'التزام استدلالي', 'التزام ضمني']
DEFAULT = [
    {'wrong': 'أصول', 'right': 'موجودات', 'en': 'Assets', 'except': []},
    {'wrong': 'أصل', 'right': 'موجود', 'en': 'Asset', 'except': ['في الأصل', 'الأصل في', 'أصل الدين', 'أصل القرض']},
    {'wrong': 'التزامات', 'right': 'مطلوبات', 'en': 'Liabilities', 'except': list(_OBLIG)},
    {'wrong': 'التزام', 'right': 'مطلوب', 'en': 'Liability', 'except': list(_OBLIG)},
    {'wrong': 'استثمار في شركات تابعة', 'right': 'استثمارات في شركات تابعة', 'en': 'Investment in subsidiaries', 'except': []},
    {'wrong': 'النشاط التمويلي', 'right': 'الأنشطة التمويلية', 'en': 'Financing activities', 'except': []},
    {'wrong': 'النشاط الاستثماري', 'right': 'الأنشطة الاستثمارية', 'en': 'Investing activities', 'except': []},
    {'wrong': 'النشاط التشغيلي', 'right': 'الأنشطة التشغيلية', 'en': 'Operating activities', 'except': []},
    {'wrong': '', 'right': 'البيانات المالية المنفصلة', 'en': 'Separate financial statements', 'except': []},
    {'wrong': '', 'right': 'ذمم مدينة من أطراف ذات علاقة', 'en': 'Due from related parties', 'except': []},
    {'wrong': '', 'right': 'ذمم دائنة لأطراف ذات علاقة', 'en': 'Due to related parties', 'except': []},
    {'wrong': '', 'right': 'شقيقة', 'en': 'Affiliate', 'except': []},
    {'wrong': '', 'right': 'ريال قطري', 'en': 'Qatari Riyals', 'except': []},
]


def _clean(e):
    ex = e.get('except') or []
    if isinstance(ex, str):
        ex = [x for x in re.split(r'[،,\n]+', ex)]
    return {'wrong': ' '.join(str(e.get('wrong') or '').split()), 'right': ' '.join(str(e.get('right') or '').split()),
            'en': ' '.join(str(e.get('en') or '').split()), 'except': [' '.join(x.split()) for x in ex if x and x.strip()]}


def load():
    try:
        d = json.load(open(PATH, encoding='utf-8'))
        ents = [_clean(e) for e in d.get('entries', [])]
        return [e for e in ents if e['right']]
    except FileNotFoundError:
        save(DEFAULT)
        return [_clean(e) for e in DEFAULT]
    except Exception:
        return [_clean(e) for e in DEFAULT]


def save(entries):
    os.makedirs(APPDIR, exist_ok=True)
    ents = [e for e in (_clean(x) for x in entries) if e['right'] and (e['wrong'] or e['en'])]
    tmp = PATH + '.tmp'
    json.dump({'entries': ents}, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, PATH)
    return ents


# ---------------- matching ----------------
AR = 'ء-ي'
_ALEF = '[أإآا]'


def _pat(word):
    out = []
    for ch in word:
        if ch in 'أإآا':
            out.append(_ALEF)
        elif ch == ' ':
            out.append(r'\s+')
        elif ch in 'ةه':
            out.append('[ةه]')
        else:
            out.append(re.escape(ch))
    return ''.join(out)


def _compile(e):
    """-> list of (regex, replace function); exceptions compiled separately"""
    w, r = e['wrong'], e['right']
    out = []
    rx = re.compile('(?<![%s])((?:و|ف)?(?:بال|كال|لل|ال|ب|ل|ك)?)(%s)(?![%s])' % (AR, _pat(w), AR))
    out.append((rx, lambda m: m.group(1) + r))
    if w.startswith('ال') and len(w) > 3:          # «للنشاط» = لـ + النشاط
        rcore = r[2:] if r.startswith('ال') else r
        rx2 = re.compile('(?<![%s])((?:و|ف)?)لل(%s)(?![%s])' % (AR, _pat(w[2:]), AR))
        out.append((rx2, lambda m: m.group(1) + ('لل' + rcore if r.startswith('ال') else 'ل' + r)))
    return out, [re.compile(_pat(x)) for x in e['except']]


class Matcher:
    def __init__(self, entries):
        es = [e for e in entries if e['wrong'] and e['right'] and e['wrong'] != e['right']]
        es.sort(key=lambda e: -len(e['wrong']))
        self.rules = [(e, *_compile(e)) for e in es]      # (entry, [(rx, rep)], exceptions)

    def apply(self, text):
        if not text or not text.strip():
            return text
        for e, pats, exc in self.rules:
            for rx, rep in pats:
                spans = [m.span() for x in exc for m in x.finditer(text)]
                def f(m, rep=rep, spans=spans):
                    a, b = m.span()
                    if any(a < y and b > x for x, y in spans):
                        return m.group(0)
                    return rep(m)
                text = rx.sub(f, text)
        return text


def terms_for_model(entries):
    en = {e['en']: e['right'] for e in entries if e['en']}
    avoid = {e['wrong']: e['right'] for e in entries if e['wrong']}
    return en, avoid
