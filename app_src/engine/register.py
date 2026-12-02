# -*- coding: utf-8 -*-
"""Commercial register extract (MOCI 'Summary of commercial registry info') reader.
Deterministic: geometry + labels. No OCR, no LLM. Anything it cannot read is
returned as None and listed in result['missing'] (never guessed)."""
import re
from . import pdfwords as P

HDR_TOP, FTR_TOP = 125, 795
YA_KEEP = set('مصطفى موسى عيسى يحيى مستشفى مرتضى سلمى ليلى هدى منى ندى رضى حتى متى إلى الى'.split())


def ya_to_yaa(text):
    """Register writes final yaa as alef-maqsura (ى). Report style uses ي.
    Returns (new_text, number_of_words_changed)."""
    n = 0
    out = []
    for w in text.split(' '):
        if w.endswith('ى') and w not in YA_KEEP:
            w = w[:-1] + 'ي'
            n += 1
        out.append(w)
    return ' '.join(out), n


def _ar_text(ws):
    """Words of one column block -> text. Lines top-to-bottom, each line RTL."""
    lines = []
    for w in sorted(ws, key=lambda w: (w['top'], -w['x1'])):
        if lines and abs(lines[-1][0] - w['top']) < 4:
            lines[-1][1].append(w)
        else:
            lines.append([w['top'], [w]])
    res = []
    for top, ln in lines:
        ar = any(P.AR.search(w['text']) for w in ln)
        ln.sort(key=lambda w: w['x0'], reverse=ar)
        res.append(' '.join(w['text'] for w in ln))
    return ' '.join(res).strip()


def _flat(path):
    pw = P.pages_words(path)
    words = []
    for pi, (W, H, ws) in enumerate(pw):
        for w in ws:
            if w['top'] < (HDR_TOP if pi == 0 else 140) or w['top'] > FTR_TOP:
                continue
            d = dict(w)
            d['page'] = pi
            d['gy'] = pi * 1000 + w['top']
            d['top'] = d['gy']
            words.append(d)
    return pw, words


def _find(words, pat, ar=None):
    r = re.compile(pat)
    return [w for w in words if r.search(w['text']) and (ar is None or bool(P.AR.search(w['text'])) == ar)]


def _nearest(centers, x):
    return min(centers, key=lambda k: abs(centers[k] - x))


