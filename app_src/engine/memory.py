# -*- coding: utf-8 -*-
"""What the program learns from delivered reports (kept in %APPDATA%\\Targama, survives updates).

1) Your wording: every paragraph you changed before final delivery is remembered as
   "the program wrote X -> you made it Y". Next time the program writes X again (numbers may differ),
   it puts Y with the new numbers, highlighted yellow for review.
2) Templates by company: the final file of each company is kept, keyed by the commercial-register number
   (or the Arabic name), and offered as the template when the same company comes again."""
import datetime, difflib, json, os, re, shutil

from .learn import paragraphs, original_of

BASE = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Targama')
MEM = os.path.join(BASE, 'memory.json')
TPL_DIR = os.path.join(BASE, 'templates')
TPL_IDX = os.path.join(TPL_DIR, 'index.json')
NUM = re.compile(r'\(?[\d٠-٩][\d٠-٩,٬.]*\)?')
MAX_PARAS = 3000


def _load(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=0)
    from .dictionary import replace_file          # retries: Windows can hold the file for a moment (نسخة ٥١)
    replace_file(tmp, p)


def norm(t):
    return NUM.sub('#', ' '.join((t or '').split()))


def nums(t):
    return NUM.findall(t or '')


# ---------------- 1) your wording ----------------
def learn_wording(docx_path, orig=None):
    """compare the program's untouched output with the user's edited file; remember changed paragraphs"""
    o = orig or original_of(docx_path)
    if not o:
        return 0
    a, b = paragraphs(o), paragraphs(docx_path)
    mem = _load(MEM, {'paras': {}})
    paras = mem.setdefault('paras', {})
    n = 0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'replace' or (i2 - i1) != (j2 - j1):
            continue                                   # only one-to-one paragraph changes
        for pa, pb in zip(a[i1:i2], b[j1:j2]):
            if len(pa.split()) < 3 or norm(pa) == norm(pb):
                continue                               # too short, or only numbers changed (that's data, not wording)
            if difflib.SequenceMatcher(None, pa, pb).ratio() < 0.35:
                continue                               # a different paragraph, not an edit of this one
            paras[norm(pa)] = {'before': pa, 'after': pb, 'date': datetime.date.today().isoformat(),
                               'n': paras.get(norm(pa), {}).get('n', 0) + 1}
            n += 1
    if len(paras) > MAX_PARAS:                         # keep the most recent
        for k in sorted(paras, key=lambda k: paras[k]['date'])[:len(paras) - MAX_PARAS]:
            paras.pop(k)
    _save(MEM, mem)
    return n


def _refill(cur, before, after):
    """put the current paragraph's numbers into the remembered wording"""
    cn, bn, an = nums(cur), nums(before), nums(after)
    if not an:
        return after
    if len(cn) == len(bn) == len(an):
        it = iter(cn)
        return NUM.sub(lambda m: next(it), after)
    return None                                        # numbers moved around: leave it to the user


def apply_wording(E, log=print, chk=None):
    """replace paragraphs the user rewrote before; returns count"""
    paras = _load(MEM, {}).get('paras') or {}
    if not paras:
        return 0
    from .docx_edit import W
    n = 0
    for p in list(E.body.iter(W('p'))):
        t = ' '.join(E.text(p).split())
        if len(t.split()) < 3:
            continue
        m = paras.get(norm(t))
        if not m:
            continue
        new = _refill(t, m['before'], m['after'])
        if new and chk and new != t:
            new = chk(t, new)                 # نسخة ٥٢: not the same as the English -> left, shown to him first
        if new and new != t:
            E.set_par(p, new, mode='diff')
            n += 1
    if n:
        log('صياغتك المحفوظة: اتطبقت على %d فقرة (متعلّمة بالأصفر).' % n)
    return n


def wording_count():
    return len(_load(MEM, {}).get('paras') or {})


