import copy, re, difflib
import docx
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from docx.enum.text import WD_COLOR_INDEX
from docx.opc.constants import RELATIONSHIP_TYPE as RT

W = lambda t: qn('w:' + t)
SPECIAL = ('tab', 'br', 'drawing', 'fldChar', 'instrText', 'pict', 'object')


class Editor:
    def __init__(self, path):
        self.doc = docx.Document(path)
        self.body = self.doc.element.body
        self.P, self.T = {}, {}
        pi = ti = 0
        for el in list(self.body.iterchildren()):
            if el.tag == W('p'):
                self.P[pi] = el; pi += 1
            elif el.tag == W('tbl'):
                self.T[ti] = el; ti += 1
        self.deleted = []      # deleted paragraph first words
        self.deleted_rows = []  # deleted table rows / tables
        self.notes = []
        self.src = {}          # نسخة ٥٤: paragraph -> [(word or '*', where it came from)] for the review tooltips
        self.warn = []
        self.default_rpr = None
        for r in self.body.iter(W('r')):
            if r.find(W('t')) is not None and r.find(W('rPr')) is not None:
                self.default_rpr = copy.deepcopy(r.find(W('rPr')))
                break

    # ---------- generic ----------
    @staticmethod
    def text(el):
        return ''.join(t.text or '' for t in el.iter(W('t')))

    def clear_highlights(self, root=None):
        roots = [root] if root is not None else [self.body] + [p._element for p in self._hdr_parts()]
        n = 0
        for rt in roots:
            for h in list(rt.iter(W('highlight'))):
                h.getparent().remove(h); n += 1
        return n

    def _hdr_parts(self):
        seen, out = set(), []
        for s in self.doc.sections:
            for hf in (s.header, s.first_page_header, s.even_page_header,
                       s.footer, s.first_page_footer, s.even_page_footer):
                try:
                    el = hf._element
                except Exception:
                    continue
                if id(el) in seen:
                    continue
                seen.add(id(el)); out.append(hf)
        return out

    AR = re.compile(r'[\u0600-\u06FF]')

    def _find_rpr(self, root, want_l):
        best = None
        for r in root.iter(W('r')):
            t = ''.join(x.text or '' for x in r.findall(W('t')))
            rp = r.find(W('rPr'))
            if not t.strip() or rp is None:
                continue
            is_l = rp.find(W('rtl')) is None and re.search(r'\d', t) and not self.AR.search(t)
            if want_l and is_l:
                return copy.deepcopy(rp)
            if not want_l and self.AR.search(t):
                return copy.deepcopy(rp)
            if best is None and not want_l:
                best = rp
        return copy.deepcopy(best) if best is not None else None

    def base_rpr(self, p, near=None, want_l=False):
        for root in (p, near):
            if root is None:
                continue
            rp = self._find_rpr(root, want_l)
            if rp is not None:
                return rp
        if want_l:
            return None
        ppr = p.find(W('pPr'))
        if ppr is not None and ppr.find(W('rPr')) is not None:
            rp = copy.deepcopy(ppr.find(W('rPr')))
            for bad in ('ins', 'del', 'moveFrom', 'moveTo', 'rPrChange'):
                for b in rp.findall(W(bad)):
                    rp.remove(b)
            return rp
        return copy.deepcopy(self.default_rpr)

    @staticmethod
    def has_special(p):
        for r in p.iter(W('r')):
            for ch in r:
                if ch.tag.split('}')[1] in SPECIAL:
                    if ch.tag == W('br') and ch.get(W('type')) is None and False:
                        continue
                    return True
        return False

    NUMTOK = re.compile(r'\d[\d,.:%/]*\d%?|\d%?')

    def _mk_rpr(self, rpr, rtl, color):
        rp = copy.deepcopy(rpr) if rpr is not None else self.body.makeelement(W('rPr'), {})
        for h in rp.findall(W('highlight')):
            rp.remove(h)
        has = rp.find(W('rtl'))
        if rtl and has is None:
            rp.append(rp.makeelement(W('rtl'), {}))
        if not rtl and has is not None:
            rp.remove(has)
        if color:
            h = rp.makeelement(W('highlight'), {W('val'): color})
            order = ['rStyle','rFonts','b','bCs','i','iCs','caps','smallCaps','strike','dstrike','outline','shadow','emboss','imprint','noProof','snapToGrid','vanish','webHidden','color','spacing','w','kern','position','sz','szCs']
            idx = 0
            for i, ch in enumerate(rp):
                if ch.tag.split('}')[1] in order:
                    idx = i + 1
            rp.insert(idx, h)
        return rp

    def _write(self, p, segs, rpr, rpr_l=None):
        """segs: list of (text, hl) hl in (False, True/'yellow', 'green'). removes all runs/hyperlinks."""
        for ch in list(p):
            if ch.tag in (W('r'), W('hyperlink'), W('proofErr'), W('ins'), W('smartTag')):
                p.remove(ch)
        runs = []
        for txt, hl in segs:
            if not txt:
                continue
            color = None
            if hl and txt.strip():
                color = 'green' if hl == 'green' else 'yellow'
            pos = 0
            parts = []
            for m in self.NUMTOK.finditer(txt):
                if m.start() > pos:
                    parts.append((txt[pos:m.start()], True))
                parts.append((m.group(0), False)); pos = m.end()
            if pos < len(txt):
                parts.append((txt[pos:], True))
            for t, rtl in parts:
                r = p.makeelement(W('r'), {})
                r.append(self._mk_rpr(rpr if (rtl or rpr_l is None) else rpr_l, rtl, color if t.strip() else None))
                te = r.makeelement(W('t'), {})
                te.text = t
                te.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                r.append(te)
                p.append(r)
                runs.append(Run(r, Paragraph(p, self.doc._body)))
        return runs

    @staticmethod
    def diff_segments(old, new):
        lead = re.match(r'\s*', new).group(0)
        nt = re.findall(r'\S+\s*', new)
        nw = [t.strip() for t in nt]
        ow = old.split()
        flags = [False] * len(nw)
        sm = difflib.SequenceMatcher(None, ow, nw, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op in ('replace', 'insert'):
                for j in range(j1, j2):
                    flags[j] = True
            elif op == 'delete' and nw:
                k = j1 - 1 if j1 > 0 else 0
                flags[min(k, len(nw) - 1)] = True
        segs = [(lead, False)] if lead else []
        for i, (tok, f) in enumerate(zip(nt, flags)):
            word = tok.rstrip(); sp = tok[len(word):]
            nxt = flags[i + 1] if i + 1 < len(flags) else False
            if f and not nxt:
                segs += [(word, True), (sp, False)]
            else:
                segs.append((tok, f))
        # merge
        out = []
        for t, f in segs:
            if out and out[-1][1] == f:
                out[-1] = (out[-1][0] + t, f)
            else:
                out.append((t, f))
        return out

    def set_par(self, p, new, mode='diff', near=None, force=False):
        old = self.text(p)
        if ' '.join(old.split()) == ' '.join(new.split()) and mode != 'all':
            return None
        if self.has_special(p) and not force:
            self.warn.append('special-par: ' + old[:50])
            return self.replace_whole_keep_special(p, new, mode)
        rpr = self.base_rpr(p, near); rpr_l = self.base_rpr(p, near, True)
        if mode == 'all':
            segs = [(new, 'green')]
        elif mode == 'none':
            segs = [(new, False)]
        else:
            segs = self.diff_segments(old, new)
        return self._write(p, segs, rpr, rpr_l)

    def replace_whole_keep_special(self, p, new, mode):
        # put new text into first text run, blank other text runs, keep tabs/breaks
        truns = [r for r in p.iter(W('r')) if r.find(W('t')) is not None]
        if not truns:
            return None
        old = self.text(p)
        first = truns[0]
        segs = self.diff_segments(old, new) if mode == 'diff' else [(new, 'green' if mode == 'all' else False)]
        rpr = first.find(W('rPr'))
        rpr = copy.deepcopy(rpr) if rpr is not None else None
        parent = first.getparent(); idx = list(parent).index(first)
        for r in truns:
            for t in r.findall(W('t')):
                r.remove(t)
            if not [c for c in r if c.tag != W('rPr')]:
                r.getparent().remove(r)
        tmp = copy.deepcopy(p)
        for ch in list(tmp):
            if ch.tag != W('pPr'):
                tmp.remove(ch)
        runs = self._write(tmp, segs, rpr)
        for i, r in enumerate([x._r for x in runs]):
            parent.insert(idx + i, r)
        return runs

    def replace_in_par(self, p, old_sub, new_sub, hl=True):
        """run-level replace keeping structure; highlight the touched run."""
        for t in p.iter(W('t')):
            if t.text and old_sub in t.text:
                t.text = t.text.replace(old_sub, new_sub)
                t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                if hl:
                    Run(t.getparent(), None).font.highlight_color = WD_COLOR_INDEX.YELLOW
                return True
        full = self.text(p)
        if old_sub in full:
            # spans runs: collapse affected runs
            ts = [t for t in p.iter(W('t'))]
            pos = 0; start = full.index(old_sub); end = start + len(old_sub)
            hit = []
            for t in ts:
                L = len(t.text or '')
                if pos < end and pos + L > start:
                    hit.append((t, pos))
                pos += L
            t0, p0 = hit[0]
            before = t0.text[:start - p0]
            tl, pl = hit[-1]
            after = tl.text[end - pl:]
            t0.text = before + new_sub + (after if tl is t0 else '')
            t0.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            for t, _ in hit[1:]:
                t.text = after if t is tl else ''
            if hl:
                Run(t0.getparent(), None).font.highlight_color = WD_COLOR_INDEX.YELLOW
            return True
        self.warn.append(f'replace miss: {old_sub!r} in {full[:40]!r}')
        return False

    # ---------- structure ----------
    def _keep_needed(self, p):
        ppr = p.find(W('pPr'))
        if ppr is not None and ppr.find(W('sectPr')) is not None:
            return True
        for br in p.iter(W('br')):
            if br.get(W('type')) == 'page':
                return True
        return False

    def delete(self, el, log=True):
        if el.getparent() is None:
            return
        if el.tag == W('tbl'):
            if log:
                first = self.text(el.find(W('tr')))[:40]
                self.deleted_rows.append('جدول كامل: ' + ' '.join(first.split())[:60])
            el.getparent().remove(el)
            return
        txt = ' '.join(self.text(el).split())
        if log and txt:
            self.deleted.append(' '.join(txt.split()[:7]))
        if self._keep_needed(el):
            for r in list(el.iter(W('r'))):
                if r.find(W('br')) is None and r.find(W('t')) is not None:
                    r.getparent().remove(r)
            return
        el.getparent().remove(el)

    def delete_range(self, a, b):
        """delete body elements from P[a] to P[b] inclusive (incl. tables between)."""
        start, end = self.P[a], self.P[b]
        els = []
        cur = start
        while cur is not None:
            els.append(cur)
            if cur is end:
                break
            cur = cur.getnext()
        for e in els:
            self.delete(e)

    def new_par(self, fmt_el, text, hl=True):
        p = copy.deepcopy(fmt_el)
        ppr = p.find(W('pPr'))
        if ppr is not None and ppr.find(W('sectPr')) is not None:
            ppr.remove(ppr.find(W('sectPr')))
        rpr = self.base_rpr(fmt_el); rpr_l = self.base_rpr(fmt_el, None, True)
        for ch in list(p):
            if ch.tag != W('pPr'):
                p.remove(ch)
        self._write(p, [(text, 'green' if hl else False)], rpr, rpr_l)
        return p

    def insert_after(self, ref, *els):
        cur = ref
        for e in els:
            cur.addnext(e); cur = e
        return cur

    def move_after(self, ref, els):
        cur = ref
        for e in els:
            e.getparent().remove(e)
            cur.addnext(e); cur = e
        return cur

    # ---------- tables ----------
    @staticmethod
    def rows(tbl):
        return tbl.findall(W('tr'))

    @staticmethod
    def tcs(tr):
        return tr.findall(W('tc'))

    def set_tc(self, tc, text, mode='diff', tr=None):
        ps = tc.findall(W('p'))
        lines = text.split('\n')
        near = tr if tr is not None else tc.getparent()
        while len(ps) < len(lines):
            np_ = copy.deepcopy(ps[-1]); ps[-1].addnext(np_); ps.append(np_)
        for extra in ps[len(lines):]:
            tc.remove(extra)
        runs = []
        for p, line in zip(ps, lines):
            if line == '' and not self.text(p).strip():
                continue
            r = self.set_par(p, line, mode=mode, near=near, force=True)
            if r: runs += r
        return runs

    def set_row(self, tr, texts, mode='diff'):
        cells = self.tcs(tr)
        out = {}
        for i, t in enumerate(texts):
            if t is None or i >= len(cells):
                continue
            out[i] = self.set_tc(cells[i], t, mode, tr)
        return out

    def sync_table(self, tbl, spec, log=True):
        """spec items: ('k', ri, texts) keep/modify; ('n', fmt_ri, texts) new row."""
        trs = self.rows(tbl)
        used = set(); newtrs = []
        for kind, ri, texts in spec:
            if kind == 'k':
                tr = trs[ri]; used.add(ri)
                self.set_row(tr, texts, 'diff')
            else:
                tr = copy.deepcopy(trs[ri])
                for c in self.tcs(tr):
                    for p in c.findall(W('p')):
                        for r in list(p):
                            if r.tag in (W('r'), W('hyperlink')):
                                p.remove(r)
                self.set_row(tr, texts, 'all')
            newtrs.append(tr)
        for i, tr in enumerate(trs):
            if i not in used:
                lab = ' | '.join(x for x in (' '.join(self.text(c).split()) for c in self.tcs(tr)) if x)
                if lab and log:
                    self.deleted_rows.append(lab[:70])
            tbl.remove(tr)
        for tr in newtrs:
            tbl.append(tr)
        return newtrs

    def add_columns(self, tbl, src_idx, n, label_w=None):
        grid = tbl.find(W('tblGrid'))
        cols = grid.findall(W('gridCol'))
        total = sum(int(c.get(W('w'))) for c in cols)
        for _ in range(n):
            nc = copy.deepcopy(cols[src_idx]); cols[src_idx].addnext(nc)
        for tr in self.rows(tbl):
            cs = self.tcs(tr)
            for _ in range(n):
                cs[src_idx].addnext(copy.deepcopy(cs[src_idx]))
        cols = grid.findall(W('gridCol'))
        k = len(cols)
        lw = label_w or int(cols[0].get(W('w')))
        other = (total - lw) // (k - 1)
        widths = [lw] + [other] * (k - 1)
        for c, w in zip(cols, widths):
            c.set(W('w'), str(w))
        for tr in self.rows(tbl):
            for c, w in zip(self.tcs(tr), widths):
                tcpr = c.find(W('tcPr'))
                if tcpr is not None and tcpr.find(W('tcW')) is not None:
                    tcpr.find(W('tcW')).set(W('w'), str(w))
                    tcpr.find(W('tcW')).set(W('type'), 'dxa')

    def clone_table(self, tbl):
        return copy.deepcopy(tbl)

    # ---------- excel link + comment ----------
    def excel_flag(self, runs, xlsx_name, ref, comment):
        if not runs:
            return
        allr = self._as_runs(runs)
        run = allr[-1]
        part = self.doc.part
        rid = part.relate_to(f'{xlsx_name}#{ref}', RT.HYPERLINK, is_external=True)
        hl = allr[0]._r.makeelement(W('hyperlink'), {qn('r:id'): rid, W('history'): '1'})
        allr[0]._r.addprevious(hl)
        for x in allr:
            rp = x._r.find(W('rPr'))
            if rp is not None and rp.find(W('highlight')) is None and self.text(x._r).strip():
                x._r.insert(0, self._mk_rpr(rp, rp.find(W('rtl')) is not None, 'yellow')); x._r.remove(rp)
            hl.append(x._r)
        self.doc.add_comment(self._as_runs([run]), text=comment, author='Claude', initials='CL')

    def _as_runs(self, runs):
        if not isinstance(runs, (list, tuple)):
            runs = [runs]
        out = []
        for r in runs:
            if isinstance(r, Run):
                out.append(r)
            else:
                out.append(Run(r, Paragraph(r.getparent(), self.doc._body)))
        return out

    def comment(self, runs, text):
        runs = self._as_runs(runs) if runs else None
        if runs:
            self.doc.add_comment(runs, text=text, author='Claude', initials='CL')

    def set_widths(self, tbl, widths):
        for c, w in zip(tbl.find(W('tblGrid')).findall(W('gridCol')), widths):
            c.set(W('w'), str(w))
        for tr in self.rows(tbl):
            for c, w in zip(self.tcs(tr), widths):
                tcpr = c.find(W('tcPr'))
                if tcpr is not None and tcpr.find(W('tcW')) is not None:
                    tcpr.find(W('tcW')).set(W('w'), str(w)); tcpr.find(W('tcW')).set(W('type'), 'dxa')

    def build_table(self, src, header, rows, fmt_data=1, fmt_total=None, header_rows=(0,)):
        """clone src table; header: dict hr_index->texts; rows: list of (texts, is_total)."""
        t = copy.deepcopy(src)
        spec = [('k', hi, header.get(hi, [None])) for hi in header_rows]
        for texts, tot in rows:
            spec.append(('n', fmt_total if (tot and fmt_total is not None) else fmt_data, texts))
        self.sync_table(t, spec, log=False)
        return t

    def sub_in_par(self, p, old, new, color='yellow', start=0):
        """replace first occurrence of old (may span runs) keeping other runs; highlight only new text."""
        ts = [t for t in p.iter(W('t'))]
        full = ''.join(t.text or '' for t in ts)
        k = full.find(old, start)
        if k < 0:
            return False
        end = k + len(old); pos = 0; first = None
        for t in ts:
            L = len(t.text or ''); a, b = pos, pos + L; pos = b
            if b <= k or a >= end:
                continue
            r = t.getparent()
            s0 = (t.text or '')[:max(0, k - a)]; s1 = (t.text or '')[max(0, end - a):]
            if first is None:
                first = True
                rp = r.find(W('rPr'))
                keep = rp is not None and rp.find(W('highlight')) is not None
                t.text = s0
                t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                tmp = p.makeelement(W('p'), {})
                runs = self._write(tmp, [(new, False if keep else color)], rp, self.base_rpr(p, None, True))
                if keep:
                    for x in runs:
                        x._r.find(W('rPr')).append(copy.deepcopy(rp.find(W('highlight'))))
                cur = r
                for x in runs:
                    cur.addnext(x._r); cur = x._r
                if s1:
                    tail = copy.deepcopy(r)
                    for c in list(tail):
                        if c.tag not in (W('rPr'), W('t')):
                            tail.remove(c)
                    tt = tail.findall(W('t'))
                    for extra in tt[1:]:
                        tail.remove(extra)
                    tt[0].text = s1
                    cur.addnext(tail)
            else:
                t.text = s1
                t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        return True

    def all_pars(self, with_headers=True):
        roots = [self.body] + ([h._element for h in self._hdr_parts()] if with_headers else [])
        for rt in roots:
            for p in rt.iter(W('p')):
                yield p

    PPR_ORDER = ['pStyle','keepNext','keepLines','pageBreakBefore','framePr','widowControl','numPr','suppressLineNumbers','pBdr','shd','tabs','suppressAutoHyphens','kinsoku','wordWrap','overflowPunct','topLinePunct','autoSpaceDE','autoSpaceDN','bidi','adjustRightInd','snapToGrid','spacing','ind','contextualSpacing','mirrorIndents','suppressOverlap','jc','textDirection','textAlignment','textboxTightWrap','outlineLvl','divId','cnfStyle','rPr','sectPr','pPrChange']

    def ppr_set(self, p, el):
        ppr = p.find(W('pPr'))
        if ppr is None:
            ppr = p.makeelement(W('pPr'), {}); p.insert(0, ppr)
        name = el.tag.split('}')[1]
        for old in ppr.findall(el.tag):
            ppr.remove(old)
        k = self.PPR_ORDER.index(name)
        pos = len(ppr)
        for i, ch in enumerate(ppr):
            n = ch.tag.split('}')[1]
            if n in self.PPR_ORDER and self.PPR_ORDER.index(n) > k:
                pos = i; break
        ppr.insert(pos, el)
        return el

    # ---- glossary: assets/liabilities wording (balance-sheet sense only) ----
    GLOSS = [
        (re.compile(r'(?<![\u0621-\u064A])((?:و|ف)?(?:بال|كال|لل|ال|ب|ل|ك)?)[أا]صول(?![\u0621-\u064A])'), 'موجودات'),
        (re.compile(r'(?<![\u0621-\u064A])((?:و|ف)?(?:بال|كال|لل|ال|ب|ل|ك)?)أصل(?![\u0621-\u064A])'), 'موجود'),
        (re.compile(r'(?<![\u0621-\u064A])((?:و|ف)?(?:بال|كال|لل|ال|ب|ل|ك)?)التزامات(?![\u0621-\u064A])'), 'مطلوبات'),
        (re.compile(r'(?<![\u0621-\u064A])((?:و|ف)?(?:بال|كال|لل|ال|ب|ل|ك)?)التزام(?![\u0621-\u064A])'), 'مطلوب'),
    ]
    GLOSS_SKIP_PAR = ('الاعتراف بالمخصصات', 'بيان الالتزام')
    GLOSS_SKIP_BEFORE = ('الوفاء ', 'بيان ', 'عدم ')
    GLOSS_SKIP_AFTER = (' الأداء', ' أداء', ' الاداء', ' اداء', ' محتملة', ' المحتملة', ' تعاقدية', ' التعاقدية')

    def gloss_text(self, t):
        if any(k in t for k in self.GLOSS_SKIP_PAR):
            return t
        for rx, rep in self.GLOSS:
            def f(m):
                before = t[max(0, m.start() - 12):m.start()]
                after = t[m.end():m.end() + 12]
                if any(before.endswith(b) for b in self.GLOSS_SKIP_BEFORE) or any(after.startswith(a) for a in self.GLOSS_SKIP_AFTER):
                    return m.group(0)
                if m.group(1).startswith('ب') and 'الوفاء' in before:
                    return m.group(0)
                return m.group(1) + rep
            t = rx.sub(f, t)
        return t

    def apply_glossary(self, extra=()):
        n = 0
        for p in self.all_pars(False):
            old = self.text(p)
            if not old.strip():
                continue
            new = self.gloss_text(old)
            for a, b in extra:
                new = new.replace(a, b)
            if new == old:
                continue
            # word-level substitutions keep run formatting
            ow, nw = old.split(' '), new.split(' ')
            if len(ow) == len(nw):
                for a, b in zip(ow, nw):
                    if a != b:
                        self.sub_in_par(p, a, b); n += 1
            else:
                self.set_par(p, new); n += 1
        return n

    def fix_parens(self):
        n = 0
        sw = str.maketrans('()', ')(')
        for p in self.all_pars():
            t = self.text(p)
            depth = 0; bad = False
            for ch in t:
                if ch == ')':
                    depth += 1
                elif ch == '(':
                    depth -= 1
                    if depth < 0:
                        bad = False; break
                    bad = True
            if bad and depth == 0 and t.find(')') < t.find('('):
                for te in p.iter(W('t')):
                    te.text = (te.text or '').translate(sw)
                n += 1
        return n

    def header_tabs(self):
        for s in self.doc.sections:
            width = int(s.page_width.twips - s.left_margin.twips - s.right_margin.twips)
            for hf in (s.header, s.first_page_header, s.even_page_header):
                try:
                    root = hf._element
                except Exception:
                    continue
                for p in root.iter(W('p')):
                    if p.get('QRTAB'):
                        del p.attrib['QRTAB']
                        tabs = p.makeelement(W('tabs'), {})
                        for pos in (4153, 8306):
                            tabs.append(tabs.makeelement(W('tab'), {W('val'): 'clear', W('pos'): str(pos)}))
                        tabs.append(tabs.makeelement(W('tab'), {W('val'): 'right', W('pos'): str(width)}))
                        self.ppr_set(p, tabs)

    # ---- one font, one size everywhere (bold untouched) ----
    def normalize_font(self, name='Sakkal Majalla', half_points=24):
        roots = [self.body] + [h._element for h in self._hdr_parts()]
        n = 0
        for rt in roots:
            for rp in list(rt.iter(W('rPr'))):
                par = rp.getparent()
                if par is None or par.tag not in (W('r'), W('pPr')):
                    continue
                self._font_rpr(rp, name, half_points); n += 1
        try:
            st = self.doc.styles.element
            for rp in st.iter(W('rPr')):
                self._font_rpr(rp, name, half_points)
        except Exception:
            pass
        return n

    RPR_ORDER = ['rStyle', 'rFonts', 'b', 'bCs', 'i', 'iCs', 'caps', 'smallCaps', 'strike', 'dstrike', 'outline', 'shadow', 'emboss', 'imprint', 'noProof', 'snapToGrid', 'vanish', 'webHidden', 'color', 'spacing', 'w', 'kern', 'position', 'sz', 'szCs', 'highlight', 'u', 'effect', 'bdr', 'shd', 'fitText', 'vertAlign', 'rtl', 'cs', 'em', 'lang', 'eastAsianLayout', 'specVanish', 'oMath']

    def _rpr_put(self, rp, el):
        name = el.tag.split('}')[1]
        for old in rp.findall(el.tag):
            rp.remove(old)
        k = self.RPR_ORDER.index(name)
        pos = len(rp)
        for i, ch in enumerate(rp):
            nm = ch.tag.split('}')[1]
            if nm in self.RPR_ORDER and self.RPR_ORDER.index(nm) > k:
                pos = i; break
        rp.insert(pos, el)

    def _font_rpr(self, rp, name, hp):
        rf = rp.find(W('rFonts'))
        if rf is None:
            rf = rp.makeelement(W('rFonts'), {}); self._rpr_put(rp, rf)
        for a in ('asciiTheme', 'hAnsiTheme', 'cstheme', 'eastAsiaTheme'):
            if rf.get(W(a)) is not None:
                del rf.attrib[W(a)]
        for a in ('ascii', 'hAnsi', 'cs'):
            rf.set(W(a), name)
        for t in ('sz', 'szCs'):
            self._rpr_put(rp, rp.makeelement(W(t), {W('val'): str(hp)}))

    def fix_letters(self, headers=True):
        """Farsi yeh/keheh and presentation forms (from PDF text) -> ordinary Arabic letters, without colour:
        they look the same in Word but the dictionary and Ctrl+F missed them (نسخة ٥١). -> paragraphs changed"""
        from .dictionary import letters
        n = 0
        for p in self.all_pars(headers):
            ts = [t for t in p.iter(W('t')) if t.text]
            full = ''.join(t.text for t in ts)
            if not full or letters(full) == full:
                continue
            pos = 0
            for t in ts:
                L = len(t.text)
                if 'ی' in t.text:                    # final or not: decided on the whole paragraph's text
                    chars = list(t.text)
                    for i, c in enumerate(chars):
                        if c == 'ی':
                            nxt = full[pos + i + 1:pos + i + 2]
                            chars[i] = 'ي' if nxt and letters(nxt) != ' ' and ('\u0621' <= nxt <= '\u06FF') and nxt not in '\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669\u060C\u061B\u061F' else 'ى'
                    t.text = ''.join(chars)
                pos += L
                t.text = letters(t.text)
            n += 1
        return n

    def apply_dictionary(self, fn, headers=True, src=None):
        """fn(text) -> corrected text. Changed words only get yellow; positions are exact.
        src: where the change came from («قاموس»), kept for the review screen's tooltip"""
        n = 0
        for p in self.all_pars(headers):
            old = self.text(p)
            if not old.strip():
                continue
            try:
                new = fn(old, any(x.tag == W('tbl') for x in p.iterancestors()) or p.getroottree().getroot() is not self.body.getroottree().getroot())
            except TypeError:
                new = fn(old)
            if new == old:
                continue
            ow, nw = old.split(' '), new.split(' ')
            if len(ow) == len(nw):
                offs, pos = [], 0
                for w in ow:
                    offs.append(pos); pos += len(w) + 1
                for i in range(len(ow) - 1, -1, -1):
                    if ow[i] != nw[i]:
                        self.sub_in_par(p, ow[i], nw[i], start=offs[i]); n += 1
                        if src:
                            self.src.setdefault(p, []).append((nw[i], src, ow[i]))
            else:
                self.set_par(p, new, force=True); n += 1
                if src:
                    self.src.setdefault(p, []).extend((w, src, '') for w in set(nw) - set(ow))
        return n
