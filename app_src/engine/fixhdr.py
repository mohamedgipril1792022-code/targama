# -*- coding: utf-8 -*-
"""«صلّح الهيدرز» (نسخة ٣١): after the user's edits in Word.

- A section break that was deleted (usually with the blank lines under a statement) merges two statements into
  one section, and the merged pages all show the last statement's header. The program's own untouched output
  (.targama/original.docx) says where every section starts: the missing breaks are put back there, each with
  the header and footer that section had.
- «في الصفحات X إلى Y» under the statements typed over by hand: the page fields are put back.
- The end-of-notes bookmark, if it was deleted, is put back (the fields need it)."""
import copy
import difflib
import os
import re

import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn
from docx.parts.hdrftr import FooterPart, HeaderPart

from . import repage

R_NS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def _txt(e):
    return ''.join(x.text or '' for x in e.iter(qn('w:t')))


def _sig(e):
    return re.sub(r'[\s‎‏ـ]+', '', _txt(e))[:60]


def _is_sect(e):
    return e.tag == qn('w:p') and e.find(qn('w:pPr') + '/' + qn('w:sectPr')) is not None


def _blocks(d):
    return [e for e in d.element.body.iterchildren() if e.tag in (qn('w:p'), qn('w:tbl'))]


def _sections(d):
    """[(first non-empty block signature, section object)] in body order"""
    out, cur, si = [], None, 0
    secs = d.sections
    for e in _blocks(d):
        if cur is None and _sig(e):
            cur = _sig(e)
        if _is_sect(e):
            out.append((cur, secs[si])); si += 1; cur = None
    if si < len(secs):
        out.append((cur, secs[si]))
    return out


def _clone_part(d, cls, src):
    part = cls.new(d.part.package)
    el = part.element
    for c in list(el):
        el.remove(c)
    for c in src._element:
        el.append(copy.deepcopy(c))
    for rel in list(src.part.rels.values()):
        if rel.is_external:
            continue
        try:
            new_id = part.relate_to(rel.target_part, rel.reltype)
        except Exception:
            continue
        for x in el.iter():
            for k, v in list(x.attrib.items()):
                if v == rel.rId and k.startswith(R_NS):
                    x.set(k, new_id)
    return part


def _sectpr(d, template, ssec):
    sp = copy.deepcopy(template)
    for r in sp.findall(qn('w:headerReference')) + sp.findall(qn('w:footerReference')):
        sp.remove(r)
    refs = []
    first = ssec.different_first_page_header_footer
    for typ, h in (('default', ssec.header), ('first', ssec.first_page_header)):
        if typ == 'first' and not first:
            continue
        refs.append(('w:headerReference', typ, d.part.relate_to(_clone_part(d, HeaderPart, h), RT.HEADER)))
    for typ, f in (('default', ssec.footer), ('first', ssec.first_page_footer)):
        if typ == 'first' and not first:
            continue
        refs.append(('w:footerReference', typ, d.part.relate_to(_clone_part(d, FooterPart, f), RT.FOOTER)))
    for i, (tag, typ, rid) in enumerate(refs):
        sp.insert(i, sp.makeelement(qn(tag), {qn('w:type'): typ, qn('r:id'): rid}))
    tp = sp.find(qn('w:titlePg'))
    if first and tp is None:
        sp.append(sp.makeelement(qn('w:titlePg'), {}))
    return sp


def restore_breaks(d, orig):
    """put back section breaks that exist in the program's output but were deleted; returns how many"""
    osecs = _sections(orig)
    blocks = _blocks(d)
    sigs = [_sig(e) for e in blocks]
    n, pos = 0, 0
    for k in range(1, len(osecs)):
        want = osecs[k][0]
        if not want:
            continue
        hit = next((i for i in range(pos, len(blocks)) if sigs[i].startswith(want[:40])), None)
        if hit is None:
            continue
        pos = hit + 1
        j = hit - 1                                    # blank lines between a break and the section's first block
        while j >= 0 and not _is_sect(blocks[j]) and not sigs[j]:
            j -= 1
        if j < 0 or _is_sect(blocks[j]):
            continue                                   # the break is still there
        prev = blocks[hit - 1] if hit else None
        while prev is not None and prev.tag != qn('w:p'):
            prev = prev.getprevious()
        if prev is None or _is_sect(prev):
            continue                                   # the break is still there
        # the section this element now sits in gives the page settings
        nxt = next((e for e in blocks[hit:] if _is_sect(e)), None)
        template = (nxt.find(qn('w:pPr')).find(qn('w:sectPr')) if nxt is not None
                    else d.element.body.find(qn('w:sectPr')))
        ppr = prev.find(qn('w:pPr'))
        if ppr is None:
            ppr = prev.makeelement(qn('w:pPr'), {}); prev.insert(0, ppr)
        ppr.append(_sectpr(d, template, osecs[k - 1][1]))
        n += 1
    return n


