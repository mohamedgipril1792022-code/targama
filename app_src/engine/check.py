# -*- coding: utf-8 -*-
"""«افحص التقرير» (نسخة ٤٠): a list of problems in the Word file before delivery. Reads only — nothing is changed.

Each problem: {'lvl': 'err'|'warn', 'what': short type, 'text': details, 'where': a few words to search for in Word}."""
import copy
import os
import re

import docx
from docx.oxml.ns import qn

from . import fixhdr, repage

AR = 'ء-ي'
GLUED = re.compile(r'[%s]*[ةى][%s]+' % (AR, AR))            # «ة» / «ى» can only end a word: «مدينةوذمم»
LATIN = re.compile(r'[A-Za-z][A-Za-z\'\-]{2,}')
OK_LATIN = {'WLL', 'W.L.L', 'LLC', 'QFC', 'QAR', 'QR', 'IFRS', 'IAS', 'IFRIC', 'ISA', 'ISAs', 'IESBA', 'SME', 'SMEs',
            'VAT', 'ECL', 'CGU', 'CEO', 'CFO', 'Ltd', 'Co', 'Inc', 'PDF', 'Error'}
DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩٬٫', '0123456789,.')
NUMCELL = re.compile(r'^\(?-?[\d,]+(?:\.\d+)?\)?$')
TOTAL = re.compile(r'^(?:ال)?(?:إجمالي|اجمالي|مجموع)(?![\u0621-\u064A])')
NAMES = {'محمد', 'أحمد', 'احمد', 'علي', 'عبد', 'عبدالله'}


def _txt(e):
    return ''.join(x.text or '' for x in e.iter(qn('w:t')))


def _short(t, n=8):
    return ' '.join(t.split()[:n])


def _num(t):
    s = ''.join(t.split()).translate(DIG).replace('−', '-')
    if s in ('-', '–', '—'):
        return 0.0
    if not NUMCELL.match(s):
        return None
    neg = s.startswith('(') and s.endswith(')')
    s = s.strip('()').replace(',', '')
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def _paras(d):
    body = d.element.body
    for p in body.iter(qn('w:p')):
        t = ' '.join(_txt(p).split())
        if t:
            yield p, t


