# -*- coding: utf-8 -*-
"""نسخة ٤٩: what is added in the review screen shows at once — in the Word file and on the screen.

- a dictionary word: every place in this report is changed (after the user agrees to the count), changed words
  highlighted yellow; the review items' text is updated too.
- an approved phrase: put in place of the current item's paragraph in Word (changed words yellow).
The Word file must be saved and closed; a copy is kept first in .targama\\قبل_تعديل_المراجعة.docx."""
import difflib, html as H, os, re, shutil

from .docx_edit import Editor, W
from . import dictionary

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


def _html_apply(h, fn):
    """apply fn to the text of an item's html; words that change get <mark class="y">"""
    out, changed = [], 0
    for part in TAG.split(h or ''):
        if not part or part.startswith('<'):
            out.append(part); continue
        old = H.unescape(part); new = fn(old)
        if new == old:
            out.append(part); continue
        changed += 1
        ow, nw = old.split(' '), new.split(' ')
        if len(ow) == len(nw):
            out.append(' '.join(H.escape(b) if a == b else '<mark class="y">%s</mark>' % H.escape(b) for a, b in zip(ow, nw)))
        else:
            out.append('<mark class="y">%s</mark>' % H.escape(new))
    return ''.join(out), changed


def dict_apply(path, wrong, right, items, apply):
    """-> {'count': places in the Word file, 'items': items changed}; with apply the file and items are changed"""
    m = dictionary.Matcher([{'wrong': wrong, 'right': right, 'en': '', 'except': []}])
    E = Editor(path)
    n = 0
    for p in E.all_pars(True):
        t = E.text(p)
        if t.strip():
            nt = m.apply(t)
            if nt != t:
                n += _wordcount(t, nt)
    ni = 0
    for it in items:
        h, c = _html_apply(it.get('html', ''), m.apply)
        if c:
            ni += 1
            if apply:
                it['html'] = h
    if apply and n:
        _check_closed(path); _backup(path)
        E.apply_dictionary(m.apply)
        _save(E, path)
    return {'count': n, 'items': ni}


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


def phrase_apply(path, item, new_text, keep_numbers=False):
    """put new_text in place of the item's paragraph -> new html of the item"""
    from .engine import _runs_html
    plain = _norm(H.unescape(TAG.sub('', item.get('html', ''))))
    if keep_numbers:
        new_text = same_numbers(new_text, plain)
    if not plain or item.get('kind') in ('table', 'newtable'):
        raise RuntimeError('البند ده جدول، الصياغة بتتحط مكان فقرة بس.')
    E = Editor(path)
    best, br = None, 0.0
    for p in E.body.iter(W('p')):
        t = _norm(E.text(p))
        if not t:
            continue
        if t == plain:
            best, br = p, 1.0; break
        if abs(len(t) - len(plain)) < 0.4 * len(plain) + 10:
            r = difflib.SequenceMatcher(None, t, plain, autojunk=False).ratio()
            if r > br:
                best, br = p, r
    if best is None or br < 0.75:
        raise RuntimeError('مش لاقي فقرة البند ده في ملف الورد (يمكن اتعدلت كتير في Word). الصق الصياغة بإيدك.')
    _check_closed(path); _backup(path)
    E.set_par(best, _norm(new_text))
    _save(E, path)
    return _runs_html(E, best)