def restore_page_fields(d):
    body = d.element.body
    names = {b.get(qn('w:name')) for b in body.iter(qn('w:bookmarkStart'))}
    if 'pg_notes_e' not in names:
        repage.add_bookmark(_blocks(d)[-1], 'pg_notes_e', 9199)
    if 'pg_notes_s' not in names:
        return 0
    n = 0
    for p in body.iter(qn('w:p')):
        t = _txt(p).replace('ـ', '')
        if not ('الصفحات' in t and re.search('الإيض|الايض', t)) or list(p.iter(qn('w:instrText'))):
            continue
        for r in list(p.iter(qn('w:r'))):            # one number per run
            ts = r.findall(qn('w:t'))
            if len(ts) != 1 or re.fullmatch(r'\s*\d+\s*', ts[0].text or ''):
                continue
            parts = [x for x in re.split(r'(\d+)', ts[0].text or '') if x]
            if not any(x.isdigit() for x in parts):
                continue
            for piece in parts:
                nr = copy.deepcopy(r); nt = nr.find(qn('w:t')); nt.text = piece
                nt.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                r.addprevious(nr)
            r.getparent().remove(r)
        seen, nums = False, []
        for r in p.iter(qn('w:r')):
            x = _txt(r)
            if 'الصفحات' in x:
                seen = True
            elif seen and re.fullmatch(r'\d+', x.strip() or '-'):
                nums.append(r)
        for r, nm in zip(nums[:2], ('pg_notes_s', 'pg_notes_e')):
            repage.field_runs(r, nm, _txt(r).strip()); n += 1
    return n


CUR = re.compile(r'[()]?\s*بالريال\s+القطر[يى]\s*[()]?')


def _set_text(p, text):
    ts = list(p.iter(qn('w:t')))
    if not ts:
        return
    ts[0].text = text
    ts[0].set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    for t in ts[1:]:
        t.text = ''


def header_currency(d):
    """statement headers: «(بالريال القطري)» sits in the left cell of the date row, the date cell has the date only
    (like his approved reports); reversed brackets fixed. -> rows changed"""
    n = 0
    seen = set()
    for s in d.sections:
        for h in (s.header, s.first_page_header):
            try:
                if h.is_linked_to_previous:
                    continue
                el = h._element
            except Exception:
                continue
            if id(el) in seen:
                continue
            seen.add(id(el))
            for tr in el.iter(qn('w:tr')):
                tcs = tr.findall(qn('w:tc'))
                if len(tcs) < 2:
                    continue
                date = next((tc for tc in tcs if re.search(r'كما\s*في|عن\s*ال(?:سنة|فترة)|لل(?:سنة|فترة)\s*المنتهية', _txt(tc))), None)
                if date is None:
                    continue
                others = [tc for tc in tcs if tc is not date]
                has_cur_other = next((tc for tc in others if CUR.search(_txt(tc))), None)
                dt = _txt(date)
                changed = False
                if CUR.search(dt):
                    for p in date.findall(qn('w:p')):
                        t = _txt(p)
                        if CUR.search(t):
                            _set_text(p, re.sub(r'\s{2,}', ' ', CUR.sub('', t)).strip())
                    changed = True
                    if has_cur_other is None:
                        empty = next((tc for tc in others if not _txt(tc).strip()), None)
                        if empty is not None:
                            src_r = next((r for r in date.iter(qn('w:r')) if r.find(qn('w:rPr')) is not None), None)
                            p = empty.find(qn('w:p'))
                            if p is not None:
                                for r in list(p.findall(qn('w:r'))):
                                    p.remove(r)
                                r = copy.deepcopy(src_r) if src_r is not None else p.makeelement(qn('w:r'), {})
                                for ch in list(r):
                                    if ch.tag != qn('w:rPr'):
                                        r.remove(ch)
                                t = r.makeelement(qn('w:t'), {}); t.text = '(بالريال القطري)'
                                r.append(t); p.append(r)
                                has_cur_other = empty
                if has_cur_other is None and not CUR.search(dt) and not CUR.search(_txt(el)) \
                        and not re.search(r'إ?ا?يضاحات\s*حول', _txt(el)) \
                        and re.search(r'(?<![\u0621-\u064A])بيان(?![\u0621-\u064A])', ' '.join(x.text or '' for x in el.iter(qn('w:t'))).replace('\u0640', '')):
                    # a statement header with no currency at all (نسخة ٤٩): add «(بالريال القطري)» in the empty left cell
                    empty = next((tc for tc in reversed(others) if not _txt(tc).strip()), None)
                    p = empty.find(qn('w:p')) if empty is not None else None
                    if p is not None:
                        src_r = next((r for r in date.iter(qn('w:r')) if r.find(qn('w:rPr')) is not None), None)
                        for r in list(p.findall(qn('w:r'))):
                            p.remove(r)
                        r = copy.deepcopy(src_r) if src_r is not None else p.makeelement(qn('w:r'), {})
                        for ch in list(r):
                            if ch.tag != qn('w:rPr'):
                                r.remove(ch)
                        t = r.makeelement(qn('w:t'), {}); t.text = '(بالريال القطري)'
                        r.append(t); p.append(r)
                        changed = True
                if has_cur_other is not None:
                    for p in has_cur_other.findall(qn('w:p')):
                        t = _txt(p)
                        if CUR.search(t) and t.strip() != '(بالريال القطري)':
                            _set_text(p, '(بالريال القطري)'); changed = True
                n += changed
    return n