def check(path, orig_path=None):
    d = docx.Document(path)
    out = []

    def add(lvl, what, text, where=''):
        if sum(1 for x in out if x['what'] == what) < 25:
            out.append({'lvl': lvl, 'what': what, 'text': text, 'where': where})

    # 1) page numbers broken
    for p, t in _paras(d):
        if 'Error!' in t or 'خطأ!' in t:
            add('err', 'رقم صفحة بايظ', 'فيه «Error!» مكان رقم صفحة. دوس «صلّح الهيدرز» ثم «تحديث أرقام الصفحات».', _short(t))

    # 2) words glued together / English left over / brackets
    for p, t in _paras(d):
        for m in GLUED.finditer(t):
            w = m.group(0)
            if len(w) >= 5:
                add('err', 'كلمتين لازقين', 'الكلمة «%s» شكلها كلمتين من غير مسافة.' % w, w)
        lat = [w for w in LATIN.findall(t) if w not in OK_LATIN and w.upper() not in OK_LATIN]
        ar = len(re.findall('[%s]' % AR, t))
        if lat and ar:
            add('warn', 'كلام إنجليزي', 'فيه إنجليزي جوه فقرة عربي: %s' % '، '.join(lat[:5]), _short(t))
        elif lat and len(lat) >= 4 and not ar:
            add('warn', 'فقرة إنجليزي', 'فقرة كلها إنجليزي، يمكن ما اتترجمتش.', _short(t))
        tb_ = re.sub(r'^\s*[\w\u200c]{1,3}\s*\)\s*', '', t)          # «أ) …» list item
        o, c = tb_.count('(') + tb_.count('['), tb_.count(')') + tb_.count(']')
        if o != c and len(t) > 15:
            add('warn', 'أقواس', 'عدد الأقواس اللي بتفتح (%d) مش زي اللي بتقفل (%d).' % (o, c), _short(t))
        if '()' in t.replace(' ', ''):
            add('warn', 'أقواس', 'أقواس فاضية.', _short(t))
        if re.search(r'\b(\S{3,})\s+\1\b', t):
            w = re.search(r'\b(\S{3,})\s+\1\b', t).group(1)
            if not re.fullmatch(r'[\d٠-٩,٬.()\-]+', w) and w not in NAMES:
                add('warn', 'كلمة مكررة', 'الكلمة «%s» مكتوبة مرتين ورا بعض.' % w, w + ' ' + w)

    # 3) note numbers, sub-notes and the statements' «إيضاح» column: what the repair would change (on a copy)
    try:
        dd = copy.deepcopy(d)
        if orig_path and os.path.exists(orig_path):
            nb = fixhdr.restore_breaks(dd, docx.Document(orig_path))
            if nb:
                add('err', 'هيدرز', '%d فاصل سكشن اتمسح، فقوائم ورا بعض طالعة بنفس الهيدر. دوس «صلّح الهيدرز».' % nb)
        nf = fixhdr.restore_page_fields(dd)
        if nf:
            add('warn', 'أرقام صفحات بالإيد', '%d رقم صفحة متكتب بالإيد بدل الحقل، مش هيتحدث لوحده. دوس «صلّح الهيدرز».' % nf)
        ch = fixhdr.renumber_main(dd)
        if ch:
            add('err', 'ترقيم الإيضاحات', 'الإيضاحات الرئيسية مش بالترتيب: ' + '، '.join('%d ← %d' % (a, b) for a, b in ch[:8])
                + '. دوس «صلّح الهيدرز» ويرقّمها.')
        ch = fixhdr.renumber_notes(dd)
        if ch:
            add('err', 'ترقيم الإيضاحات الفرعية', 'إيضاحات فرعية مش بالترتيب: ' + '، '.join('%s ← %s' % (a, b) for a, b in ch[:8])
                + '. دوس «صلّح الهيدرز».')
        ch = fixhdr.fix_note_refs(dd)
        for lab, a, b in ch[:10]:
            add('err', 'عمود إيضاح', 'في القوائم: «%s» مكتوب جنبه إيضاح %d، والإيضاح اللي بنفس العنوان رقمه %d.' % (lab, a, b), lab)
    except Exception as ex:
        add('warn', 'فحص الترقيم', 'ما قدرتش أفحص الترقيم (%s).' % ex)

    # 4) duplicate main headings (same number twice after renumbering is impossible, but same title twice is suspicious)
    seen = {}
    for p, t in _paras(d):
        m = fixhdr.MAIN.match(t)
        if m and fixhdr._bold(p) and len(t) < 90 and not repage.RX_CONT.search(t) and not fixhdr.SUB.match(t):
            k = re.sub(r'[\sـ.()]+', '', t[len(m.group(0)):])[:30]
            if k and k in seen and seen[k] != m.group(1):
                add('warn', 'إيضاح مكرر', 'العنوان «%s» موجود مرتين (إيضاح %s وإيضاح %s).' % (_short(t[len(m.group(0)):], 6), seen[k], m.group(1)), _short(t))
            seen.setdefault(k, m.group(1))

    # 5) (تتمة) somewhere other than the top of a page: a heading line that is followed by nothing of its own
    for p, t in _paras(d):
        if repage.RX_CONT.search(t) and len(t) > 120:
            add('warn', 'تتمة', 'كلمة (تتمة) جوه فقرة طويلة، مش عنوان.', _short(t))

    # 6) totals: a «إجمالي/مجموع» row that no run of rows (or of sub-totals) above it adds up to — clear cases only
    from itertools import combinations
    for tb in d.element.body.iter(qn('w:tbl')):
        hist = []                                        # (nums, is_total) for rows with numbers
        for tr in tb.findall(qn('w:tr')):
            cells = [' '.join(_txt(tc).split()) for tc in tr.findall(qn('w:tc'))]
            label = next((c for c in cells if re.search('[%s]{2,}' % AR, c)), '')
            nums = [_num(c) for c in cells]
            if not any(v is not None for v in nums):
                continue
            is_tot = bool(TOTAL.match(label)) or not label      # a row of numbers with no words is a sub-total
            if is_tot and label and len(hist) >= 2:
                for ci, tv in enumerate(nums):
                    if tv is None or abs(tv) < 1:
                        continue
                    col = [(h[ci] if ci < len(h) else None, t_) for h, t_ in hist]
                    col = [(v, t_) for v, t_ in col if v is not None]
                    if len(col) < 2:
                        continue
                    ok = False
                    s_ = 0.0
                    for v, _t in reversed(col):          # any run of rows right above it
                        s_ += v
                        if abs(abs(s_) - abs(tv)) <= 1.5:
                            ok = True; break
                    if not ok:
                        s_ = 0.0
                        for v, t_ in reversed(col):      # the plain rows since the last sub-total
                            if t_:
                                break
                            s_ += v
                        ok = abs(abs(s_) - abs(tv)) <= 1.5
                    if not ok:
                        tots = [v for v, t_ in col if t_][-10:]
                        for k in range(1, len(tots) + 1):
                            if any(abs(abs(sum(c_)) - abs(tv)) <= 1.5 for c_ in combinations(tots, k)):
                                ok = True; break
                    if not ok:
                        plain = sum(v for v, t_ in col if not t_)
                        add('warn', 'إجمالي', '«%s» = %s، ومش لاقي بنود فوقه مجموعها كده (مجموع البنود %s). راجعه.'
                            % (_short(label, 6), cells[ci], '{:,.0f}'.format(plain)), _short(label, 6))
                        break
            hist.append((nums, is_tot))

    # 7) نسخة ٥٦: a figure in the statements next to «إيضاح N» that is nowhere in note N (read only)
    try:
        for lab, cell, yr, n, title in notes_vs_statements(d):
            k0 = len(out)
            add('warn', 'الإيضاح والقائمة', 'في القوائم «%s»%s = %s وجنبه إيضاح %s، والرقم ده مش موجود في إيضاح %s «%s». راجع الرقمين.'
                % (_short(lab, 6), ' (%s)' % yr if yr else '', cell, n, n, _short(title, 6)), _short(lab, 6))
            if len(out) > k0:                          # «روح للبند» on the review screen
                out[-1]['find'] = [lab, cell]
                out[-1]['find2'] = [title] if title else []
    except Exception as ex:
        add('warn', 'فحص الإيضاحات', 'ما قدرتش أقارن الإيضاحات بالقوائم (%s).' % ex)

    order = {'err': 0, 'warn': 1}
    out.sort(key=lambda x: order[x['lvl']])
    # نسخة ٥٢: a wrong word or phrase from his dictionary still in the report (read only, nothing is changed)
    try:
        from . import dictionary
        ents = [e for e in dictionary.load() if e.get('wrong') and e['wrong'] != e['right']]
        rules = [(e, dictionary.Matcher([e])) for e in ents]
        for p, t in _paras(d):
            t2 = dictionary.letters(t)
            intab = any(x.tag == qn('w:tbl') for x in p.iterancestors())
            for e, m in rules:
                if m.apply(t2, intab) != t2:
                    add('err', 'كلمة من القاموس', '«%s» لسه موجودة، والقاموس بيقول «%s». افتح المراجعة والورد مقفول وهتتغير لوحدها.'
                        % (e['wrong'], e['right']), _short(t))
    except Exception as ex:
        add('warn', 'فحص القاموس', 'ما قدرتش أفحص كلمات القاموس (%s).' % ex)
    return out


