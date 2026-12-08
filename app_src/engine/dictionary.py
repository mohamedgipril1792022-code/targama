# -*- coding: utf-8 -*-
"""User dictionary: wrong word -> right word, applied to the whole report after translation.
Stored in %APPDATA%\\Targama\\dictionary.json, so it survives new program versions."""
import json, os, re

APPDIR = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Targama')
PATH = os.path.join(APPDIR, 'dictionary.json')

_OBLIG = ['الوفاء بالتزاماتها', 'الوفاء بالتزاماته', 'الوفاء بالالتزامات', 'بيان الالتزام', 'عدم الالتزام',
          'التزامات الأداء', 'التزامات الاداء', 'التزام الأداء', 'التزام الاداء', 'الالتزامات المحتملة', 'التزامات محتملة',
          'الالتزامات التعاقدية', 'التزامات تعاقدية', 'التزام حالي', 'التزام قانوني', 'التزام استدلالي', 'التزام ضمني']
_ROU = ['أصول حقوق الإستخدام', 'أصول حقوق الاستخدام', 'أصل حق الاستخدام', 'أصول حق الاستخدام']
# أصول/التزامات -> موجودات/مطلوبات only where they are balance-sheet items: tables (statements + note tables).
# In the policy paragraphs his approved reports keep «الأصل / الالتزام».
TABLE_ONLY = {'أصول', 'أصل', 'التزامات', 'التزام'}
DEFAULT = [
    {'wrong': 'أصول', 'right': 'موجودات', 'en': 'Assets', 'except': list(_ROU), 'scope': 'tables'},
    {'wrong': 'أصل', 'right': 'موجود', 'en': 'Asset', 'except': ['في الأصل', 'الأصل في', 'أصل الدين', 'أصل القرض'] + _ROU, 'scope': 'tables'},
    {'wrong': 'التزامات', 'right': 'مطلوبات', 'en': 'Liabilities', 'except': list(_OBLIG), 'scope': 'tables'},
    {'wrong': 'التزام', 'right': 'مطلوب', 'en': 'Liability', 'except': list(_OBLIG), 'scope': 'tables'},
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
# house style learned from his approved final reports (Bayt Al Waldah 2025, نسخة ٢٢)
HOUSE = [
    {'wrong': 'موجودات حق الاستخدام', 'right': 'أصول حقوق الإستخدام', 'en': 'Right-of-use assets', 'except': []},
    {'wrong': 'موجود حق الاستخدام', 'right': 'أصول حقوق الإستخدام', 'en': '', 'except': []},
    {'wrong': 'المستحقات والمطلوبات الأخرى', 'right': 'مستحقات ومطلوبات أخرى', 'en': 'Accruals and other liabilities', 'except': []},
    {'wrong': 'المدفوعات مقدما', 'right': 'المدفوعات المسبقة', 'en': 'Prepayments', 'except': []},
    {'wrong': 'مدفوعات مقدما', 'right': 'مدفوعات مسبقة', 'en': '', 'except': []},
    {'wrong': 'المصروفات', 'right': 'المصاريف', 'en': 'Expenses', 'except': [], 'scope': 'tables'},
    {'wrong': 'مصروفات', 'right': 'مصاريف', 'en': '', 'except': [], 'scope': 'tables'},
    {'wrong': 'مخزون أول المدة', 'right': 'المخزون الافتتاحي', 'en': 'Opening inventory', 'except': []},
    {'wrong': 'مخزون آخر المدة', 'right': 'المخزون الختامي', 'en': 'Closing inventory', 'except': []},
    {'wrong': 'الرسوم البنكية', 'right': 'مصاريف بنكية', 'en': 'Bank charges', 'except': []},
    {'wrong': 'الرسوم الحكومية', 'right': 'مصاريف حكومية', 'en': 'Government fees', 'except': []},
    {'wrong': 'الأثاث والتركيبات', 'right': 'الأثاث والتجهيزات', 'en': 'Furniture and fixtures', 'except': []},
    {'wrong': 'مدفوعات الإيجار', 'right': 'مدفوعات مطلوبات الإيجار', 'en': 'Payment of lease liabilities', 'except': ['مدفوعات مطلوبات الإيجار']},
    {'wrong': '', 'right': 'النقد والأرصدة البنكية', 'en': 'Cash and bank balances', 'except': []},
    {'wrong': '', 'right': 'ذمم تجارية مدينة', 'en': 'Trade receivables', 'except': []},
    # learned from Al Watnya Concrete 2025 (نسخة ٣٩)
    {'wrong': 'السحب على المكشوف من البنوك', 'right': 'بنك سحب على المكشوف', 'en': 'Bank overdraft', 'except': []},
    {'wrong': 'السحب على المكشوف من البنك', 'right': 'بنك سحب على المكشوف', 'en': '', 'except': []},
    {'wrong': 'الفائدة على', 'right': 'الفوائد على', 'en': '', 'except': []},
    {'wrong': 'اتفاقيات الإيجار', 'right': 'عقود الإيجار', 'en': '', 'except': []},
    {'wrong': 'الإنهاءات', 'right': 'الإستبعادات', 'en': '', 'except': []},
    {'wrong': 'تكلفة السلع المباعة', 'right': 'تكلفة البضاعة المباعة', 'en': 'Cost of goods sold', 'except': []},
    {'wrong': '', 'right': 'القروض والتمويلات', 'en': 'Loans and borrowings', 'except': []},
]
HOUSE_VER = 39


def _clean(e):
    ex = e.get('except') or []
    if isinstance(ex, str):
        ex = [x for x in re.split(r'[،,\n]+', ex)]
    out = {'wrong': ' '.join(str(e.get('wrong') or '').split()), 'right': ' '.join(str(e.get('right') or '').split()),
           'en': ' '.join(str(e.get('en') or '').split()), 'except': [' '.join(x.split()) for x in ex if x and x.strip()]}
    if e.get('scope') == 'tables':
        out['scope'] = 'tables'
    return out


def _migrate(d):
    """one-time upgrades of a saved dictionary; returns (entries, changed)"""
    ents = [_clean(e) for e in d.get('entries', [])]
    ver = d.get('house', 0)
    if ver >= HOUSE_VER:
        return ents, False
    for e in ents:                                   # the 4 default balance-sheet words: tables only
        if e['wrong'] in TABLE_ONLY and 'scope' not in e:
            e['scope'] = 'tables'
            if e['wrong'] in ('أصول', 'أصل'):
                e['except'] += [x for x in _ROU if x not in e['except']]
    have_w = {e['wrong'] for e in ents if e['wrong']}
    have_en = {e['en'].lower() for e in ents if e['en']}
    for h in HOUSE:                                  # add house terms he didn't already set himself
        if (h['wrong'] and h['wrong'] in have_w) or (not h['wrong'] and h['en'].lower() in have_en):
            continue
        ents.append(_clean(h))
    return ents, True


def load():
    try:
        d = json.load(open(PATH, encoding='utf-8'))
        ents, changed = _migrate(d)
        if changed:
            ents = save(ents)
        return [e for e in ents if e['right']]
    except FileNotFoundError:
        return save(DEFAULT + HOUSE)
    except Exception:
        return [_clean(e) for e in DEFAULT + HOUSE]


def save(entries):
    os.makedirs(APPDIR, exist_ok=True)
    ents = [e for e in (_clean(x) for x in entries) if e['right'] and (e['wrong'] or e['en'])]
    tmp = PATH + '.tmp'
    json.dump({'entries': ents, 'house': HOUSE_VER}, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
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

    def apply(self, text, in_table=None):
        """in_table: True/False where known; rules with scope 'tables' skip ordinary paragraphs"""
        if not text or not text.strip():
            return text
        for e, pats, exc in self.rules:
            if e.get('scope') == 'tables' and in_table is False:
                continue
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
    avoid = {e['wrong'] + (' (في البيانات المالية والجداول فقط؛ في السياسات المحاسبية اكتب «الأصل/الالتزام»)' if e.get('scope') == 'tables' else ''): e['right']
             for e in entries if e['wrong']}
    return en, avoid