def split_header_rows(d):
    """header tables: a cell with two or more lines («البيانات المالية» + «عن السنة المنتهية ...») becomes one row
    per line, like his approved reports (each line in its own row, with the row's border under it)"""
    n = 0
    seen = set()
    for s in d.sections:
        for h in (s.header, s.first_page_header, s.even_page_header):
            try:
                if h.is_linked_to_previous:
                    continue
                el = h._element
            except Exception:
                continue
            if id(el) in seen:
                continue
            seen.add(id(el))
            for p in list(el.iter(qn('w:p'))):         # «البيانات المالية عن السنة …» in one line -> two lines
                t = _txt(p)
                m = re.search(r'(البيانات المالية)\s+(عن\s+السنة.*)$', t)
                if m and p.getparent() is not None and p.getparent().tag == qn('w:tc'):
                    p2 = copy.deepcopy(p)
                    _set_text(p, t[:m.end(1)]); _set_text(p2, m.group(2))
                    p.addnext(p2)
            for tr in list(el.iter(qn('w:tr'))):
                tcs = tr.findall(qn('w:tc'))
                lines = [[p for p in tc.findall(qn('w:p')) if _txt(p).strip()] for tc in tcs]
                k = max((len(x) for x in lines), default=0)
                if k < 2:
                    continue
                for i in range(k):
                    nr = copy.deepcopy(tr)
                    for tc, ln in zip(nr.findall(qn('w:tc')), lines):
                        ps = tc.findall(qn('w:p'))
                        keep = None
                        if i < len(ln):
                            keep = ps[[p for p in tr.findall(qn('w:tc'))[nr.findall(qn('w:tc')).index(tc)].findall(qn('w:p'))].index(ln[i])]
                        for p in ps:
                            if p is not keep:
                                tc.remove(p)
                        if keep is None:                     # an empty cell still needs one paragraph
                            e = copy.deepcopy(ps[-1])
                            for r in list(e):
                                if r.tag != qn('w:pPr'):
                                    e.remove(r)
                            tc.append(e)
                    tr.addprevious(nr)
                tr.getparent().remove(tr)
                n += 1
    return n


