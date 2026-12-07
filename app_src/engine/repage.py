"""Re-pagination: continuation headings "(تتمة)" at page tops + page-number fields.
page_fn(path, keys, pdf=None) -> [(start_page, end_page)] for each body child (p/tbl)."""
import copy, re, subprocess
from .docx_edit import W

CONT = ' (تتمة)'
RX_CONT = re.compile(r'\(\s*تتم[ةه]\s*\)\s*$')
RX_MAIN = re.compile(r'^\s*(\d{1,2})\s*\.\s*(?=[^\d\s.])')
RX_SUB = re.compile(r'^\s*(\d{1,2}(?:\.\d{1,2}){1,2})\s*\.?\s*(?=[^\d\s.])')
REPORT_TITLE = 'تقرير مدقق الحسابات المستقل'
TO_PREFIX = ('إلى السادة', 'إلى السيد', 'الى السادة', 'الى السيد')


class Pager:
    def __init__(self, E, page_fn, tmp_path, log=print):
        self.E, self.page_fn, self.tmp, self.log = E, page_fn, tmp_path, log

    # ---------- element helpers ----------
    def kids(self):
        return [e for e in self.E.body if e.tag in (W('p'), W('tbl'))]

    def txt(self, el):
        return ' '.join(self.E.text(el).replace('\u0640', '').split()) if el.tag == W('p') else ''

    def has_sect(self, el):
        ppr = el.find(W('pPr')) if el.tag == W('p') else None
        return ppr is not None and ppr.find(W('sectPr')) is not None

    def is_blank(self, el):
        if el.tag != W('p') or self.has_sect(el):
            return False
        if self.E.text(el).strip():
            return False
        return not any(x.tag in (W('drawing'), W('pict'), W('object')) for x in el.iter())

    def kind(self, el, region):
        if el.tag == W('tbl'):
            return 'tbl'
        if self.has_sect(el):
            return 'sect'
        t = self.txt(el)
        if not t:
            return 'blank'
        if region == 'notes':
            if len(t) < 95 and not t.endswith(('.', ':', '،')):
                if RX_SUB.match(t):
                    return 'sub'
                if RX_MAIN.match(t):
                    return 'main'
        else:
            if len(t) < 95 and not t.endswith(('.', ':', '،')) and not t.startswith(('▪', '•', '-') + TO_PREFIX) and t != REPORT_TITLE:
                return 'main'
        return 'par'

    def depth(self, el):
        m = RX_SUB.match(self.txt(el))
        return m.group(1).count('.') if m else 0

    def keys(self):
        return [('t', '') if k.tag == W('tbl') else ('p', self.E.text(k)[:40]) for k in self.kids()]

    def pages(self, pdf=None):
        from .engine import sanitize
        sanitize(self.E.doc)
        self.E.doc.save(self.tmp)
        return self.page_fn(self.tmp, self.keys(), pdf)

    # ---------- cleaning ----------
    def strip_breaks(self, el):
        if el.tag != W('p'):
            return
        ppr = el.find(W('pPr'))
        if ppr is not None:
            for x in ppr.findall(W('pageBreakBefore')):
                ppr.remove(x)
        for br in list(el.iter(W('br'))):
            if br.get(W('type')) == 'page':
                r = br.getparent(); r.remove(br)
                if len([c for c in r if c.tag != W('rPr')]) == 0:
                    r.getparent().remove(r)

    def clean_region(self, start_el, end_el, region):
        ks = self.kids(); a, b = ks.index(start_el), ks.index(end_el)
        prev_blank = False
        for el in ks[a:b + 1]:
            self.strip_breaks(el)
            t = self.txt(el)
            if el is not start_el and el.tag == W('p') and not self.has_sect(el):
                if (RX_CONT.search(t) and len(t) < 200) or (region == 'report' and t == REPORT_TITLE):
                    el.getparent().remove(el); continue
            if self.is_blank(el):
                if prev_blank:
                    el.getparent().remove(el); continue
                prev_blank = True
            else:
                prev_blank = False

    # ---------- continuation building ----------
    def cont_par(self, src, suffix=CONT):
        p = copy.deepcopy(src)
        for h in list(p.iter(W('highlight'))):
            h.getparent().remove(h)
        for bm in list(p.iter(W('bookmarkStart'))) + list(p.iter(W('bookmarkEnd'))):
            bm.getparent().remove(bm)
        self.strip_breaks(p)
        last = None
        for r in p.iter(W('r')):
            if r.find(W('t')) is not None:
                last = r
        if suffix and RX_CONT.search(' '.join(self.E.text(p).split())):
            suffix = ''                                  # already a continuation heading: never «(تتمة) (تتمة)»
        if last is not None and suffix:
            # trim trailing spaces then add suffix in an RTL run
            t = last.findall(W('t'))[-1]; t.text = (t.text or '').rstrip()
            rp = self.E.base_rpr(p)
            tmp = p.makeelement(W('p'), {})
            if ' '.join(self.E.text(p).split()).startswith(TO_PREFIX):
                # the addressee line: «(تتمة)» at the far left end of the line, like his approved reports
                tr = copy.deepcopy(last)
                for ch in list(tr):
                    if ch.tag != W('rPr'):
                        tr.remove(ch)
                tr.append(tr.makeelement(W('tab'), {}))
                last.addnext(tr); last = tr
                ppr = p.find(W('pPr'))
                if ppr is None:
                    ppr = p.makeelement(W('pPr'), {}); p.insert(0, ppr)
                for old in ppr.findall(W('tabs')):
                    ppr.remove(old)
                tabs = ppr.makeelement(W('tabs'), {})
                tabs.append(tabs.makeelement(W('tab'), {W('val'): 'end', W('pos'): str(self.text_width(src))}))
                ppr.append(tabs)                       # sanitize() puts it in schema order
            for x in self.E._write(tmp, [(suffix, False)], rp):
                last.addnext(x._r); last = x._r
        return p

    def text_width(self, el):
        """twips between the margins of the section that holds el"""
        sp = None
        for e in [el] + list(el.itersiblings()):
            sp = e.find(W('pPr') + '/' + W('sectPr')) if e.tag == W('p') else None
            if sp is not None:
                break
        if sp is None:
            sp = self.E.body.find(W('sectPr'))
        try:
            pg, mar = sp.find(W('pgSz')), sp.find(W('pgMar'))
            w = int(pg.get(W('w'))) - int(mar.get(W('left'))) - int(mar.get(W('right')))
            return max(3000, w - 20)
        except Exception:
            return 9000

    def blank_like(self, src):
        p = copy.deepcopy(src)
        for ch in list(p):
            if ch.tag != W('pPr'):
                p.remove(ch)
        return p

    def set_break(self, p):
        self.E.ppr_set(p, p.makeelement(W('pageBreakBefore'), {}))

    # ---------- main loop for one region ----------
    def run_region(self, start_el, end_el, region, extra=None, max_iter=120):
        E = self.E
        forced, oversize = set(), set()
        for it in range(max_iter):
            ks = self.kids(); pg = self.pages()
            a, b = ks.index(start_el), ks.index(end_el)
            kd = [self.kind(e, region) for e in ks]
            sig = b
            if region == 'report':
                sig = b
                while sig > a and (kd[sig] in ('blank', 'sect') or len(self.txt(ks[sig])) < 60):
                    sig -= 1
                sig += 1
            event = None
            for i in range(a + 1, b + 1):
                el = ks[i]
                if id(el) in forced or kd[i] in ('blank', 'sect'):
                    continue
                if region == 'report' and i >= sig:
                    break
                ps, pe = pg[i]
                q = i - 1
                while q > a and kd[q] == 'blank':
                    q -= 1
                first_on_page = ps > pg[q][1]
                if first_on_page:
                    event = ('boundary', i); break
                if pe > ps and kd[i] in ('tbl', 'par') and id(el) not in oversize:
                    if kd[i] == 'par' and len(self.txt(el)) > 1500:
                        oversize.add(id(el)); continue
                    event = ('span', i); break
            if event is None:
                self.log(f'  {region}: تم بعد {it} دورة')
                return
            typ, i = event
            # walk back over headings / lead-in lines so a heading never ends a page
            j = i
            while True:
                q = j - 1
                while q > a and kd[q] == 'blank':
                    q -= 1
                if q <= a or id(ks[q]) in forced:
                    break
                lead = kd[q] == 'par' and self.txt(ks[q]).endswith(':') and len(self.txt(ks[q])) < 130 and kd[j] == 'tbl'
                if kd[q] in ('main', 'sub') or lead:
                    j = q
                else:
                    break
            target = ks[j]
            if typ == 'span':
                qq = j - 1
                while qq > a and kd[qq] == 'blank':
                    qq -= 1
                if pg[j][0] > pg[qq][1] or id(target) in forced:
                    oversize.add(id(ks[i]))
                    if kd[i] == 'tbl':
                        tr = ks[i].find(W('tr'))
                        trpr = tr.find(W('trPr'))
                        if trpr is None:
                            trpr = tr.makeelement(W('trPr'), {}); tr.insert(0, trpr)
                        if trpr.find(W('tblHeader')) is None:
                            trpr.append(trpr.makeelement(W('tblHeader'), {}))
                    continue
            # open heading chain before target
            main, subs = None, {}
            for q in range(a, j):
                if kd[q] == 'main':
                    main, subs = ks[q], {}
                elif kd[q] == 'sub':
                    d = self.depth(ks[q])
                    subs = {k: v for k, v in subs.items() if k < d}; subs[d] = ks[q]
            block = []
            if region == 'notes':
                if kd[j] != 'main' and main is not None:
                    block.append(self.cont_par(main))
                    lim = self.depth(target) if kd[j] == 'sub' else 99
                    for d in sorted(subs):
                        if d < lim:
                            block.append(self.cont_par(subs[d]))
            else:
                block += [copy.deepcopy(x) for x in (extra or [])]
                if kd[j] != 'main' and main is not None:
                    block.append(self.cont_par(main))
            # drop blank paragraphs right before the target (they would sit at page bottom / top)
            prev = target.getprevious()
            while prev is not None and self.is_blank(prev):
                nxt = prev.getprevious(); prev.getparent().remove(prev); prev = nxt
            after_sect = prev is not None and self.has_sect(prev)
            seq = []
            for bp in block:
                seq.append(bp); seq.append(self.blank_like(bp))
            for x in seq:
                target.addprevious(x); forced.add(id(x))
            first = seq[0] if seq else target
            if not after_sect:
                if first.tag == W('p'):
                    self.set_break(first)
                else:
                    bp = self.blank_like(ks[a]); target.addprevious(bp); self.set_break(bp); forced.add(id(bp))
            forced.add(id(target))
        self.log(f'  {region}: توقف عند الحد الأقصى للدورات')

    # ---------- regions ----------
    def find_regions(self):
        ks = self.kids()
        rep_s = next((e for e in ks if self.txt(e) == REPORT_TITLE), None)
        rep_e = None
        if rep_s is not None:
            for e in ks[ks.index(rep_s):]:
                if self.has_sect(e):
                    rep_e = e; break
        notes_s = None
        for e in ks[(ks.index(rep_e) if rep_e is not None else 0):]:
            t = self.txt(e)
            if e.tag == W('p') and re.match(r'^1\s*\.\s*[^\d\s]', t) and len(t) < 95:
                notes_s = e; break
        return rep_s, rep_e, notes_s, ks[-1]

    def run(self):
        rep_s, rep_e, notes_s, notes_e = self.find_regions()
        if rep_s is not None and rep_e is not None:
            ks = self.kids(); a, b = ks.index(rep_s), ks.index(rep_e)
            to_cont = next((e for e in ks[a:b] if self.txt(e).startswith(TO_PREFIX) and RX_CONT.search(self.txt(e))), None)
            extra = [self.cont_par(rep_s, '')]
            if to_cont is not None:
                extra.append(self.cont_par(to_cont, ''))
            else:
                to = next((e for e in ks[a:b] if self.txt(e).startswith(TO_PREFIX)), None)
                if to is not None:
                    extra.append(self.cont_par(to))
            self.clean_region(rep_s, rep_e, 'report')
            self.run_region(rep_s, rep_e, 'report', extra)
        if notes_s is not None:
            self.clean_region(notes_s, notes_e, 'notes')
            self.run_region(notes_s, notes_e, 'notes')
        return rep_s, rep_e, notes_s, notes_e


