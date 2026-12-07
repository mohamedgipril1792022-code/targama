# -*- coding: utf-8 -*-
"""«صلّح الهيدرز» (نسخة ٣١): after the user's edits in Word.

- A section break that was deleted (usually with the blank lines under a statement) merges two statements into
  one section, and the merged pages all show the last statement's header. The program's own untouched output
  (.targama/original.docx) says where every section starts: the missing breaks are put back there, each with
  the header and footer that section had.
- «في الصفحات X إلى Y» under the statements typed over by hand: the page fields are put back.
- The end-of-notes bookmark, if it was deleted, is put back (the fields need it)."""
import copy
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


def fix(path, orig_path):
    """-> (section breaks restored, page fields restored)"""
    from .engine import sanitize
    if not os.path.exists(orig_path):
        raise RuntimeError('النسخة الأصلية اللي البرنامج عملها مش موجودة، فمش هقدر أعرف مكان كل قائمة.')
    d = docx.Document(path)
    orig = docx.Document(orig_path)
    nb = restore_breaks(d, orig)
    nf = restore_page_fields(d)
    st = d.settings.element
    for x in st.findall(qn('w:updateFields')):
        st.remove(x)
    st.insert(0, st.makeelement(qn('w:updateFields'), {qn('w:val'): 'true'}))
    sanitize(d)
    d.save(path)
    return nb, nf