def push_cont_left(d):
    """«إلى السادة … (تتمة)» lines of the auditor's report: «(تتمة)» goes to the far left end of the line"""
    n = 0
    for p in d.element.body.iter(qn('w:p')):
        t = ' '.join(_txt(p).split())
        if not (t.startswith(repage.TO_PREFIX) and repage.RX_CONT.search(t)) or list(p.iter(qn('w:tab'))):
            continue
        runs = [r for r in p.iter(qn('w:r')) if r.find(qn('w:t')) is not None]
        # the run where «(تتمة)» starts
        acc, start = '', None
        for r in reversed(runs):
            acc = _txt(r) + acc
            if re.search(r'\(\s*تتمة\s*\)\s*$', acc) or re.search(r'\(\s*$', acc.split('تتمة')[0] if 'تتمة' in acc else ''):
                start = r
            if acc.lstrip().startswith('(') and 'تتمة' in acc:
                start = r; break
        if start is None:
            continue
        tt = start.find(qn('w:t'))
        txt = tt.text or ''
        k = txt.find('(')
        if k > 0:                                         # split: «… ذ.م.م (» -> «… ذ.م.م» + «(»
            before = copy.deepcopy(start); before.find(qn('w:t')).text = txt[:k].rstrip()
            start.addprevious(before); tt.text = txt[k:]
        prev = start.getprevious()
        while prev is not None and prev.tag == qn('w:r') and not _txt(prev).strip():
            nxt = prev.getprevious(); prev.getparent().remove(prev); prev = nxt
        tr = copy.deepcopy(start)
        for ch in list(tr):
            if ch.tag != qn('w:rPr'):
                tr.remove(ch)
        tr.append(tr.makeelement(qn('w:tab'), {}))
        start.addprevious(tr)
        ppr = p.find(qn('w:pPr'))
        if ppr is None:
            ppr = p.makeelement(qn('w:pPr'), {}); p.insert(0, ppr)
        for old in ppr.findall(qn('w:tabs')):
            ppr.remove(old)
        sp = None
        for e in [p] + list(p.itersiblings()):
            sp = e.find(qn('w:pPr') + '/' + qn('w:sectPr')) if e.tag == qn('w:p') else None
            if sp is not None:
                break
        if sp is None:
            sp = d.element.body.find(qn('w:sectPr'))
        try:
            w = int(sp.find(qn('w:pgSz')).get(qn('w:w'))) - int(sp.find(qn('w:pgMar')).get(qn('w:left'))) - int(sp.find(qn('w:pgMar')).get(qn('w:right'))) - 20
        except Exception:
            w = 9000
        tabs = ppr.makeelement(qn('w:tabs'), {})
        tabs.append(tabs.makeelement(qn('w:tab'), {qn('w:val'): 'end', qn('w:pos'): str(w)}))
        ppr.append(tabs)
        n += 1
    return n


DEFINED = re.compile(r'\(\s*["“”«»]\s*(?:الشركة|المجموعة)\s*["“”«»]\s*\)')


def _set_bold(r):
    rpr = r.find(qn('w:rPr'))
    if rpr is None:
        rpr = r.makeelement(qn('w:rPr'), {}); r.insert(0, rpr)
    for tag in ('w:b', 'w:bCs'):
        x = rpr.find(qn(tag))
        if x is None:
            rpr.insert(0, rpr.makeelement(qn(tag), {}))
        elif x.get(qn('w:val')) in ('0', 'false'):
            x.attrib.pop(qn('w:val'))


def bold_defined(d):
    """(«الشركة») where the report defines it is always bold"""
    n = 0
    for p in d.element.body.iter(qn('w:p')):
        full = _txt(p)
        spans = [m.span() for m in DEFINED.finditer(full)]
        if not spans:
            continue
        pos = 0
        for r in list(p.iter(qn('w:r'))):
            ts = r.findall(qn('w:t'))
            if len(ts) != 1:
                pos += len(_txt(r)); continue
            t = ts[0].text or ''
            a, b = pos, pos + len(t)
            pos = b
            cuts = sorted({a, b} | {x for s0, e0 in spans for x in (s0, e0) if a < x < b})
            if not any(s0 < b and e0 > a for s0, e0 in spans):
                continue
            pieces = []
            for x0, x1 in zip(cuts, cuts[1:]):
                nr = copy.deepcopy(r); nt = nr.find(qn('w:t')); nt.text = t[x0 - a:x1 - a]
                nt.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                if any(s0 <= x0 and x1 <= e0 for s0, e0 in spans):
                    _set_bold(nr)
                pieces.append(nr)
            for nr in pieces:
                r.addprevious(nr)
            r.getparent().remove(r)
        n += len(spans)
    return n


