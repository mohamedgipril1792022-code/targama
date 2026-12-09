# -*- coding: utf-8 -*-
"""مكتبة المعتمدات (نسخة ٤٠): the user's old approved Arabic reports, uploaded once.

- each one becomes the template of its company (matched next time by the company name on the register,
  even when written a little differently), so next year starts from his own approved report;
- every paragraph in them is «approved wording»: in the review, items whose text is already approved wording
  (only the numbers changed) go to the end when the review is sorted by importance."""
import datetime
import hashlib
import os
import re
import shutil

from . import memory
from .learn import paragraphs, to_docx

BASE = memory.BASE
LIB = os.path.join(BASE, 'library')
IDX = os.path.join(LIB, 'index.json')
STD = os.path.join(LIB, 'standard.json')
COMP = re.compile(r'(شركة|مؤسسة|مجموعة|مطعم|مكتب|مصنع)|ذ\s*\.?\s*م\s*\.?\s*م|ش\s*\.?\s*م\s*\.?\s*[قخ]|W\.?L\.?L', re.I)


def std_key(t):
    t = memory.NUM.sub('#', t or '')
    t = re.sub(r'[ً-ْـ‌-‏]', '', t)
    t = re.sub('[إأآ]', 'ا', t).replace('ة', 'ه').replace('ى', 'ي')
    return ' '.join(re.sub(r'[^\w#]+', ' ', t).split())


def cover_name(paras):
    for t in paras[:15]:
        if 4 <= len(t) <= 120 and COMP.search(t) and not t.startswith(('إلى', 'الى', 'السادة')):
            return t.strip()
    return ''


def add(path, fname):
    """an approved report (.doc/.docx) -> its entry"""
    os.makedirs(LIB, exist_ok=True)
    tmp = os.path.join(LIB, '_in')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        src = os.path.join(tmp, 'in' + os.path.splitext(fname)[1].lower())
        shutil.copyfile(path, src)
        docx_path = to_docx(src, tmp)
        paras = paragraphs(docx_path)
        if len(paras) < 30:
            raise RuntimeError('الملف ده قصير قوي، مش شبه تقرير مدقق.')
        name = cover_name(paras) or os.path.splitext(fname)[0]
        year = memory.year_of(docx_path)
        h = hashlib.sha1(open(docx_path, 'rb').read()).hexdigest()[:12]
        idx = memory._load(IDX, {})
        if h in idx:
            return dict(idx[h], id=h, dup=True)
        dst = os.path.join(LIB, h + '.docx')
        shutil.move(docx_path, dst)
        # the company template: the newest year wins
        tpl_p, tpl_i = memory.find_template({'name_ar': name})
        newer = not tpl_i or (year and year >= (tpl_i.get('year') or memory.year_of(tpl_p) or '0'))
        tpl = None
        if newer:
            tpl = memory.save_template(dst, {'name_ar': name}, 'من مكتبة المعتمدات' + (' ' + year if year else ''), year=year)
        std = memory._load(STD, {})
        for t in set(paras):
            if len(t.split()) >= 4:
                k = std_key(t)
                std[k] = std.get(k, 0) + 1
        memory._save(STD, std)
        idx[h] = {'name_ar': name, 'year': year, 'file': fname, 'paras': len(paras),
                  'date': datetime.date.today().isoformat(), 'template': bool(tpl)}
        memory._save(IDX, idx)
        return dict(idx[h], id=h)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def add_paras(docx_path):
    """an approved final learned through «علّمه من المعتمدة»: its wording counts as approved too"""
    std = memory._load(STD, {})
    for t in set(paragraphs(docx_path)):
        if len(t.split()) >= 4:
            k = std_key(t)
            std[k] = std.get(k, 0) + 1
    memory._save(STD, std)


def items():
    idx = memory._load(IDX, {})
    return sorted((dict(v, id=k) for k, v in idx.items()), key=lambda x: (x.get('name_ar', ''), x.get('year', '')))


def remove(i):
    idx = memory._load(IDX, {})
    if i in idx:
        idx.pop(i)
        memory._save(IDX, idx)
        try:
            os.remove(os.path.join(LIB, i + '.docx'))
        except OSError:
            pass
    return len(idx)


def standard():
    return memory._load(STD, {})


