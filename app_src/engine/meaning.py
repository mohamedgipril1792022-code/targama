# -*- coding: utf-8 -*-
"""«فحص المعنى» (نسخة ٥٨): each English paragraph against the Arabic that now stands for it. No Claude, reads only.

The rules come from the study of his 20 delivered reports: every one of them is a mistake that was really there.
Left out on purpose, because he decided to keep the reports' wording (20-12-2026): the capital definition
(«رأس المال إجماليًا») and the inventory policy without «أيهما أقل»."""
import re

DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩٬٫', '0123456789,.')
AMOUNT = re.compile(r'(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d,])')
PCT = re.compile(r'(\d+(?:\.\d+)?)\s*[%٪]|[%٪]\s*(\d+(?:\.\d+)?)')
EN_NEG = re.compile(r"\b(?:not(?! yet)|never|neither|unable|cannot)\b")
AR_NEG = re.compile(r'(?<![ء-ي])[وفأ]?(?:لا|لم|لن|ليس|ليست|غير|الغير|دون|بدون|عدم|بعدم|لعدم|تعذر|ما لم|انعدام|لاتوجد|لايوجد|لاتزال|لايزال|يتعذر|خالية|خلو|إلغاء|تعفى|معفاة|سالبة|عجز|قبل|نفي|وإلا|استثناء|باستثناء)(?![ء-ي])')
STD = re.compile(r'\b(IAS|IFRS|IFRIC)s?\s*(?:No\.?\s*)?\(?(\d{1,2})\b')


def _n(t):
    t = re.sub('[ًٌٍَُِّْـ]', '', (t or '').translate(DIG))
    return ' '.join(re.sub('[إأآ]', 'ا', t).split())