def forget_wording(key=None):
    mem = _load(MEM, {})
    if key is None:
        mem['paras'] = {}
    else:
        (mem.get('paras') or {}).pop(key, None)
    _save(MEM, mem)


def wording_list():
    paras = _load(MEM, {}).get('paras') or {}
    return [dict(v, key=k) for k, v in sorted(paras.items(), key=lambda kv: kv[1].get('date', ''), reverse=True)]


# ---------------- 2) templates by company ----------------
def _key(company):
    cr = re.sub(r'\D', '', str((company or {}).get('cr') or ''))
    if cr:
        return 'cr' + cr
    nm = re.sub(r'\s+', ' ', str((company or {}).get('name_ar') or '')).strip()
    nm = re.sub('[إأآا]', 'ا', nm).replace('ة', 'ه').replace('ى', 'ي')
    return ('n_' + re.sub(r'[^\w]+', '_', nm)) if nm else ''


YEAR = re.compile(r'(?:31|٣١)\s*(?:ديسمبر|مارس|يونيو|سبتمبر)\s*((?:19|20)\d\d|[١٢][٠٩][٠-٩][٠-٩])')


def year_of(docx_path):
    try:
        m = YEAR.search(' '.join(paragraphs(docx_path)[:40]))
        return m.group(1).translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')) if m else ''
    except Exception:
        return ''


def save_template(final_docx, company, report='', year=''):
    k = _key(company)
    if not k:
        return None
    os.makedirs(TPL_DIR, exist_ok=True)
    dst = os.path.join(TPL_DIR, k + '.docx')
    shutil.copyfile(final_docx, dst)
    idx = _load(TPL_IDX, {})
    idx[k] = {'name_ar': (company or {}).get('name_ar') or '', 'cr': (company or {}).get('cr') or '',
              'file': os.path.basename(dst), 'report': report, 'date': datetime.date.today().isoformat(),
              'year': year or year_of(dst)}
    _save(TPL_IDX, idx)
    return idx[k]


def _nm(s):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', str(s or ''))
    s = re.sub('[إأآ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي')
    s = re.sub(r'ذ\s*\.?\s*م\s*\.?\s*م|ش\s*\.?\s*م\s*\.?\s*[قخ]|ذات مسؤوليه محدوده|[()\[\].,«»"]', ' ', s)
    w = [x[2:] if x.startswith('ال') and len(x) > 4 else x for x in s.split()]
    return ' '.join(x for x in w if x not in ('شركه', 'ال', 'و'))


def find_template(company):
    """-> (path, info) or (None, None). Matches on CR number first, then the Arabic name (also when it is written
    a little differently: «شركة مطعم بيت الوالدة ذ.م.م» = «مطعم بيت الوالده»)."""
    idx = _load(TPL_IDX, {})
    cand = []
    for k in (_key({'cr': (company or {}).get('cr')}), _key({'name_ar': (company or {}).get('name_ar')})):
        if k and k in idx:
            cand.append(k)
    want = _nm((company or {}).get('name_ar'))
    if not cand and len(want) >= 4:
        best = None
        for k, v in idx.items():
            r = difflib.SequenceMatcher(None, want, _nm(v.get('name_ar'))).ratio()
            if r >= 0.88 and (best is None or r > best[0]):
                best = (r, k)
        if best:
            cand.append(best[1])
    for k in cand:
        p = os.path.join(TPL_DIR, idx[k]['file'])
        if os.path.exists(p):
            return p, dict(idx[k], key=k)
    return None, None


def template_by_key(k):
    info = _load(TPL_IDX, {}).get(k)
    if info:
        p = os.path.join(TPL_DIR, info['file'])
        if os.path.exists(p):
            return p
    return None


def company_of_register(cr_pdf):
    from . import register
    rg = register.read(cr_pdf)
    return {'name_ar': rg.get('name_ar') or '', 'cr': rg.get('cr_number') or ''}
