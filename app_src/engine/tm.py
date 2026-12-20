# -*- coding: utf-8 -*-
"""ذاكرة الترجمة (نسخة ٤٢): an English paragraph that was translated and approved before is not sent to Claude again.

His rule: reuse only when the English paragraph is EXACTLY the same text (only spaces / line breaks may differ).
Any other difference (a number, a date, a name, one word) -> the paragraph goes to Claude as usual.

Kept in %APPDATA%\\Targama\\tm.json (survives updates, goes in the backup):
    {"items": {"<English paragraph>": {"ar": "<approved Arabic>", "date": "...", "src": "<report>", "n": 3}}}

How a run uses it:
  - the English report is split into paragraphs E1, E2, ... (pdftext.units)
  - E12 in the memory, and its approved Arabic is word for word a paragraph of the template (P34):
        the message says "[E12 = P34]" instead of the English, P34 goes as {"id":"P34","known":"E12"},
        and P34 stays exactly as it is (no edit/delete accepted on it).
  - E12 in the memory but not in the template: "[E12 ✓] «first words…»" — Claude writes "text":"=E12"
        and the program puts the saved Arabic itself (Claude doesn't write the translation).
  - everything else is sent in full, as before.
نسخة ٥٧ — two more ways to find a saved paragraph, after the exact one:
  - the same text where only the spaces differ (some PDFs lose the spaces between words);
  - "slots" in tm.json: the same text where only the company name, dates, years and amounts differ (slots.py).
    The program puts this report's values in the saved Arabic.
How it fills: Claude marks each edit/insert with "en":["E12"] and lists unchanged template paragraphs in
"same":{"P34":["E12"]}. Those pairs are kept with the report (.targama/tm_pending.json) and enter the memory
only from the report you deliver (تسليم نهائي) or the approved final (علّمه من المعتمدة) — with your corrections."""
import datetime, difflib, json, os, re

from . import memory, slots

BASE = memory.BASE
TM = os.path.join(BASE, 'tm.json')
PENDING = 'tm_pending.json'
MIN_WORDS_STORE = 4        # shorter English lines (headings) are not stored
MIN_WORDS_USE = 8          # shorter paragraphs are cheaper to send than to mark
MAX_ITEMS = 30000
REF = re.compile(r'^\s*=\s*(E\d+(?:\s*\+\s*E\d+)*)\s*$')


def key(en):
    """exact text; only whitespace / line breaks (and a word split at a line end) don't count"""
    t = ' '.join((en or '').split())
    return re.sub(r'(?<=[a-z])- (?=[a-z])', '', t)


def ar_norm(t):
    return ' '.join((t or '').split())


def _ar_same(t):
    """to find the saved Arabic in the template: tatweel and the space before a mark don't count"""
    return re.sub(r'\s+([.,،:؛;)])', r'\1', ar_norm(t).replace('ـ', ''))


def load():
    return memory._load(TM, {'items': {}}).get('items') or {}


def load_slots():
    return memory._load(TM, {}).get('slots') or {}


def count():
    m = memory._load(TM, {})
    return len(m.get('items') or {}) + len(m.get('slots') or {})


def clear():
    memory._save(TM, {'items': {}, 'slots': {}})


def _span_ids(span):
    return '+'.join(u['id'] for u in span)