# ---------------- the nearest report when the company has none of its own (نسخة ٤١) ----------------
# what a report is made of: the notes it has. Each concept: (Arabic name for the user, English pattern, Arabic pattern)
CONCEPTS = [
    ('ممتلكات ومعدات', r'property,?\s*(?:plant|and)\s*(?:and\s*)?equipment', r'(?:الممتلكات|ممتلكات)\s*(?:و\s*|,\s*)?(?:الآلات|الالات|الات|الآلات)?\s*و?\s*(?:المعدات|معدات)'),
    ('حق الاستخدام', r'right[\s-]*of[\s-]*use', r'حق\s*(?:ال)?استخدام'),
    ('مطلوبات الإيجار', r'lease\s*liabilit', r'(?:مطلوبات|التزامات)\s*(?:ال)?إ?ا?يجار'),
    ('المخزون', r'\binventor(?:y|ies)\b', r'(?:ال)?مخزون'),
    ('عقارات استثمارية', r'investment\s*propert', r'(?:ال)?عقارات\s*(?:ال)?استثمارية'),
    ('موجودات غير ملموسة', r'intangible', r'غير\s*(?:ال)?ملموسة'),
    ('الشهرة', r'\bgoodwill\b', r'(?:ال)?شهرة'),
    ('شركات تابعة', r'subsidiar', r'(?:ال)?(?:شركات|شركة)\s*(?:ال)?تابعة'),
    ('شركات زميلة', r'associate|joint\s*venture', r'(?:ال)?(?:شركات|شركة)\s*(?:ال)?زميلة|مشروع\s*مشترك'),
    ('استثمارات مالية', r'financial\s*(?:assets|investments)\s*at\s*fair\s*value|\bFVOCI\b|\bFVTPL\b', r'بالقيمة\s*العادلة\s*من\s*خلال'),
    ('أطراف ذات علاقة', r'related\s*part', r'(?:ال)?أ?ا?طراف\s*(?:ال)?ذات\s*(?:ال)?علاقة'),
    ('ذمم مدينة', r'(?:trade|accounts)\s*(?:and\s*other\s*)?receivable', r'(?:ال)?ذمم\s*(?:ال)?(?:تجارية\s*)?(?:ال)?مدينة'),
    ('ذمم دائنة', r'(?:trade|accounts)\s*(?:and\s*other\s*)?payable', r'(?:ال)?ذمم\s*(?:ال)?(?:تجارية\s*)?(?:ال)?دائنة'),
    ('موجودات العقود', r'contract\s*assets|due\s*from\s*customers', r'موجودات\s*(?:ال)?عقود|مستحق\s*من\s*(?:ال)?عملاء'),
    ('محتجزات', r'retention', r'(?:ال)?محتجزات'),
    ('قروض وتمويلات', r'(?:bank\s*)?(?:borrowings|term\s*loans?|loans?\s*and\s*borrowings|islamic\s*financ|murabaha)', r'(?:ال)?قروض|(?:ال)?تمويلات|مرابحة'),
    ('سحب على المكشوف', r'overdraft', r'(?:ال)?مكشوف'),
    ('نهاية الخدمة', r'end\s*of\s*service', r'نهاية\s*(?:ال)?خدمة'),
    ('ضريبة الدخل', r'income\s*tax', r'ضريبة\s*(?:ال)?دخل'),
    ('رأس المال', r'share\s*capital|\bcapital\b', r'رأس\s*(?:ال)?مال'),
    ('احتياطي قانوني', r'legal\s*reserve', r'(?:ال)?احتياطي?ى?\s*(?:ال)?قانوني?ى?'),
    ('توزيعات أرباح', r'dividend', r'توزيعات\s*(?:ال)?أ?ا?رباح'),
    ('حصص غير مسيطرة', r'non[\s-]*controlling', r'غير\s*(?:ال)?مسيطرة'),
    ('تكلفة المبيعات', r'cost\s*of\s*(?:sales|revenue)', r'تكلفة\s*(?:ال)?(?:مبيعات|إيرادات|ايرادات)'),
    ('إيرادات العقود', r'contract\s*revenue|construction\s*contracts?', r'إ?ا?يرادات\s*(?:ال)?عقود|عقود\s*(?:ال)?إ?ا?نشاء'),
    ('إيرادات إيجار', r'rental\s*income', r'إ?ا?يرادات\s*(?:ال)?إ?ا?يجار'),
    ('مطلوبات محتملة', r'contingent\s*liabilit', r'(?:ال)?مطلوبات\s*(?:ال)?محتملة'),
    ('التزامات رأسمالية', r'capital\s*commitments', r'(?:ال)?التزامات\s*(?:ال)?رأسمالية'),
    ('دفعات مقدمة', r'advances?\s*(?:to|from)\s*(?:suppliers|customers)|advance\s*payments', r'دفعات\s*مقدمة'),
    ('تقارير قطاعية', r'segment\s*(?:information|reporting)', r'(?:ال)?قطاعات?\s*(?:ال)?تشغيلية|(?:ال)?معلومات\s*(?:ال)?قطاعية'),
    ('بيانات موحدة', r'consolidated\s*financial\s*statements', r'(?:ال)?بيانات\s*(?:ال)?مالية\s*(?:ال)?موحدة'),
]
_EN = [(n, re.compile(e, re.I)) for n, e, _a in CONCEPTS]
_AR = [(n, re.compile(a)) for n, _e, a in CONCEPTS]
CACHE = os.path.join(LIB, 'concepts.json')
STOP = set('في من على و أو إلى الى عن مع ال التي الذي لل ب ل'.split())


