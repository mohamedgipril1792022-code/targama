# -*- coding: utf-8 -*-
"""نسخة ٤٩: what is added in the review screen shows at once — in the Word file and on the screen.

- a dictionary word: every place in this report is changed (after the user agrees to the count), changed words
  highlighted yellow; the review items' text is updated too.
- an approved phrase: put in place of the current item's paragraph in Word (changed words yellow).
The Word file must be saved and closed; a copy is kept first in .targama\\قبل_تعديل_المراجعة.docx."""
import difflib, html as H, os, re, shutil

from .docx_edit import Editor, W
from . import dictionary, encheck

TAG = re.compile(r'(<[^>]+>)')


def _check_closed(path):
    try:
        os.rename(path, path)
    except OSError:
        raise RuntimeError('ملف الورد مفتوح في Word. احفظه واقفله، وبعدين دوس تاني.')


def _backup(path):
    d = os.path.join(os.path.dirname(path), '.targama')
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(path, os.path.join(d, 'قبل_تعديل_المراجعة.docx'))


def _save(E, path):
    from .engine import sanitize
    sanitize(E.doc)
    E.doc.save(path)


def _wordcount(old, new):
    ow, nw = old.split(' '), new.split(' ')
    if len(ow) == len(nw):
        return sum(1 for a, b in zip(ow, nw) if a != b)
    return 1


STRUCT = re.compile(r'(<(?!/?mark\b)[^>]+>)')          # table / row / cell / line-break tags
MARK = re.compile(r'<mark class="(\w+)"([^>]*)>|</mark>')


def _keep_labels(old_h, new_h):
    """نسخة ٥٥: the html of a paragraph made again (after a change) keeps the «قاموس» / «صياغتك المعتمدة» of its
    other words: a highlighted word with the same text as a labelled one gets its label back"""
    labs = {}
    for m in re.finditer(r'<mark class="\w+"( [^>]+)>(.*?)</mark>', old_h or ''):
        labs.setdefault(m.group(2), m.group(1))
    if not labs:
        return new_h
    return re.sub(r'<mark class="(\w+)">(.*?)</mark>',
                  lambda m: '<mark class="%s"%s>%s</mark>' % (m.group(1), labs[m.group(2)], m.group(2)) if m.group(2) in labs else m.group(0),
                  new_h or '')


def _label(h, lab):
    """نسخة ٥٤: highlighted words with no source yet get title=«lab» (the tooltip on the review screen)"""
    return re.sub(r'<mark class="(\w+)">', lambda m: '<mark class="%s" title="%s">' % (m.group(1), H.escape(lab)), h or '')


def _chunk_apply(chunk, fn, label=None):
    """one line of an item (text with <mark>s): fn runs on the WHOLE line, so a dictionary phrase that crosses a
    highlighted word («المنتهية <mark>خلال</mark> 31 ديسمبر») still matches (نسخة ٥٢: before, each piece between
    tags was tried alone and the screen never changed). Words that stay keep their colour; changed words get yellow."""
    chars, cls, pos = [], None, 0
    for m in MARK.finditer(chunk):
        for c in H.unescape(chunk[pos:m.start()]):
            chars.append((c, cls))
        cls = (m.group(1), m.group(2)) if m.group(0) != '</mark>' else None
        pos = m.end()
    for c in H.unescape(chunk[pos:]):
        chars.append((c, cls))
    old = ''.join(c for c, _ in chars)
    new = fn(old)
    if new == old:
        return chunk, 0
    words, cur, wcls = [], '', None             # old words with their colour (a word is coloured if any letter is)
    for c, k in chars + [(' ', None)]:
        if c == ' ':
            if cur:
                words.append((cur, wcls))
            cur, wcls = '', None
        else:
            cur += c; wcls = wcls or k
    ow, nw = [w for w, _ in words], new.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ow, nw, autojunk=False).get_opcodes():
        if op == 'equal':
            out += words[i1:i2]
        else:
            at = (' title="%s"' % H.escape(label) + (' data-old="%s"' % H.escape(' '.join(ow[i1:i2])) if i2 > i1 else '')) if label else ''
            out += [(w, ('y', at)) for w in nw[j1:j2]]
    html, k0, buf = [], None, []

    def flush():
        if buf:
            t = H.escape(' '.join(buf))
            html.append('<mark class="%s"%s>%s</mark>' % (k0[0], k0[1], t) if k0 else t)
    for w, k in out:
        if k != k0:
            flush(); buf.clear()
            if html:
                html.append(' ')
            k0 = k
        buf.append(w)
    flush()
    return ''.join(html), 1