def prepare(units, template_pars):
    """units: pdftext.units(); template_pars: [(pid, text)] in document order.
    -> plan dict (json-safe, saved with the no-key answers so a resumed run uses the same plan):
       {'same': {span_id: pid}, 'have': {span_id: arabic}, 'ar': {span_id: arabic}, 'spans': {first_id: span_id},
        'skip': [ids inside a span after the first], 'stat': {...}}"""
    items, slotted = load(), load_slots()
    squashed = {slots.squash(k): v for k, v in items.items()}
    co_en = slots.company_en(units)
    plan = {'same': {}, 'have': {}, 'spans': {}, 'skip': [], 'stat': {'units': 0, 'same': 0, 'have': 0, 'slot': 0}, 'co_en': co_en}
    prose = [u for u in units if u.get('id')]
    plan['stat']['units'] = len(prose)
    if not (items or slotted) or not prose:
        return plan
    by_text = {}
    for pid, t in template_pars:
        by_text.setdefault(_ar_same(t), []).append(pid)
    used, last_i = set(), -1
    order = {pid: i for i, (pid, _t) in enumerate(template_pars)}
    i = 0
    while i < len(prose):
        hit = None
        for n in (3, 2, 1):                       # a paragraph my split cut in two (or three) is joined first
            span = prose[i:i + n]
            if len(span) < n:
                continue
            k = key(' '.join(u['text'] for u in span))
            if len(k.split()) < MIN_WORDS_USE and len(k) < 55:      # words may be stuck together
                continue
            e = items.get(k) or squashed.get(slots.squash(k))
            if e:
                hit = (span, e['ar'])
                break
            sk, vals = slots.skeleton(k, co_en)
            e = slotted.get(sk)
            if e:
                hit = (span, slots.fill(e['ar'], vals))
                plan['stat']['slot'] += len(span)
                break
        if not hit:
            i += 1
            continue
        span, ar = hit
        sid = _span_ids(span)
        cands = [p for p in by_text.get(_ar_same(ar), []) if p not in used]
        after = [p for p in cands if order[p] > last_i]
        pid = (after or cands or [None])[0]
        if pid:
            used.add(pid); last_i = order[pid]
            plan['same'][sid] = pid
            plan['stat']['same'] += len(span)
        else:
            plan['have'][sid] = ar
            plan['stat']['have'] += len(span)
        plan['spans'][span[0]['id']] = sid
        plan['skip'] += [u['id'] for u in span[1:]]
        i += len(span)
    return plan


def known_pids(plan):
    return {pid: sid for sid, pid in (plan or {}).get('same', {}).items()}


def pdf_text(units, plan):
    """the English report for the message: known paragraphs replaced by a short mark"""
    plan = plan or {}
    spans, skip = plan.get('spans') or {}, set(plan.get('skip') or [])
    same, have = plan.get('same') or {}, plan.get('have') or {}
    out, page = [], None
    for u in units:
        if u['page'] != page:
            page = u['page']
            out.append('[صفحة %d]' % page)
        uid = u.get('id')
        if uid is None:
            out.append(u['text']); continue
        if uid in skip:
            continue
        sid = spans.get(uid)
        if sid and sid in same:
            out.append('[%s = %s] «%s…»' % (sid, same[sid], ' '.join(u['text'].split()[:6])))
        elif sid and sid in have:
            out.append('[%s ✓] «%s…»' % (sid, ' '.join(u['text'].split()[:10])))
        else:
            out.append('[%s] %s' % (uid, u['text']))
    return '\n'.join(out)


RULE = '''
11. ذاكرة الترجمة: كل فقرة إنجليزي في الـPDF لها رقم مثل [E12].
- "[E12 = P34] «…»": الفقرة دي ترجمتها المعتمدة هي فقرة القالب P34 حرفياً. P34 جاهزة: لا تعدّلها ولا تحذفها ولا تذكرها في ops. عناصر القالب اللي فيها "known" كده.
- "[E12 ✓] «…»": ترجمتها المعتمدة محفوظة عند البرنامج. لو هتضيفها أو تعدّل فقرة لتبقى هي، اكتب "text":"=E12" بدل الترجمة (البرنامج يحط النص).
- في كل edit و insert_par أضف "en":["E12"] بأرقام فقرات الـPDF اللي النص ترجمتها (أكتر من رقم لو الفقرة متقسمة).
- فقرات القالب اللي سبتها زي ما هي لأنها ترجمة فقرة في الـPDF: اذكرها في الرد "same":{"P12":["E3"]}.'''


def resolve(text, plan):
    """"=E12" -> the saved Arabic (None if the mark is unknown); any other text as it is"""
    m = REF.match(str(text or ''))
    if not m:
        return text
    sid = re.sub(r'\s+', '', m.group(1))
    ar = ((plan or {}).get('have') or {}).get(sid)
    if ar and '{CO}' in ar:                    # the company's Arabic name is known only after message 1
        co = (plan or {}).get('co_ar') or ''
        return slots.fill(ar, {}, co) if co else None
    return ar