def _count(rx, text):
    return {n for n, r in rx if len(r.findall(text)) >= 2}       # named twice at least: a real note, not a passing mention


def concepts_en(pdf_path):
    from . import pdftext
    try:
        text = '\n'.join(pdftext.pages(pdf_path))
    except Exception:
        return set()
    return _count(_EN, text) if len(text) > 2000 else set()


def _profile(docx_path):
    """concepts + activity words of one Arabic report (cached by file date)"""
    cache = memory._load(CACHE, {})
    k = os.path.abspath(docx_path)
    st = '%d' % int(os.path.getmtime(docx_path))
    if k in cache and cache[k].get('t') == st:
        return set(cache[k]['c']), set(cache[k]['a']), cache[k].get('f', '')
    paras = paragraphs(docx_path)
    text = '\n'.join(paras)
    c = _count(_AR, text)
    act = ''
    for i, t in enumerate(paras):
        if re.search(r'(?:ال)?(?:أنشطة|انشطة|نشاط)\s*(?:ال)?(?:رئيسية|رئيسي|الشركة)', t) and len(t) > 30:
            act = t + ' ' + ' '.join(paras[i + 1:i + 3]); break
    a = _words(act)
    f = 'ش.م.ق' if re.search(r'ش\s*\.?\s*م\s*\.?\s*[قخ]', ' '.join(paras[:5])) else ('ذ.م.م' if re.search(r'ذ\s*\.?\s*م\s*\.?\s*م', ' '.join(paras[:5])) else '')
    cache[k] = {'t': st, 'c': sorted(c), 'a': sorted(a), 'f': f}
    memory._save(CACHE, cache)
    return c, a, f


def _words(t):
    t = re.sub('[إأآ]', 'ا', t or '').replace('ة', 'ه').replace('ى', 'ي')
    w = [x[2:] if x.startswith('ال') and len(x) > 4 else x for x in re.findall(r'[ء-ي]{3,}', t)]
    return {x for x in w if x not in STOP}


def candidates(builtin=None):
    """(id, path, name, year) of every report the program could start from"""
    out, seen = [], set()
    for k, v in memory._load(memory.TPL_IDX, {}).items():
        p = os.path.join(memory.TPL_DIR, v.get('file', ''))
        if os.path.exists(p):
            out.append(('T:' + k, p, v.get('name_ar', ''), v.get('year', ''))); seen.add(v.get('name_ar'))
    for x in items():
        p = os.path.join(LIB, x['id'] + '.docx')
        if os.path.exists(p) and not (x.get('template') and x.get('name_ar') in seen):
            out.append(('L:' + x['id'], p, x.get('name_ar', ''), x.get('year', '')))
    if builtin and os.path.exists(builtin):
        out.append(('B:', builtin, 'القالب المدمج (الوفاق)', ''))
    return out


def closest(pdf_path=None, reg=None, builtin=None):
    """the report nearest to the new one: same kind of notes (from the English PDF), same activity and legal form
    (from the register). -> {'id', 'name', 'year', 'score', 'same': [...], 'diff': [...]} or None"""
    want = concepts_en(pdf_path) if pdf_path else set()
    acts = _words(' '.join(a.get('name_ar') or '' for a in (reg or {}).get('activities') or []))
    form = (reg or {}).get('legal_form_ar') or ''
    form = 'ش.م.ق' if re.search(r'مساهمة|ش\s*\.?\s*م\s*\.?\s*[قخ]', form) else ('ذ.م.م' if re.search(r'محدودة|ذ\s*\.?\s*م', form) else '')
    best = None
    for cid, p, name, year in candidates(builtin):
        try:
            c, a, f = _profile(p)
        except Exception:
            continue
        sc = 0.0
        if want:
            sc += 0.65 * len(want & c) / max(1, len(want | c))
        else:
            sc += 0.65 * 0.3
        sc += 0.25 * (len(acts & a) / max(1, min(len(acts), 8)) if acts and a else 0)
        sc += 0.10 * (1 if form and f == form else 0)
        if ('بيانات موحدة' in want) != ('بيانات موحدة' in c) and want:
            sc -= 0.15
        if best is None or sc > best['score'] + 1e-9 or (abs(sc - best['score']) < 1e-9 and year > best['year']):
            best = {'id': cid, 'name': name, 'year': year, 'score': round(sc, 3),
                    'same': sorted(want & c), 'miss': sorted(want - c), 'extra': sorted(c - want)}
    return best


def path_of(cid, builtin=None):
    if cid.startswith('T:'):
        return memory.template_by_key(cid[2:])
    if cid.startswith('L:'):
        p = os.path.join(LIB, os.path.basename(cid[2:]) + '.docx')
        return p if os.path.exists(p) else None
    if cid.startswith('B:'):
        return builtin
    return memory.template_by_key(cid)                 # old form: a company template key