def problems(en, ar):
    """-> [(lvl, why)] in Arabic"""
    e, a, out = ' '.join((en or '').split()), _n(ar), []
    e = re.sub(r'Notes to the (?:separate )?financial statements', ' ', e)          # a page header inside the paragraph
    e = re.sub(r'(\d\.\d) (\d) ?%', r'\1\2%', e)
    el = e.lower()
    sq = re.sub(r'\s+', '', el)
    err = lambda t: out.append(('err', t))
    warn = lambda t: out.append(('warn', t))

    # the opinion
    if 'opinion' in el:
        q = 'qualifiedopinion' in sq.replace('unqualifiedopinion', '')
        if q and 'تحفظ' not in a:
            err('الإنجليزي «qualified opinion»، والعربي مفيهوش «متحفظ»')
        elif not q and 'qualif' not in el and 'modif' not in el and re.search('متحفظ', a):
            err('العربي فيه «متحفظ»، والفقرة الإنجليزي مفيهاش «qualified»')
    # separate statements
    if re.search(r'separatefinancial|separatestatement', sq) and 'منفصل' not in a:
        err('الإنجليزي «separate»، والعربي مفيهوش «المنفصلة»')
    # year / period
    if re.search(r'(?:for|during)the(?:financial)?year|yearthenended|yearended', sq) and 'period' not in sq \
            and re.search('(?:الفترة المنتهية|للفترة|عن الفترة|خلال الفترة|نهاية الفترة)', a):
        err('الإنجليزي «year»، والعربي «الفترة»')
    # amounts and percentages
    ea, aa = set(AMOUNT.findall(e)), set(AMOUNT.findall(a))
    miss, extra = sorted(ea - aa), sorted(aa - ea)
    plain = re.sub(r'[,\s]', '', a)
    miss = [x for x in miss if x.replace(',', '') not in plain]
    if miss:
        err('المبلغ %s في الإنجليزي ومش في العربي%s' % ('، '.join(miss[:3]), ' (العربي فيه %s)' % '، '.join(extra[:3]) if extra else ''))
    elif extra and ea:
        warn('المبلغ %s في العربي ومش في الإنجليزي' % '، '.join(extra[:3]))
    pc = lambda t: {float(x or y) for x, y in PCT.findall(t)}
    if pc(e) - pc(a) and pc(a):
        err('النسبة %s%% في الإنجليزي ومش في العربي' % '، '.join('%g' % x for x in sorted(pc(e) - pc(a))[:3]))
    # standards: the number, and IAS = معيار المحاسبة / IFRS = معيار إعداد التقارير المالية
    for k, n in dict.fromkeys(STD.findall(e)):
        if not re.search(r'(?<!\d)%s(?!\d)' % n, a):
            err('المعيار %s %s رقمه مش موجود في العربي' % (k, n))
        elif k == 'IAS' and 'محاسبة' not in a and 'IAS' not in ar:
            err('%s %s هو «معيار المحاسبة الدولي»، والعربي كاتبه كمعيار تقارير مالية' % (k, n))
    m = re.search(r'amendedbylawno\.?\(?(\d+)\)?of(\d{4})', sq)
    if m and not re.search(r'(?<!\d)%s(?!\d)' % m.group(1), a) and 'تعديلات' not in a:
        warn('تعديل القانون رقم (%s) لسنة %s مش مذكور في العربي' % m.groups())
    # said the opposite / a negation lost
    if 'therearenocriticalaccounting' in sq and 'ادناه' in a:
        err('الإنجليزي بيقول مفيش تقديرات محاسبية هامة، والعربي بيقول إنها موضحة أدناه')
    elif len(EN_NEG.findall(e)) and not AR_NEG.search(a) and len(e.split()) < 60:
        warn('الإنجليزي فيه نفي (%s)، والعربي مفيهوش نفي واضح' % EN_NEG.search(e).group(0))
    # words that fell out of the Arabic
    if 'shareholders,directorsand' in sq and 'مدير' not in a and 'مجلس الادارة' not in a:
        warn('كلمة «directors» (المديرين) ساقطة من العربي')
    if 'goodsandservicesprovided' in sq and 'الخدمات' not in a:
        warn('كلمة «services» (الخدمات) ساقطة من العربي')
    if 'finalbasicsalary' in sq and 'الاساسي' not in a:
        warn('كلمة «basic» (الراتب الأساسي) ساقطة من العربي')
    if 'accountingpoliciesadoptedbythemanagement' in sq and not re.search('عتمدتها|المعتمدة من', a):
        warn('«السياسات المحاسبية التي اعتمدتها الإدارة» ساقطة من العربي')
    if 'performance' not in sq and re.search('او علي ادائها', a.replace('ى', 'ي')):
        warn('العربي زايد فيه «أو على أدائها»، ومش موجودة في الإنجليزي')
    return out


def check(run_dir, docx_path, orig=None):
    """the report as it is now in Word -> problems for «افحص التقرير». Uses the English/Arabic pairs kept with the run."""
    import os
    from . import tm, memory
    from .learn import paragraphs
    pend = memory._load(os.path.join(run_dir, '.targama', tm.PENDING), {})
    pairs = pend.get('all') or pend.get('pairs') or []
    orig = orig or os.path.join(run_dir, '.targama', 'original.docx')
    if not pairs or not os.path.exists(orig):
        return []
    a, b = paragraphs(orig), paragraphs(docx_path)
    fm, where, out = tm._final_map(a, b), {}, []
    for i, t in enumerate(a):
        where.setdefault(tm.ar_norm(t), []).append(i)
    for p in pairs:
        idx = where.get(p['ar']) or []
        if not idx:
            continue
        ar = fm.get(idx.pop(0) if len(idx) > 1 else idx[0])
        if not ar:
            continue
        for lvl, why in problems(p['en'], ar):
            out.append({'lvl': lvl, 'what': 'المعنى', 'text': '%s. الإنجليزي: «%s…»' % (why, ' '.join(p['en'].split()[:16])),
                        'where': ' '.join(ar.split()[:8]), 'find': [' '.join(ar.split()[:10])]})
    return out[:80]