PNUM = re.compile(r'\(?[\d٠-٩][\d٠-٩,٬]{2,}(?:[.٫][\d٠-٩]+)?\)?')


def notes_vs_statements(d):
    """نسخة ٥٦: each statement row with a note number in its «إيضاح» column: every figure on the row should appear in
    that note (in a table, in its text, or as the sum of rows right after each other in one of its table columns).
    -> [(row label, the cell as written, its year from the header, note number, note title)] for the figures that don't. Clear cases only:
    notes with no figures at all, and figures under 1, are left out."""
    blocks = fixhdr._blocks(d)
    start = None
    for i, e in enumerate(blocks):
        if e.tag == qn('w:p') and fixhdr._bold(e) and fixhdr.MAIN.match(_txt(e)) and \
                int(fixhdr.MAIN.match(_txt(e)).group(1)) == 1 and any(fixhdr._is_sect(x) for x in blocks[:i]):
            start = i
    if start is None:
        return []
    vals, sums, titles = {}, {}, {}
    cur = None
    for e in blocks[start:]:
        if e.tag == qn('w:p'):
            t = ' '.join(_txt(e).split())
            m = fixhdr.MAIN.match(t)
            if m and fixhdr._bold(e) and len(t) < 90 and not fixhdr.SUB.match(t):
                cur = int(m.group(1))
                titles.setdefault(cur, repage.RX_CONT.sub('', t[len(m.group(0)):]).strip())
                continue
            if cur is not None:
                for x in PNUM.findall(t):
                    v = _num(x)
                    if v is not None:
                        vals.setdefault(cur, []).append(abs(v))
            continue
        if cur is None:
            continue
        cols = {}
        for tr in e.iter(qn('w:tr')):
            for ci, tc in enumerate(tr.findall(qn('w:tc'))):
                v = _num(' '.join(_txt(tc).split()))
                if v is not None:
                    vals.setdefault(cur, []).append(abs(v))
                    cols.setdefault(ci, []).append(v)
        for col in cols.values():                     # a statement line can be several rows of the note added up
            for i in range(len(col)):
                s_ = 0.0
                for j in range(i, min(len(col), i + 25)):
                    s_ += col[j]
                    if j > i:
                        sums.setdefault(cur, []).append(abs(s_))
    out = []
    for tb in [e for e in blocks[:start] if e.tag == qn('w:tbl')]:
        rows = tb.findall(qn('w:tr'))
        col = None
        for tr in rows[:4]:
            for i, tc in enumerate(tr.findall(qn('w:tc'))):
                if re.sub(r'\s', '', _txt(tc)) in ('إيضاح', 'ايضاح', 'إيضاحات', 'ايضاحات'):
                    col = i
            if col is not None:
                break
        if col is None:
            continue
        years = {}                                   # column -> «2025» from the header rows
        for tr in rows[:4]:
            for i, tc in enumerate(tr.findall(qn('w:tc'))):
                y = re.search(r'(?:19|20)\d\d', _txt(tc).translate(DIG))
                if y:
                    years.setdefault(i, y.group(0))
        for tr in rows:
            tcs = tr.findall(qn('w:tc'))
            if col >= len(tcs):
                continue
            refs = [int(x) for x in re.findall(r'(\d{1,3})(?:[.\-]\d{1,2})*', _txt(tcs[col]).translate(DIG))]
            refs = [n for n in refs if len(vals.get(n, [])) >= 2]
            if not refs:
                continue
            label = next((' '.join(_txt(tc).split()) for tc in tcs if re.search('[%s]{2,}' % AR, _txt(tc))), '')
            for ci, tc in enumerate(tcs):
                if ci == col:
                    continue
                cell = ' '.join(_txt(tc).split())
                v = _num(cell)
                if v is None or abs(v) < 1:
                    continue
                av = abs(v)
                if any(abs(x - av) <= 1.5 for n in refs for x in vals.get(n, []) + sums.get(n, [])):
                    continue
                out.append((label, cell, years.get(ci, ''), '، '.join(str(n) for n in refs), titles.get(refs[0], '')))
    return out