def read(path):
    pw, words = _flat(path)
    res = {'source': path, 'missing': [], 'flags': []}
    allsegs = P.segments(words)

    def cells():
        for top, cs in allsegs:
            for c in cs:
                yield top, c

    # ---- CR number: footer 'C.R Number' of the first page (value left of label)
    full = ' '.join(w['text'] for w in words)
    cr = None
    for top, c in cells():
        if c[2] == 'C.R Number':
            cand = [d for t, d in cells() if t < top and top - t < 14 and re.fullmatch(r'\d{3,9}', d[2]) and d[1] <= c[0] + 5]
            if cand:
                cr = cand[0][2]
                break
    res['cr_number'] = cr

    # ---- identity block (page 1): Arabic label row with commercial name / legal form
    lab_name = _find(words, r'^التجاري$', True)
    row_name = [w for w in words if w['text'] == 'الاسم']
    # Arabic commercial name = cells left of 'الاسم التجاري' label on its row
    name_ar = legal_ar = name_en = legal_en = None
    for top, cs in allsegs:
        txts = [c[2] for c in cs]
        if any(t.startswith('الاسم التجاري') for t in txts):
            i = [k for k, t in enumerate(txts) if t.startswith('الاسم التجاري')][0]
            lbl_legal = [c for c in cs if c[2].startswith('الشكل القانوني')]
            name_ar = cs[i - 1][2] if i > 0 else None
            ytop = top
            if lbl_legal:
                L = lbl_legal[0]
                legal_ar = _ar_text([w for w in words if w['x1'] <= L[0] + 2 and ytop - 14 <= w['top'] <= ytop + 25 and P.AR.search(w['text'])])
        if any(t.startswith('Commercial Name') for t in txts):
            i = [k for k, t in enumerate(txts) if t.startswith('Commercial Name')][0]
            name_en = cs[i - 1][2] if i > 0 else None
            en_top = top
            lbl = [c for c in cs if c[2].startswith('Legal form')]
            if lbl:
                cand = [c for c in cs if c[1] <= lbl[0][0] + 2]
                legal_en = cand[-1][2] if cand else None
    res.update(name_ar=name_ar, name_en=name_en, legal_form_ar=legal_ar, legal_form_en=legal_en)

    # ---- status block: values below labels, matched by x-centre
    labels = {}
    for top, cs in allsegs:
        for c in cs:
            if c[3]:
                for key, pat in (('branches', 'عدد الفروع'), ('est_date', 'تاريخ الإنشاء'), ('status', 'حالة السجل'),
                                 ('nationality', 'جنسية المنشأة'), ('capital', 'رأس المال'), ('expiry', 'تاريخ الانتهاء')):
                    if c[2].startswith(pat) and 400 < top < 500 and key not in labels:
                        labels[key] = c
    vals = {}
    vrows = [w for w in words if 465 <= w['top'] <= 530]
    centers = {k: (c[0] + c[1]) / 2 for k, c in labels.items()}
    for k, c in labels.items():
        ws = [w for w in vrows if c[0] - 6 <= (w['x0'] + w['x1']) / 2 <= c[1] + 6]
        vals[k] = ws
    def lat(k):
        t = ' '.join(w['text'] for w in sorted(vals.get(k, []), key=lambda w: (w['top'], w['x0'])) if not P.AR.search(w['text']))
        return t or None
    res['branches'] = lat('branches')
    res['est_date'] = lat('est_date')
    res['expiry'] = lat('expiry')
    res['capital'] = lat('capital')
    res['status_ar'] = _ar_text([w for w in vals.get('status', []) if P.AR.search(w['text'])]) or None
    res['status_en'] = lat('status')
    res['nationality_ar'] = _ar_text([w for w in vals.get('nationality', []) if P.AR.search(w['text'])]) or None

    # ---- tables: owners / directors / activities
    def hdr_top(pat):
        h = [w for w in words if re.search(pat, w['text'])]
        return h[0]['top'] if h else None
    t_own = hdr_top(r'^المالك$')
    t_dir = hdr_top(r'^المدراء$')
    t_act = hdr_top(r'^الأنشطة$')
    t_end = hdr_top(r'^الموحد$')

    def column_centers(top_from, top_to):
        cs = {}
        for top, cells_ in allsegs:
            if top_from <= top <= top_to:
                for c in cells_:
                    if c[3]:
                        cs[c[2]] = (c[0] + c[1]) / 2
        return cs

    # owners
    owners = []
    if t_own and t_dir:
        hdr = [(top, c) for top, cs in allsegs if t_own - 8 <= top <= t_own + 20 for c in cs if c[3]]
        cols = {}
        for top, c in hdr:
            for key, pat in (('id', 'رقم الاثبات'), ('name', 'أسم المالك|اسم المالك'), ('pct', 'النسبة'), ('cr', 'رقم السجل'), ('nat', 'الجنسية'), ('status', 'الحالة')):
                if re.match(pat, c[2]):
                    cols[key] = (c[0] + c[1]) / 2
        body = [w for w in words if t_own + 30 < w['top'] < t_dir - 5]
        pcts = sorted(w['top'] for w in body if re.fullmatch(r'\d{1,3}(\.\d+)?', w['text']) and abs((w['x0'] + w['x1']) / 2 - cols.get('pct', -999)) < 25)
        if cols and pcts:
            starts = [t_own + 30] + [(a + b) / 2 for a, b in zip(pcts, pcts[1:])] + [t_dir - 5]
            for i, _ in enumerate(pcts):
                blk = [w for w in body if starts[i] <= w['top'] < starts[i + 1]]
                by = {k: [] for k in cols}
                for w in blk:
                    by[_nearest(cols, (w['x0'] + w['x1']) / 2)].append(w)
                nm_ar = _ar_text([w for w in by['name'] if P.AR.search(w['text'])])
                nm_en = _ar_text([w for w in by['name'] if not P.AR.search(w['text'])])
                idv = ' '.join(w['text'] for w in by['id'])
                crv = ' '.join(w['text'] for w in by['cr'])
                owners.append({'name_ar': nm_ar, 'name_en': nm_en, 'pct': ' '.join(w['text'] for w in by['pct']),
                               'id': idv or None, 'cr': crv or None, 'is_entity': bool(crv) and not idv,
                               'nationality_ar': _ar_text([w for w in by['nat'] if P.AR.search(w['text'])]),
                               'status_ar': _ar_text([w for w in by['status'] if P.AR.search(w['text'])])})
    res['owners'] = owners
    if not owners:
        res['missing'].append('owners')

    # directors
    directors = []
    if t_dir and t_act:
        hdr = [c for top, cs in allsegs if t_dir - 5 <= top <= t_dir + 40 for c in cs if c[3]]
        cols = {}
        for c in hdr:
            for key, pat in (('pos', 'الصفة'), ('nat', 'الجنسية'), ('id', 'رقم الاثبات'), ('name', 'أسماء المدراء|اسماء المدراء')):
                if re.match(pat, c[2]):
                    cols[key] = (c[0] + c[1]) / 2
        body = [w for w in words if t_dir + 45 < w['top'] < t_act - 20]
        ids = sorted(w['top'] for w in body if re.fullmatch(r'\d{9,12}', w['text']))
        if cols and ids:
            starts = [t_dir + 45] + [(a + b) / 2 for a, b in zip(ids, ids[1:])] + [t_act - 20]
            for i, _ in enumerate(ids):
                blk = [w for w in body if starts[i] <= w['top'] < starts[i + 1]]
                by = {k: [] for k in cols}
                for w in blk:
                    if re.fullmatch(r'\d+', w['text']):
                        by['id'].append(w)
                    else:
                        oc = {k: v for k, v in cols.items() if k != 'id'}
                        by[_nearest(oc, (w['x0'] + w['x1']) / 2)].append(w)
                pos_all = _ar_text([w for w in by['pos'] if P.AR.search(w['text']) or w['text'] == '-'])
                parts = [p.strip() for p in pos_all.split('-') if p.strip()]
                pos = parts[-1] if parts else ''
                auth = parts[0] if len(parts) > 1 else ''
                directors.append({'authority_ar': auth, 'name_ar': _ar_text([w for w in by['name'] if P.AR.search(w['text'])]),
                                  'name_en': _ar_text([w for w in by['name'] if not P.AR.search(w['text'])]),
                                  'id': ' '.join(w['text'] for w in by['id']), 'position_ar': pos,
                                  'position_en': _ar_text([w for w in by['pos'] if not P.AR.search(w['text'])]),
                                  'nationality_ar': _ar_text([w for w in by['nat'] if P.AR.search(w['text'])])})
    res['directors'] = directors
    if not directors:
        res['missing'].append('directors')

    # activities (two columns of code/name pairs)
    acts = []
    if t_act and t_end:
        W = pw[0][0]
        body = [w for w in words if t_act + 70 < w['top'] < t_end - 10]
        codes = [w for w in body if re.fullmatch(r'\d{7}', w['text'])]
        for side in ('right', 'left'):
            cs = sorted([c for c in codes if (c['x0'] > W * 0.72) == (side == 'right')], key=lambda w: w['top'])
            sidew = [w for w in body if ((w['x0'] + w['x1']) / 2 > W * 0.48) == (side == 'right') and not re.fullmatch(r'\d{7}', w['text'])]
            # the code column itself is excluded by being digits; name words are what is left
            for i, c in enumerate(cs):
                lo = c['top'] - 4
                hi = cs[i + 1]['top'] - 4 if i + 1 < len(cs) else t_end - 10
                blk = [w for w in sidew if lo <= w['top'] < hi]
                acts.append({'code': c['text'],
                             'name_ar': _ar_text([w for w in blk if P.AR.search(w['text'])]),
                             'name_en': _ar_text([w for w in blk if not P.AR.search(w['text'])])})
        acts.sort(key=lambda a: a['code'])
    res['activities'] = acts
    if not acts:
        res['missing'].append('activities')

    # extra ids (bottom of last table)
    res['entity_no'] = next((w['text'] for w in words if re.fullmatch(r'\d{2}-\d{4}-\d{2}', w['text'])), None)
    res['unified_no'] = next((w['text'] for w in words if re.fullmatch(r'\d{10}', w['text'])), None)
    for k in ('cr_number', 'name_ar', 'legal_form_ar', 'capital', 'est_date', 'expiry', 'status_ar', 'branches'):
        if not res.get(k):
            res['missing'].append(k)
    return res