SUB = re.compile(r'^(\s*)(\d{1,3})\s*\.\s*(\d{1,2})(?:\s*\.\s*(\d{1,2}))?(\s*\.?)(?=\s*[\u0600-\u06FF(])')
MAIN = re.compile(r'^\s*(\d{1,3})\s*[.\-–]\s*(?!\d)(?=\S)')


def _replace_prefix(p, n, new):
    """replace the first n characters of the paragraph's text with new, keeping the formatting of the first run"""
    first = True
    for t in p.iter(qn('w:t')):
        if n <= 0:
            break
        x = t.text or ''
        take = min(n, len(x))
        t.text = (new if first else '') + x[take:]
        if first:
            t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        first = False
        n -= take


def _bold(p):
    rs = [r for r in p.iter(qn('w:r')) if _txt(r).strip()]
    if not rs:
        return False
    for r in rs[:2]:
        rpr = r.find(qn('w:rPr'))
        b = rpr.find(qn('w:b')) if rpr is not None else None
        if b is None or b.get(qn('w:val')) in ('0', 'false'):
            return False
    return True


def renumber_main(d):
    """main notes numbered 1, 2, 3 … in order whatever the English did (1, 2, 4 -> 1, 2, 3). The statements' «إيضاح»
    column, «إيضاح 4» references in the text and sub-notes («4.1») follow. -> [(old, new)]"""
    body = d.element.body
    blocks = [e for e in body.iterchildren() if e.tag in (qn('w:p'), qn('w:tbl'))]
    start = None
    for i, e in enumerate(blocks):
        if e.tag == qn('w:p') and _bold(e) and MAIN.match(_txt(e)) and int(MAIN.match(_txt(e)).group(1)) == 1 and \
                any(_is_sect(x) for x in blocks[:i]):
            start = i
    if start is None:
        return []
    last, new = 0, 0
    heads = []
    for e in blocks[start:]:
        if e.tag != qn('w:p'):
            continue
        t = _txt(e); tt = ' '.join(t.split())
        m = MAIN.match(t)
        if not m or SUB.match(t) or not _bold(e) or len(tt) > 90:
            continue
        n = int(m.group(1))
        if repage.RX_CONT.search(tt):
            heads.append((e, m, n, True)); continue
        if not (last < n <= last + 5):
            # a repeated or out-of-place number («16» twice, «18» after «25»): still a note heading when it looks
            # like one (short title, no sentence ending); a numbered list inside a note is not bold-short like this
            title = tt[len(m.group(0)):].strip()
            if n == 1 or n > last + 5 or len(title) > 60 or title.endswith(('.', ':', '؛', '،')) or len(title) < 3:
                continue
        last = max(last, n); new += 1
        heads.append((e, m, n, False, new))
        continue
    # each heading gets its new number; a «(تتمة)» repeat takes the number of the note it follows
    changes, cur_new, seen_old, by_title = [], None, {}, {}
    key = lambda e, m: re.sub(r'[\s\u0640.()]+|تتمة', '', ' '.join(_txt(e).split())[len(m.group(0)):])[:30]
    for h in heads:
        e, m, n, cont = h[:4]
        if cont:
            nn = by_title.get(key(e, m), cur_new if cur_new is not None else n)
        else:
            nn = h[4]; cur_new = nn
            seen_old.setdefault(n, nn)
            by_title[key(e, m)] = nn
            if nn != n:
                changes.append((n, nn))
        t = _txt(e)
        k = t.find(m.group(1))
        mt = re.match(r'\s*\d{1,3}\s*[.\-–]\s*(?:\.\s*)*', t)
        tidy = t[:k] + '%d. ' % nn
        if nn != n or (mt and t[:mt.end()] != tidy):
            _replace_prefix(e, mt.end() if mt else k + len(m.group(1)), tidy)
    olds = [h[2] for h in heads if not h[3]]
    dups = {o for o in olds if olds.count(o) > 1}
    mp = {o: nn for o, nn in seen_old.items()}         # for references: first note that had that number
    try:
        d._tg_numap = ({o: nn for o, nn in mp.items() if o not in dups}, dups)
    except Exception:
        pass
    if not changes:
        return []
    def remap(x):                                      # «4» / «4.2» -> new main number
        mm = re.fullmatch(r'(\d{1,3})((?:\.\d{1,2})*)', x)
        if not mm:
            return x
        return str(mp.get(int(mm.group(1)), int(mm.group(1)))) + mm.group(2)
    # (sub-notes: renumber_notes() runs next and numbers them under the heading they sit under)
    # «إيضاح 4» / «الإيضاح رقم 4.2» in the text
    rx = re.compile(r'((?:الإيضاح|إيضاح|الايضاح|ايضاح)\s*(?:رقم\s*)?\(?\s*)(\d{1,3}(?:\.\d{1,2})*)(?![\d])')
    for p in body.iter(qn('w:p')):
        for t in p.iter(qn('w:t')):
            if t.text and rx.search(t.text):
                t.text = rx.sub(lambda m: m.group(1) + remap(m.group(2)), t.text)
    return changes