def _html_apply(h, fn, label=None):
    """apply fn to the text of an item's html; words that change get <mark class="y">"""
    out, changed = [], 0
    for part in STRUCT.split(h or ''):
        if not part or STRUCT.fullmatch(part):
            out.append(part); continue
        nh, c = _chunk_apply(part, fn, label)
        out.append(nh); changed += c
    return ''.join(out), changed


def dict_apply(path, wrong, right, items, apply, f=None, held=None):
    """-> {'count': places in the Word file, 'items': items changed}; with apply the file and items are changed.
    f / held (نسخة ٥٢): places where the change would not agree with the English are left and listed in held"""
    held = [] if held is None else held
    m = dictionary.Matcher([{'wrong': wrong, 'right': right, 'en': '', 'except': []}])
    ma = encheck.guard(m.apply, f, held)
    E = Editor(path)
    n = 0
    for p in E.all_pars(True):
        t = dictionary.letters(E.text(p))
        if t.strip():
            nt = ma(t)
            if nt != t:
                n += _wordcount(t, nt)
    ni = 0
    def fn(t):
        t2 = dictionary.letters(t)
        nt = ma(t2)
        return nt if nt != t2 else t
    for it in items:
        h, c = _html_apply(it.get('html', ''), fn, 'قاموس')
        if c:
            ni += 1
            if apply:
                it['html'] = h
    if apply and n:
        _check_closed(path); _backup(path)
        E.fix_letters()
        E.apply_dictionary(ma)
        _save(E, path)
    return {'count': n, 'items': ni}


def items_apply(r, rules, f=None, held=None):
    """نسخة ٥٢: the dictionary rules on the review screen's items only (when Word has the file open, the screen
    still changes at once; the Word file gets them when it is closed). -> items changed"""
    m = dictionary.Matcher(rules)
    ma = encheck.guard(m.apply, f, [] if held is None else held)

    def fn(t):
        t2 = dictionary.letters(t)
        nt = ma(t2)
        return nt if nt != t2 else t
    n = 0
    for it in r.get('items', []):
        h, c = _html_apply(it.get('html', ''), fn, 'قاموس')
        if c:
            it['html'] = h; n += 1
    return n


def en_facts(path, r):
    """what the English report says (نسخة ٥٢), kept in the review file; older reviews read it once from the PDF"""
    if 'en' in r:
        return r['en']
    f = {}
    try:
        pdf = os.path.join(os.path.dirname(path), os.path.basename(r.get('pdf') or ''))
        if r.get('pdf') and os.path.exists(pdf):
            from .engine import pdf_pages
            f = encheck.facts(pdf_pages(pdf))
    except Exception:
        f = {}
    r['en'] = f
    return f


def add_held(r, held):
    """changes held back because they don't agree with the English -> review items «مستنية موافقتك» (no doubles)"""
    have = {(it['held']['old'], it['held']['new']) for it in r.get('items', []) if it.get('held')}
    new = [h for h in held if (h['old'], h['new']) not in have]
    if not new:
        return 0
    nid = max([int(it.get('id', 0)) for it in r.get('items', [])] + [-1]) + 1
    r.setdefault('items', []).extend(encheck.held_items(new, nid))
    return len(new)


def held_apply(path, it):
    """he agreed: the held change is put in the Word file (changed words yellow) -> new item html"""
    from .engine import _runs_html
    _check_closed(path); _backup(path)
    E = Editor(path)
    p, _ = find_par(E, it['held']['old'])
    if p is None:
        raise RuntimeError('ما لقيتش الفقرة دي في ملف الورد (يمكن اتعدلت).')
    E.set_par(p, it['held']['new'])
    h = _label(_runs_html(E, p), 'قاموس' if it['held'].get('src') == 'القاموس' else it['held'].get('src') or '')
    _save(E, path)
    return h


def undo_phrase(path, it):
    """نسخة ٥٥: «رجّع النص زي ما كان»: the paragraph his approved wording replaced by itself goes back to what the
    program wrote first (in the Word file and on the screen) -> new item html"""
    from .engine import _runs_html
    old = it.get('ph_old')
    if not old:
        raise RuntimeError('مش لاقي النص القديم بتاع البند ده.')
    _check_closed(path)
    E = Editor(path)
    p, _ = find_par(E, _plain(it))
    if p is None:
        raise RuntimeError('ما لقيتش الفقرة دي في ملف الورد (يمكن اتعدلت).')
    _backup(path)
    E.set_par(p, old)
    _save(E, path)
    return _runs_html(E, p)