def ref_ids(text):
    m = REF.match(str(text or ''))
    return re.sub(r'\s+', '', m.group(1)).split('+') if m else None


# ---------------- pairs of this run -> pending, then -> the memory ----------------
def save_pending(out_dir, pairs, units, el_text, alive, report='', co_ar=''):
    """pairs: [(['E12', ...], element)]. Kept next to the report until delivery/approval."""
    txt = {u['id']: u['text'] for u in units if u.get('id')}
    seen, rows = set(), []
    for ids, el in pairs:
        ids = [i for i in (ids or []) if i in txt]
        if not ids or el is None or not alive(el):
            continue
        en = key(' '.join(txt[i] for i in ids))
        ar = ar_norm(el_text(el))
        if len(en.split()) < MIN_WORDS_STORE or not ar or (en, ar) in seen or not _sizes_fit(en, ar):
            continue
        seen.add((en, ar))
        rows.append({'en': en, 'ar': ar})
    d = os.path.join(out_dir, '.targama')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, PENDING), 'w', encoding='utf-8') as f:
        json.dump({'report': report, 'pairs': rows, 'co_en': slots.company_en(units), 'co_ar': co_ar}, f, ensure_ascii=False)
    return len(rows)


def _sizes_fit(en, ar):
    """the Arabic is the whole paragraph, not a piece of it (or more than it): Arabic runs about 0.6-1.3 of
    the English words, so a pair far outside that is a wrong pairing and is not kept"""
    e, a = len(en.split()), len(ar.split())
    return e > 0 and 0.45 <= a / e <= 1.8


def _final_map(a, b):
    """program's paragraph index -> the same paragraph in the delivered/approved file (unchanged or edited)"""
    m = {}
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                m[i1 + k] = b[j1 + k]
        elif tag == 'replace' and i2 - i1 == j2 - j1:
            for k in range(i2 - i1):
                if difflib.SequenceMatcher(None, a[i1 + k], b[j1 + k], autojunk=False).ratio() >= 0.6:
                    m[i1 + k] = b[j1 + k]
    return m


def learn(final_docx, orig=None, run_dir=None):
    """add this report's English -> Arabic pairs, with the Arabic as it is in the delivered/approved file.
    -> number of paragraphs added or updated"""
    from .learn import paragraphs, original_of
    run_dir = run_dir or os.path.dirname(final_docx)
    pend = memory._load(os.path.join(run_dir, '.targama', PENDING), {})
    pairs = pend.get('pairs') or []
    orig = orig or original_of(os.path.join(run_dir, 'x.docx'))
    if not pairs or not orig:
        return 0
    a, b = paragraphs(orig), paragraphs(final_docx)
    fm = _final_map(a, b)
    where = {}
    for i, t in enumerate(a):
        where.setdefault(ar_norm(t), []).append(i)
    mem = memory._load(TM, {'items': {}})
    items = mem.setdefault('items', {})
    today, n = datetime.date.today().isoformat(), 0
    for p in pairs:
        idx = where.get(p['ar']) or []
        if not idx:
            continue
        i = idx.pop(0)
        ar = fm.get(i)
        if not ar or '(تتمة)' in ar or not _sizes_fit(p['en'], ar):
            continue
        sl = slots.make(p['en'], ar, pend.get('co_en') or '', pend.get('co_ar') or '')
        if sl and slots.TOK.search(sl[0]):
            mem.setdefault('slots', {})[sl[0]] = {'ar': sl[1], 'date': today, 'src': pend.get('report') or ''}
        old = items.get(p['en'])
        if old and old.get('ar') == ar:
            continue
        items[p['en']] = {'ar': ar, 'date': today, 'src': pend.get('report') or '', 'n': (old or {}).get('n', 0) + 1}
        n += 1
    if len(items) > MAX_ITEMS:
        for k in sorted(items, key=lambda k: items[k].get('date', ''))[:len(items) - MAX_ITEMS]:
            items.pop(k)
    memory._save(TM, mem)
    return n