# ---------- bookmarks + PAGEREF fields ----------
def first_par(el):
    return el if el.tag == W('p') else next(el.iter(W('p')))


def add_bookmark(el, name, bid):
    p = first_par(el)
    s = p.makeelement(W('bookmarkStart'), {W('id'): str(bid), W('name'): name})
    e = p.makeelement(W('bookmarkEnd'), {W('id'): str(bid)})
    idx = 1 if p.find(W('pPr')) is not None else 0
    p.insert(idx, e); p.insert(idx, s)


def field_runs(run, name, cached):
    """replace a text run by a PAGEREF field (keeps the run formatting)"""
    rp = run.find(W('rPr'))
    out = []
    def mk():
        r = run.makeelement(W('r'), {})
        if rp is not None:
            r.append(copy.deepcopy(rp))
        return r
    r = mk(); r.append(r.makeelement(W('fldChar'), {W('fldCharType'): 'begin'})); out.append(r)
    r = mk(); it = r.makeelement(W('instrText'), {}); it.text = f' PAGEREF {name} '; it.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve'); r.append(it); out.append(r)
    r = mk(); r.append(r.makeelement(W('fldChar'), {W('fldCharType'): 'separate'})); out.append(r)
    r = mk(); t = r.makeelement(W('t'), {}); t.text = str(cached); r.append(t); out.append(r)
    r = mk(); r.append(r.makeelement(W('fldChar'), {W('fldCharType'): 'end'})); out.append(r)
    cur = run
    for x in out:
        cur.addnext(x); cur = x
    run.getparent().remove(run)
    return out


def shown_pages(pdf):
    """physical page -> number printed in the footer"""
    txt = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True).stdout.split('\f')
    out = {}
    for i, pg in enumerate(txt, 1):
        lines = [l.strip() for l in pg.split('\n') if l.strip()]
        for l in reversed(lines[-4:]):
            if re.fullmatch(r'\d{1,3}', l):
                out[i] = int(l); break
    return out