def _item_lines(h):
    """an item's html -> its lines in order (table: cell by cell, row by row; <br> splits a cell)"""
    lines = []
    if '<table' in h:
        for cell in re.findall(r'<td>(.*?)</td>', h, re.S):
            lines += [_norm(H.unescape(TAG.sub('', x))) for x in re.split(r'<br\s*/?>', cell)]
    else:
        lines = [_norm(H.unescape(TAG.sub('', h)))]
    return lines


def _table_pars(tbl):
    return [p for tr in Editor.rows(tbl) for tc in Editor.tcs(tr) for p in tc.findall(W('p'))]


def word_fix(path, it, li, line, k, old, new):
    """نسخة ٥٤: he clicked a highlighted word on the review screen and wrote the right one.
    li: line of the item, line: its text, k: which «old» in that line. The Word paragraph is found, that one
    word is changed (highlighted yellow), the file saved. -> the item's new html"""
    from .engine import _runs_html
    old, new, line = (old or '').strip(), ' '.join((new or '').split()), _norm(line)
    if not old or not new or old == new:
        raise RuntimeError('اكتب الكلمة الصح.')
    _check_closed(path)
    E = Editor(path)
    p = tbl = None
    h = it.get('html', '')
    if '<table' in h:
        want = _item_lines(h)
        best, br = None, 0.0
        for t in E.body.iter(W('tbl')):
            if any(x.tag == W('tbl') for x in t.iterancestors()):
                continue
            got = [_norm(E.text(x)) for x in _table_pars(t)]
            if got == want:
                best, br = t, 1.0; break
            if abs(len(got) - len(want)) <= max(3, len(want) // 4):
                r = difflib.SequenceMatcher(None, '\n'.join(got), '\n'.join(want), autojunk=False).ratio()
                if r > br:
                    best, br = t, r
        if best is None or br < 0.8:
            raise RuntimeError('ما لقيتش الجدول ده في ملف الورد (يمكن اتعدل).')
        tbl = best
        ps = _table_pars(tbl)
        if li < len(ps) and _norm(E.text(ps[li])) == line:
            p = ps[li]
        else:
            same = [x for x in ps if _norm(E.text(x)) == line]
            p = same[0] if len(same) == 1 else None
    else:
        p, _ = find_par(E, line)
    if p is None:
        raise RuntimeError('ما لقيتش السطر ده في ملف الورد (يمكن اتعدل).')
    full = ''.join(t.text or '' for t in p.iter(W('t')))
    pos, n = -1, -1
    while n < k:
        pos = full.find(old, pos + 1)
        if pos < 0:
            break
        n += 1
    if pos < 0:
        raise RuntimeError('الكلمة «%s» مش موجودة في السطر ده في ملف الورد.' % old)
    _backup(path)
    E.sub_in_par(p, old, new, start=pos)
    _save(E, path)
    if tbl is None:
        return _keep_labels(h, _runs_html(E, p))
    rows = []
    for tr in E.rows(tbl):
        rows.append('<tr>%s</tr>' % ''.join('<td>%s</td>' % '<br>'.join(_runs_html(E, x) for x in tc.findall(W('p'))) for tc in E.tcs(tr)))
    return _keep_labels(h, '<table>%s</table>' % ''.join(rows))


def _norm(t):
    return ' '.join((t or '').split())


NUM = re.compile(r'[\d٠-٩][\d٠-٩,٬.]*')


def same_numbers(phrase, plain):
    """the phrase's numbers / dates replaced, in order, by the item's (when both have the same count)"""
    a, b = NUM.findall(phrase), NUM.findall(plain)
    if a and len(a) == len(b):
        it = iter(b)
        return NUM.sub(lambda m: next(it), phrase)
    return phrase


def find_par(E, plain, lo=0.75):
    """the Word paragraph of a review item: the same text, else the closest one (>= lo)"""
    best, br = None, 0.0
    cands = []
    for p in E.body.iter(W('p')):
        t = _norm(E.text(p))
        if not t:
            continue
        if t == plain:
            return p, 1.0
        if abs(len(t) - len(plain)) < 0.4 * len(plain) + 10:
            cands.append((p, t))
    for p, t in cands:
        sm = difflib.SequenceMatcher(None, t, plain, autojunk=False)
        if sm.real_quick_ratio() <= max(br, lo - 0.01) or sm.quick_ratio() <= max(br, lo - 0.01):
            continue
        r = sm.ratio()
        if r > br:
            best, br = p, r
    return (best, br) if best is not None and br >= lo else (None, br)


def phrase_apply(path, item, new_text, keep_numbers=False):
    """put new_text in place of the item's paragraph -> new html of the item"""
    from .engine import _runs_html
    plain = _norm(H.unescape(TAG.sub('', item.get('html', ''))))
    if keep_numbers:
        new_text = same_numbers(new_text, plain)
    if not plain or item.get('kind') in ('table', 'newtable'):
        raise RuntimeError('البند ده جدول، الصياغة بتتحط مكان فقرة بس.')
    E = Editor(path)
    best, br = find_par(E, plain)
    if best is None:
        raise RuntimeError('مش لاقي فقرة البند ده في ملف الورد (يمكن اتعدلت كتير في Word). الصق الصياغة بإيدك.')
    _check_closed(path); _backup(path)
    E.set_par(best, _norm(new_text))
    _save(E, path)
    return _label(_keep_labels(item.get('html', ''), _runs_html(E, best)), 'صياغتك المعتمدة')


def current_text(path, item):
    """the item's paragraph as it is now in the saved Word file (after his edits), or None"""
    plain = _norm(H.unescape(TAG.sub('', item.get('html', ''))))
    if not plain or item.get('kind') in ('table', 'newtable', 'conflict', 'flag', 'deleted'):
        return None
    p, _ = find_par(Editor(path), plain, lo=0.45)
    return _norm(Editor.text(p)) if p is not None else None


def _plain(it):
    return _norm(H.unescape(TAG.sub('', it.get('html', ''))))


def auto_pending(path, r):
    """what نسخة ٥١ fixes by itself in a report: dictionary rules this report never had, and paragraphs that are
    his approved wording almost word for word. -> {'dict': places, 'rules': [...], 'phrases': [(item, phrase)]}"""
    from . import phrases
    ents = dictionary.load()
    f = en_facts(path, r)
    held = []
    done = set(r.get('dict_applied') or [])
    new_rules = [e for e in ents if e.get('wrong') and e['wrong'] != e['right']
                 and (e['wrong'] + '\u2192' + e['right']) not in done]
    n = 0
    E = None
    if new_rules:
        m = encheck.guard(dictionary.Matcher(new_rules).apply, f, held)
        E = Editor(path)
        for p in E.all_pars(True):
            t = E.text(p)
            if t.strip():
                t2 = dictionary.letters(t)
                nt = m(t2, any(x.tag == W('tbl') for x in p.iterancestors()))
                if nt != t2:
                    n += _wordcount(t2, nt)
    ph = []
    seen = set(r.get('auto_ph') or [])
    for it in r.get('items', []):
        if it.get('kind') not in ('edit', 'new') or it.get('id') in seen or r.get('done', {}).get(str(it.get('id'))):
            continue
        plain = _plain(it)
        a = phrases.auto(plain)
        if a:
            new = _norm(same_numbers(a, plain))
            if encheck.guard(lambda x, _=None: new, f, held, 'صياغتك المعتمدة')(plain) == plain and new != plain:
                continue                       # نسخة ٥٢: not the same as the English -> shown to him first
            ph.append((it, a))
    return {'dict': n, 'rules': new_rules, 'phrases': ph, 'all': dictionary.signature(ents), 'held': held, 'en': f}


def auto_apply(path, r, pend):
    """apply what auto_pending found to the Word file and the review items (changed words yellow)"""
    from .engine import _runs_html
    _check_closed(path); _backup(path)
    E = Editor(path)
    E.fix_letters()
    nd = 0
    held = pend.setdefault('held', [])
    if pend['dict']:
        m = encheck.guard(dictionary.Matcher(pend['rules']).apply, pend.get('en'), held)
        nd = E.apply_dictionary(m)
        for it in r.get('items', []):
            def fn(t, m=m):
                t2 = dictionary.letters(t)
                nt = m(t2)
                return nt if nt != t2 else t
            h, c = _html_apply(it.get('html', ''), fn, 'قاموس')
            if c:
                it['html'] = h
    nph = 0
    for it, a in pend['phrases']:
        plain = _plain(it)
        p, _ = find_par(E, plain)
        if p is None:
            continue
        E.set_par(p, _norm(same_numbers(a, plain)))
        it['html'] = _label(_keep_labels(it.get('html', ''), _runs_html(E, p)), 'صياغتك المعتمدة')
        it['ph_old'] = plain
        it['auto_ph'] = True
        it.pop('phr', None)
        nph += 1
    _save(E, path)
    r['dict_applied'] = pend['all']
    add_held(r, held)
    r['auto_ph'] = sorted(set(r.get('auto_ph') or []) | {it.get('id') for it, _ in pend['phrases']})
    return {'dict': nd, 'phrases': nph}
