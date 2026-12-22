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
نسخة ٥٨ — «شبه المحفوظ»: a paragraph that is nearly a saved one goes to Claude WITH his approved Arabic and the
difference; Claude answers "~E12" and only the words to change, and the program changes them in his wording.
Still his rule: nothing that differs is put in without Claude, and it is shown in the review like any edit.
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
    plan = {'same': {}, 'have': {}, 'spans': {}, 'skip': [], 'stat': {'units': 0, 'same': 0, 'have': 0, 'slot': 0, 'near': 0}, 'near': {}, 'co_en': co_en}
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
    try:
        _find_near(plan, prose, items, slotted, co_en)
    except Exception:                          # only a saving: without it the paragraphs go in full, as before
        plan['near'] = {}; plan['stat']['near'] = 0
    return plan


NEAR = 0.85                # below this it is a different paragraph: translated from the English
NEAR_FULL = 0.93           # below this the whole English goes with it, not only the difference
MIN_NEAR = 60              # letters
NEAR_REF = re.compile(r'^\s*~\s*(E\d+(?:\s*\+\s*E\d+)*)\s*$')


def _find_near(plan, prose, items, slotted, co_en):
    done = set(plan['skip']) | set(plan['spans'])
    cands = []
    for k, v in items.items():
        if len(k) > MIN_NEAR:
            cands.append((slots.squash(k).lower(), k, v['ar'], None))
    for sk, v in slotted.items():
        if v.get('en') and len(sk) > MIN_NEAR:
            cands.append((sk.lower(), v['en'], v['ar'], slots.TOK.findall(sk)))
    sm = difflib.SequenceMatcher(autojunk=False)
    for u in prose:
        if u['id'] in done:
            continue
        en = key(u['text'])
        plain, (sk, vals) = slots.squash(en).lower(), slots.skeleton(en, co_en)
        if len(plain) < MIN_NEAR or len(re.findall(r'[a-z]', plain)) < .6 * len(plain):
            continue
        best, hit, toks = NEAR, None, sorted(slots.TOK.findall(sk))
        for s, old, ar, t in cands:
            if t is not None and sorted(t) != toks:
                continue                       # blanks must match, or a value of the old report could stay
            mine = plain if t is None else sk.lower()
            if not .8 < len(s) / len(mine) < 1.25:
                continue
            sm.set_seqs(s, mine)
            if sm.real_quick_ratio() <= best or sm.quick_ratio() <= best:
                continue
            r = sm.ratio()
            if r > best:
                best, hit = r, (old, ar, t)
        if not hit:
            continue
        old, ar, t = hit
        new = en if t is None else slots.mark(en, co_en)
        d = differences(old, new)
        if t is not None:
            ar = slots.fill(ar, vals)
            d = [(o, slots.fill_en(n, en, co_en)) for o, n in d]
        if len(d) > 8:
            continue
        plan['near'][u['id']] = {'ar': ar, 'diff': d, 'en': en if best < NEAR_FULL else ''}
        plan['stat']['near'] += 1


def differences(old, new):
    """[(old words, new words)] with a word before and after; spaces and capital letters don't count"""
    def flat(t):
        ch, wd = [], []
        for w, m in enumerate(re.finditer(r'\S+', t)):
            for c in slots.squash(m.group()).lower():
                ch.append(c); wd.append(w)
        return ''.join(ch), wd, t.split()
    a, wa, A = flat(old)
    b, wb, B = flat(new)
    spans = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal' or not a or not b:
            continue
        f = lambda w, x, y: (w[min(max(x - 1, 0), len(w) - 1)], w[min(y, len(w) - 1)] + 1)
        s = f(wa, i1, i2) + f(wb, j1, j2)
        if spans and (s[0] <= spans[-1][1] or s[2] <= spans[-1][3]):
            p = spans[-1]
            spans[-1] = (p[0], max(p[1], s[1]), p[2], max(p[3], s[3]))
        else:
            spans.append(s)
    return [(' '.join(A[p:q]), ' '.join(B[r:s])) for p, q, r, s in spans]


def near_ids(text):
    m = NEAR_REF.match(str(text or ''))
    return re.sub(r'\s+', '', m.group(1)) if m else None


