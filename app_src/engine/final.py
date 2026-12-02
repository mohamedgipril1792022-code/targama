# -*- coding: utf-8 -*-
"""Final delivery copy: same report without highlights, comments or Excel links."""
import os, re, zipfile

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def _clean_part(xml):
    from lxml import etree
    root = etree.fromstring(xml)
    W = lambda t: '{%s}%s' % (W_NS, t)
    n = {'hl': 0, 'cm': 0, 'link': 0}
    for h in list(root.iter(W('highlight'))):
        h.getparent().remove(h); n['hl'] += 1
    for tag in ('commentRangeStart', 'commentRangeEnd'):
        for e in list(root.iter(W(tag))):
            e.getparent().remove(e); n['cm'] += 1
    for ref in list(root.iter(W('commentReference'))):
        r = ref.getparent()
        if r is not None and r.tag == W('r') and len([c for c in r if c.tag != W('rPr')]) == 1:
            r.getparent().remove(r)
        else:
            ref.getparent().remove(ref)
        n['cm'] += 1
    rids = set()
    for hl in list(root.iter(W('hyperlink'))):
        rid = hl.get('{%s}id' % R_NS)
        if rid is None:
            continue            # internal links (bookmarks) stay
        rids.add(rid)
        parent = hl.getparent(); idx = parent.index(hl)
        for k, ch in enumerate(list(hl)):
            parent.insert(idx + k, ch)
        parent.remove(hl); n['link'] += 1
    return etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True), rids, n


def make_final(src, dst):
    """returns counts. Bookmarks and page-number fields are kept."""
    zin = zipfile.ZipFile(src)
    names = zin.namelist()
    total = {'hl': 0, 'cm': 0, 'link': 0}
    out, drop_rids = {}, {}
    for nm in names:
        data = zin.read(nm)
        if re.match(r'word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$', nm):
            data, rids, n = _clean_part(data)
            for k in total:
                total[k] += n[k]
            if rids:
                drop_rids[nm] = rids
        out[nm] = data
    # comments parts and their references
    comment_parts = [nm for nm in names if re.match(r'word/comments[A-Za-z]*\.xml$', nm)]
    for nm in comment_parts:
        out.pop(nm, None)
    def fix_rels(rel_name, drop_ids):
        if rel_name not in out:
            return
        s = out[rel_name].decode('utf-8')
        def keep(m):
            tag = m.group(0)
            if any('Id="%s"' % i in tag for i in drop_ids):
                return ''
            if re.search(r'Target="comments[A-Za-z]*\.xml"', tag):
                return ''
            return tag
        s = re.sub(r'<Relationship [^>]*/>', keep, s)
        out[rel_name] = s.encode('utf-8')
    fix_rels('word/_rels/document.xml.rels', drop_rids.get('word/document.xml', set()))
    for part, ids in drop_rids.items():
        if part != 'word/document.xml':
            fix_rels('word/_rels/' + os.path.basename(part) + '.rels', ids)
    if '[Content_Types].xml' in out:
        s = out['[Content_Types].xml'].decode('utf-8')
        s = re.sub(r'<Override [^>]*PartName="/word/comments[A-Za-z]*\.xml"[^>]*/>', '', s)
        out['[Content_Types].xml'] = s.encode('utf-8')
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as z:
        for nm in names:
            if nm in out:
                z.writestr(zin.getinfo(nm), out[nm])
    return total