def _norm_ar(x):
    x = re.sub(r'[\u064B-\u0652\u0640()\[\]/\\,.،:؛\-–]', ' ', x)
    x = x.translate(str.maketrans('أإآىة', 'ااايه'))
    ws = [w[2:] if w.startswith('ال') and len(w) > 3 else w for w in x.split()]
    ws = [w[1:] if w.startswith('و') and len(w) > 3 else w for w in ws]
    return [w for w in ws if w not in ('من', 'في', 'عن', 'على', 'الى', 'او', 'و')]


def _sim(label, title):
    a, b = _norm_ar(label), _norm_ar(title)
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    both = len(sa & sb)
    cover = min(both / len(sb), both / len(sa))       # the row is the note's title, not just mentions it
    return cover


def fix_note_refs(d):
    """the «إيضاح» column of the statements points at the note whose title matches the row (by meaning of the
    words, not by the old number). Only confident matches are changed. -> [(row, old, new)]"""
    body = d.element.body
    blocks = [e for e in body.iterchildren() if e.tag in (qn('w:p'), qn('w:tbl'))]
    start = None
    for i, e in enumerate(blocks):
        if e.tag == qn('w:p') and _bold(e) and MAIN.match(_txt(e)) and int(MAIN.match(_txt(e)).group(1)) == 1 and \
                any(_is_sect(x) for x in blocks[:i]):
            start = i
    if start is None:
        return []
    titles = {}
    for e in blocks[start:]:
        if e.tag != qn('w:p'):
            continue
        t = ' '.join(_txt(e).split()); m = MAIN.match(t)
        if m and _bold(e) and len(t) < 90 and not repage.RX_CONT.search(t) and not SUB.match(t):
            titles.setdefault(int(m.group(1)), t[len(m.group(0)):].strip())
    if len(titles) < 3:
        return []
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
        for tr in rows:
            tcs = tr.findall(qn('w:tc'))
            if col >= len(tcs):
                continue
            v = _txt(tcs[col]).strip()
            mm = re.fullmatch(r'(\d{1,3})', v)          # «8.1» points at a sub-note: left alone
            if not mm:
                continue
            label = next((_txt(tc).strip() for tc in tcs if re.search(r'[\u0600-\u06FF]{2,}', _txt(tc))), '')
            if not label:
                continue
            scores = sorted(((_sim(label, t), n) for n, t in titles.items()), reverse=True)
            best, n_best = scores[0]
            cur = int(mm.group(1))
            cur_s = next((sc for sc, n in scores if n == cur), 0)
            numap, dups = getattr(d, '_tg_numap', ({}, set()))
            if not (best >= 0.8 and best - cur_s >= 0.3) and cur in numap and cur_s < 0.8:
                n_best, best = numap[cur], 1.0             # no clear title match: follow the renumbering
            # change only when another note clearly matches better than the one it points at now
            if n_best != cur and best >= 0.8 and best - cur_s >= 0.3:
                for t in tcs[col].iter(qn('w:t')):
                    if t.text and mm.group(1) in t.text:
                        t.text = t.text.replace(mm.group(1), str(n_best), 1); break
                out.append((label[:30], cur, n_best))
    return out