def resolve_near(sid, fix, plan):
    """-> (text, None) or (text, why it needs his eyes) or (None, why)"""
    e = ((plan or {}).get('near') or {}).get(sid)
    if not e:
        return None, 'الرقم %s مش معروف' % sid
    ar, bad = ar_norm(e['ar']), None
    for f in fix if isinstance(fix, list) else []:
        if not isinstance(f, (list, tuple)) or len(f) != 2:
            bad = 'فيه تعديل مكتوب بشكل غير مفهوم'; continue
        old, new = ar_norm(str(f[0])), ar_norm(str(f[1]))
        if old and ar.count(old) == 1:
            ar = ' '.join(ar.replace(old, new).split())
        elif old != new:
            bad = 'التعديل «%s ← %s» ما اتطبقش' % (old[:40], new[:40])
    if not fix and e.get('diff') and not bad:
        bad = 'Claude ما غيّرش فيها حاجة رغم إن الإنجليزي فيه فرق («%s» بقت «%s»)' % (e['diff'][0][0][:40], e['diff'][0][1][:40])
    if '{CO}' in ar:
        co = (plan or {}).get('co_ar') or ''
        if not co:
            return None, 'اسم الشركة مش معروف'
        ar = slots.fill(ar, {}, co)
    return ar, bad


def known_pids(plan):
    return {pid: sid for sid, pid in (plan or {}).get('same', {}).items()}


def pdf_text(units, plan):
    """the English report for the message: known paragraphs replaced by a short mark"""
    plan = plan or {}
    spans, skip = plan.get('spans') or {}, set(plan.get('skip') or [])
    same, have, near = plan.get('same') or {}, plan.get('have') or {}, plan.get('near') or {}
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
        elif uid in near:
            n = near[uid]
            out.append('[%s ≈] «%s» المحفوظ: «%s» الفرق: %s' % (
                uid, n['en'] or ' '.join(u['text'].split()[:8]) + '…', n['ar'],
                '؛ '.join('«%s» ← «%s»' % (o, w) for o, w in n['diff']) or 'شكل الحروف بس'))
        else:
            out.append('[%s] %s' % (uid, u['text']))
    return '\n'.join(out)


RULE = '''
11. ذاكرة الترجمة: كل فقرة إنجليزي في الـPDF لها رقم مثل [E12].
- "[E12 = P34] «…»": الفقرة دي ترجمتها المعتمدة هي فقرة القالب P34 حرفياً. P34 جاهزة: لا تعدّلها ولا تحذفها ولا تذكرها في ops. عناصر القالب اللي فيها "known" كده.
- "[E12 ✓] «…»": ترجمتها المعتمدة محفوظة عند البرنامج. لو هتضيفها أو تعدّل فقرة لتبقى هي، اكتب "text":"=E12" بدل الترجمة (البرنامج يحط النص).
- "[E13 ≈] «…» المحفوظ: «…» الفرق: «قبل» ← «بعد»": فقرة شبه فقرة ترجمتها معتمدة. «المحفوظ» ترجمة النص قبل الفرق، و«بعد» هو المكتوب في التقرير ده. لما تضيفها أو تعدّل فقرة لتبقى هي، اكتب "text":"~E13" ومعاها "fix":[["كلام من المحفوظ حرفياً","البديل"]] للي يتغير بس، من غير ما تعيد كتابة الفقرة. الكلام القديم لازم يكون موجود في المحفوظ مرة واحدة بس (زوّد كلمة جنبه لو متكرر)، وللإضافة كرر الكلمة اللي قبلها ومعاها الجديد. لو الفرق مش بيغيّر العربي اكتب "fix":[["",""]]. {CO} هو اسم الشركة، سيبه زي ما هو. لو الفرق كبير اكتب الترجمة كاملة عادي.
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
    seen, rows, every = set(), [], []
    for ids, el in pairs:
        ids = [i for i in (ids or []) if i in txt]
        if not ids or el is None or not alive(el):
            continue
        en = key(' '.join(txt[i] for i in ids))
        ar = ar_norm(el_text(el))
        if ar and len(en.split()) >= MIN_WORDS_STORE:
            every.append({'en': en, 'ar': ar})           # for «فحص المعنى»: also the pairs too uneven to learn from
        if len(en.split()) < MIN_WORDS_STORE or not ar or (en, ar) in seen or not _sizes_fit(en, ar):
            continue
        seen.add((en, ar))
        rows.append({'en': en, 'ar': ar})
    d = os.path.join(out_dir, '.targama')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, PENDING), 'w', encoding='utf-8') as f:
        json.dump({'report': report, 'pairs': rows, 'all': every, 'co_en': slots.company_en(units), 'co_ar': co_ar}, f, ensure_ascii=False)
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
            mem.setdefault('slots', {})[sl[0]] = {'ar': sl[1], 'en': slots.mark(p['en'], pend.get('co_en') or ''), 'date': today, 'src': pend.get('report') or ''}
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