def renumber_notes(d):
    """sub-notes numbered in order under their note, whatever the English did: 3.1, 3.3 -> 3.1, 3.2 (and 3.2.1, 3.2.3 ->
    3.2.1, 3.2.2); references «إيضاح 3.3» in the text follow. Paragraphs only (not table cells). -> [(old, new)]"""
    body = d.element.body
    blocks = [e for e in body.iterchildren() if e.tag in (qn('w:p'), qn('w:tbl'))]
    # notes start at the first «1. ...» main heading after the statements' last section break
    start = None
    for i, e in enumerate(blocks):
        if e.tag == qn('w:p') and MAIN.match(_txt(e)) and int(MAIN.match(_txt(e)).group(1)) == 1 and \
                any(_is_sect(x) for x in blocks[:i]):
            start = i
    if start is None:
        return []
    main, sub, subsub, last_sub = None, 0, 0, None
    changes = []
    for e in blocks[start:]:
        if e.tag != qn('w:p'):
            continue
        t = _txt(e)
        if repage.RX_CONT.search(' '.join(t.split())):
            continue                                   # «3. ... (تتمة)» repeats a heading: no new number
        m = SUB.match(t)
        if m:
            if main is None:
                continue
            a, b, c = int(m.group(2)), int(m.group(3)), m.group(4)
            if c is None:
                sub += 1; subsub = 0; last_sub = b
                new = '%d.%d' % (main, sub)
            else:
                if int(b) != last_sub:
                    pass
                subsub += 1
                new = '%d.%d.%d' % (main, sub, subsub)
            old = '%d.%d' % (a, b) + ('.%s' % c if c else '')
            if old != new:
                pre = m.group(1) + new + m.group(5)
                _replace_prefix(e, m.end(), pre)
                changes.append((old, new))
            continue
        mm = MAIN.match(t)
        if mm:
            main, sub, subsub = int(mm.group(1)), 0, 0
    if changes:                                        # cross references in the text
        mp = dict(changes)
        rx = re.compile(r'((?:الإيضاح|إيضاح|الايضاح|ايضاح)(?:ين)?\s*(?:رقم\s*)?)(\d{1,3}\.\d{1,2}(?:\.\d{1,2})?)(?!\d)')
        for p in body.iter(qn('w:p')):
            for tt in p.iter(qn('w:t')):
                if tt.text and rx.search(tt.text):
                    tt.text = rx.sub(lambda m: m.group(1) + mp.get(m.group(2), m.group(2)), tt.text)
    return changes


def note_range(d):
    """«الإيضاحات المبينة 1 إلى N»: N = the last main note"""
    nums = []
    for p in d.element.body.iter(qn('w:p')):
        t = ' '.join(_txt(p).split()); m = MAIN.match(t)
        if m and _bold(p) and len(t) < 90 and not repage.RX_CONT.search(t) and not SUB.match(t):
            nums.append(int(m.group(1)))
    if len(nums) < 3:
        return None
    last = max(nums)
    for p in d.element.body.iter(qn('w:p')):
        t = _txt(p).replace('ـ', '')
        if not ('الصفحات' in t and re.search('الإيض|الايض', t)):
            continue
        found = []
        for r in p.iter(qn('w:r')):
            x = _txt(r)
            if 'الصفحات' in x:
                break
            for tt in r.findall(qn('w:t')):
                if re.search(r'\d', tt.text or ''):
                    found.append(tt)
        if len(found) >= 1:
            tt = found[-1]
            nums_in = re.findall(r'\d+', tt.text)
            if nums_in and nums_in[-1] != str(last) and (len(found) >= 2 or len(nums_in) >= 2):
                i = tt.text.rfind(nums_in[-1])
                tt.text = tt.text[:i] + str(last) + tt.text[i + len(nums_in[-1]):]
    return last


def fix(path, orig_path):
    """-> (section breaks restored, page fields restored)"""
    from .engine import sanitize
    if not os.path.exists(orig_path):
        raise RuntimeError('النسخة الأصلية اللي البرنامج عملها مش موجودة، فمش هقدر أعرف مكان كل قائمة.')
    d = docx.Document(path)
    orig = docx.Document(orig_path)
    nb = restore_breaks(d, orig)
    nf = restore_page_fields(d)
    split_header_rows(d)
    header_currency(d)
    push_cont_left(d)
    bold_defined(d)
    renumber_main(d)
    renumber_notes(d)
    fix_note_refs(d)
    note_range(d)
    st = d.settings.element
    for x in st.findall(qn('w:updateFields')):
        st.remove(x)
    st.insert(0, st.makeelement(qn('w:updateFields'), {qn('w:val'): 'true'}))
    sanitize(d)
    d.save(path)
    return nb, nf
