"""محرك تحديث تقرير التدقيق العربي من الـPDF الإنجليزي + السجل التجاري + الإكسيل."""
import os, re, json, copy, base64, time, traceback
from concurrent.futures import ThreadPoolExecutor
import docx
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from .docx_edit import Editor, W
from . import repage, pdftext, encheck
from .llm import LLM, ApiError, parse_json, make as make_llm

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = os.path.join(os.path.dirname(HERE), 'config')
MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5']
AR = re.compile(r'[ء-ي]')


# ============================ reading inputs ============================
def pdf_pages(path):
    return pdftext.pages(path)


def has_text(pages):
    return sum(len(p.strip()) for p in pages) > 200


def pdf_b64(path):
    return base64.standard_b64encode(open(path, 'rb').read()).decode()


def norm_label(s):
    return re.sub(r'[^a-z]', '', str(s).lower())


def excel_index(path):
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows, allnums = [], {}
    for ws in wb.worksheets:
        for ri, row in enumerate(ws.iter_rows(max_col=60, max_row=4000, values_only=True), 1):
            label, nums = None, []
            for ci, v in enumerate(row, 1):
                if isinstance(v, str) and v.strip():
                    for m in re.finditer(r'\d{1,3}(?:,\d{3})+', v):
                        allnums.setdefault(int(m.group(0).replace(',', '')), (ws.title, f'{get_column_letter(ci)}{ri}'))
                    if label is None and re.search('[A-Za-z]', v):
                        label = v.strip()
                elif isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) >= 1:
                    n = int(abs(v) + 0.5 + 1e-9) * (-1 if v < 0 else 1); nums.append((n, f'{get_column_letter(ci)}{ri}'))
                    allnums.setdefault(abs(n), (ws.title, f'{get_column_letter(ci)}{ri}'))
            if label and nums:
                rows.append((ws.title, norm_label(label), nums))
    wb.close()
    return rows, allnums


RX_NUM = re.compile(r'\(\d{1,3}(?:,\d{3})+\)|\d{1,3}(?:,\d{3})+')


def parse_nums(s):
    out = []
    for m in RX_NUM.finditer(s):
        t = m.group(0); v = int(re.sub(r'[^\d]', '', t))
        out.append(-v if t.startswith('(') else v)
    return out


def excel_conflicts(pages, xl_rows, xl_all):
    """numbers printed in the PDF that the Excel does not contain, with the Excel counterpart when found"""
    conflicts, hashes = [], []
    by_label = {}
    for sheet, lab, nums in xl_rows:
        by_label.setdefault(lab, []).append((sheet, nums))
    for pi, page in enumerate(pages, 1):
        for line in page.split('\n'):
            if '####' in line:
                hashes.append((pi, line.strip()[:90]))
            m = re.match(r'\s*([A-Za-z][A-Za-z ,’\'&/\-().:]*?)\s{2,}(.*)$', line)
            nums = parse_nums(line)
            miss = [n for n in nums if abs(n) >= 1000 and abs(n) not in xl_all]
            if not miss:
                continue
            label = norm_label(m.group(1)) if m else ''
            cands = by_label.get(label, []) if label else []
            best = None
            for sheet, xn in cands:
                big = [(n, c) for n, c in xn if abs(n) >= 1000]
                vals = [abs(n) for n, _ in big]
                hit = sum(1 for n in nums if abs(n) in vals)
                if len(big) >= len(nums) and (best is None or hit > best[0]):
                    best = (hit, sheet, big)
            for n in miss:
                item = {'page': pi, 'line': line.strip()[:90], 'pdf': n, 'excel': None, 'ref': None}
                if best and best[0] >= 1:
                    pos = nums.index(n)
                    _, sheet, big = best
                    # align by position among the numbers of the row (first block of same length)
                    if pos < len(big) and abs(abs(big[pos][0]) - abs(n)) <= max(5, abs(n) * 0.001):
                        item['excel'] = abs(big[pos][0]) * (-1 if n < 0 else 1); item['ref'] = f'{sheet}!{big[pos][1]}'
                if item['excel'] is None and abs(n) >= 10000:
                    # no row match: a number in the Excel that differs only by rounding (1-5)
                    for d in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5):
                        if abs(n) + d in xl_all:
                            sh, cell = xl_all[abs(n) + d]
                            item['excel'] = (abs(n) + d) * (-1 if n < 0 else 1); item['ref'] = f'{sh}!{cell}'; break
                conflicts.append(item)
    return conflicts, hashes


def item(x, src=None, page=None):
    """note -> {'text','page','src'} (page = page of the English PDF / register to open)"""
    if isinstance(x, dict):
        t = str(x.get('text') or x.get('note') or '').strip() or json.dumps(x, ensure_ascii=False)
        try:
            pg = int(x.get('page')) if x.get('page') not in (None, '') else page
        except (TypeError, ValueError):
            pg = page
        sr = x.get('src') if x.get('src') in ('pdf', 'cr') else src
        return {'text': t, 'page': pg, 'src': sr or ('pdf' if pg else None)}
    return {'text': str(x), 'page': page, 'src': src}


def esc(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _runs_html(E, p):
    srcs = [(x[0], x[1], x[2] if len(x) > 2 else '') for x in getattr(E, 'src', {}).get(p, [])]
    out, prev = [], None
    for r in p.iter(W('r')):
        t = ''.join(x.text or '' for x in r.findall(W('t')))
        if not t:
            continue
        rp = r.find(W('rPr')); h = rp.find(W('highlight')) if rp is not None else None
        col = h.get(W('val')) if h is not None else None
        col = col if col in ('yellow', 'green') else None
        if col and srcs and t.strip():           # نسخة ٥٥: «قاموس» / «صياغتك المعتمدة» when the mouse is on it
            hit = next((x for x in srcs if x[0] != '*' and t.strip() == x[0]), None) \
                or next((x for x in srcs if x[0] != '*' and (x[0] in t or t.strip() in x[0])), None) \
                or next((x for x in srcs if x[0] == '*'), None)
            if hit:                              # the old word goes with it, for «رجّعها زي ما كانت»
                col = col + '|' + hit[1] + '|' + (hit[2] if hit[0] != '*' and t.strip() == hit[0] else '')
        if out and prev == col:
            out[-1][0] += t
        else:
            out.append([t, col])
        prev = col
    return ''.join(_mark(c, esc(t)) if c else esc(t) for t, c in out)


def _mark(c, body):
    col, lab, old = (c.split('|') + ['', ''])[:3]
    return '<mark class="%s"%s%s>%s</mark>' % ('g' if col == 'green' else 'y', ' title="%s"' % esc(lab) if lab else '',
                                             ' data-old="%s"' % esc(old).replace('"', '&quot;') if old else '', body)


def _colors(el):
    cs = set()
    for r in el.iter(W('r')):
        t = ''.join(x.text or '' for x in r.findall(W('t')))
        if not t.strip():
            continue
        rp = r.find(W('rPr')); h = rp.find(W('highlight')) if rp is not None else None
        cs.add(h.get(W('val')) if h is not None else None)
    return cs


def auto_phrases(D, en_f=None, held=None):
    """paragraphs that are his approved wording almost word for word -> his wording, numbers from this report"""
    from . import phrases
    from .live import same_numbers
    E = D.E
    D.auto_ph = set()
    if not phrases.count():
        return 0
    n = 0
    for p in list(E.body.iter(W('p'))):
        if any(x.tag == W('tbl') for x in p.iterancestors()):
            continue
        t = ' '.join(E.text(p).split())
        if len(t.split()) < 4:
            continue
        a = phrases.auto(t)
        if not a:
            continue
        new = ' '.join(same_numbers(a, t).split())
        if en_f and held is not None and new != t:      # نسخة ٥٢: not the same as the English -> shown to him first
            if encheck.guard(lambda x, _=None: new, en_f, held, 'صياغتك المعتمدة')(t) == t:
                continue
        if new != t:
            E.set_par(p, new, mode='diff')
            D.auto_ph.add(p)
            E.src[p] = [('*', 'صياغتك المعتمدة')]
            D.ph_old = getattr(D, 'ph_old', {}); D.ph_old[p] = t          # نسخة ٥٥: «رجّع النص زي ما كان»
            n += 1
    return n


_EN_YEAR = re.compile(r'\b(?:for|during)\s+the\s+(?:financial\s+)?year\s+(?:then\s+)?ended\b|\byear\s+ended\b', re.I)
_EN_PERIOD = re.compile(r'\bperiod\s+(?:from|ended|then\s+ended|commencing)\b|\bfor\s+the\s+(?:financial\s+)?period\b', re.I)
_AR_DATE = r'(?:[\d٠-٩]{1,2}\s+\S+\s+[\d٠-٩]{4})'
_AR_FIX = [
    (re.compile(r'(عن|خلال)\s+الفترة\s+من\s+' + _AR_DATE + r'\s+(?:حتى|إلى|الى)\s+'), lambda m: m.group(1) + ' السنة المنتهية في '),
    (re.compile(r'للفترة\s+من\s+' + _AR_DATE + r'\s+(?:حتى|إلى|الى)\s+'), lambda m: 'للسنة المنتهية في '),
    (re.compile(r'(عن|خلال)\s+الفترة\s+المنتهية'), lambda m: m.group(1) + ' السنة المنتهية'),
    (re.compile(r'للفترة\s+المنتهية'), lambda m: 'للسنة المنتهية'),
]
_AR_PERIOD = re.compile(r'(?:عن|خلال)\s+الفترة\s+(?:من|المنتهية)|للفترة\s+(?:من|المنتهية)')


def period_fix(E, pages):
    """the English says only «for the year ended» (no period anywhere): «عن الفترة من … حتى» / «للفترة المنتهية»
    that came from the template, a dictionary line or an approved phrase -> «عن السنة المنتهية في». -> places"""
    en = '\n'.join(pages or [])
    if not en or not _EN_YEAR.search(en) or _EN_PERIOD.search(en):
        return 0

    def fn(t, in_table=None):
        for rx, rep in _AR_FIX:
            t = rx.sub(rep, t)
        return t
    return E.apply_dictionary(fn)


def period_check(E, pages):
    """English has both (this year + a first period in the comparative): more «الفترة» in Arabic than «period»
    in English -> a note to look at them (not changed by itself)"""
    en = '\n'.join(pages or [])
    if not en or not _EN_YEAR.search(en):
        return []
    if not _EN_PERIOD.search(en):
        left = sum(len(re.findall(r'(?:عن|خلال)\s+الفترة|للفترة|الفترة\s+من', E.text(p))) for p in E.all_pars(True))
        if left:
            return ['لسه فيه «الفترة» في %d مكان في الورد، والتقرير الإنجليزي كله «for the year» ومفيهوش period. دوّر على «الفترة» (Ctrl+F) وغيّرها لـ«السنة المنتهية في».' % left]
        return []
    n_ar = sum(len(_AR_PERIOD.findall(E.text(p))) for p in E.all_pars(True))
    n_en = len(_EN_PERIOD.findall(en))
    if n_ar > n_en:
        return ['«عن الفترة / للفترة» مكتوبة في الورد %d مرة، والإنجليزي فيه «period» %d مرة بس والباقي «for the year». دوّر على «الفترة» (Ctrl+F) واتأكد إن كل واحدة مقابلها period في الإنجليزي.' % (n_ar, n_en)]
    return []


def build_review(D):
    """one item per highlighted paragraph / table, in document order, with the matching PDF page"""
    E, items, cur, title = D.E, [], None, ''
    for el in [e for e in E.body if e.tag in (W('p'), W('tbl'))]:
        pg = D.el_page.get(el)
        if pg:
            cur = pg
        if el.tag == W('p'):
            t = ' '.join(E.text(el).split())
            if t and len(t) < 95 and (repage.RX_MAIN.match(t) or repage.RX_SUB.match(t)) and not repage.RX_CONT.search(t):
                title = t
        cs = _colors(el)
        if not (cs & {'yellow', 'green'}):
            continue
        if el.tag == W('p'):
            kind = 'new' if cs == {'green'} else 'edit'
            it = {'kind': kind, 'title': title, 'html': _runs_html(E, el), 'page': cur, 'src': 'pdf'}
            if el in getattr(D, 'auto_ph', ()):
                it['auto_ph'] = True
                if el in getattr(D, 'ph_old', {}):
                    it['ph_old'] = D.ph_old[el]
            if el in D.before and D.before[el] != ' '.join(E.text(el).split()):
                it['before'] = D.before[el]
        else:
            rows = []
            for tr in E.rows(el):
                cells = ''.join('<td>%s</td>' % '<br>'.join(_runs_html(E, p) for p in tc.findall(W('p'))) for tc in E.tcs(tr))
                rows.append('<tr>%s</tr>' % cells)
            kind = 'newtable' if cs == {'green'} else 'table'
            it = {'kind': kind, 'title': title, 'html': '<table>%s</table>' % ''.join(rows), 'page': cur, 'src': 'pdf'}
        items.append(it)
    return items


def fmt_num(n):
    return f'({abs(n):,})' if n < 0 else f'{n:,}'


# ============================ template -> blocks ============================
class Doc:
    def __init__(self, path, log):
        self.E = Editor(path)
        self.log = log
        E = self.E
        E.clear_highlights()
        self.pg = repage.Pager(E, None, path + '.tmp.docx', log)
        rep_s, rep_e, notes_s, notes_e = self.pg.find_regions()
        self.extra_report = None
        if rep_s is not None and rep_e is not None:
            ks = self.pg.kids(); a, b = ks.index(rep_s), ks.index(rep_e)
            to_c = next((e for e in ks[a:b] if self.pg.txt(e).startswith(repage.TO_PREFIX) and repage.RX_CONT.search(self.pg.txt(e))), None)
            self.extra_report = [self.pg.cont_par(rep_s, '')] + ([self.pg.cont_par(to_c, '')] if to_c is not None else [])
            self.pg.clean_region(rep_s, rep_e, 'report')
        if notes_s is not None:
            self.pg.clean_region(notes_s, notes_e, 'notes')
        self.rep_s, self.rep_e, self.notes_s = rep_s, rep_e, notes_s
        self.ids = {}
        for k, el in list(E.P.items()):
            if el.getparent() is None:
                del E.P[k]
            else:
                self.ids[id(el)] = f'P{k}'
        for k, el in E.T.items():
            self.ids[id(el)] = f'T{k}'
        self.new = {}
        self.tail = {}
        self._order = [e for e in E.body if e.tag in (W('p'), W('tbl'))]   # original order, for deleted anchors
        self.el_page = {}      # element -> page of the English PDF (for the review screen)
        self.before = {}       # edited paragraph -> its template text

    def el(self, bid):
        if bid in self.new:
            return self.new[bid]
        if not isinstance(bid, str) or len(bid) < 2:
            return None
        try:
            n = int(bid[1:])
        except ValueError:
            return None
        el = (self.E.P if bid[0] == 'P' else self.E.T).get(n)
        return el if el is not None and el.getparent() is not None else None

    def block(self, el):
        E = self.E
        if el.tag == W('tbl'):
            rows = []
            for tr in E.rows(el):
                rows.append([' / '.join(' '.join(E.text(p).split()) for p in tc.findall(W('p')) if E.text(p).strip()) for tc in E.tcs(tr)])
            return {'id': self.ids[id(el)], 'table': rows}
        t = ' '.join(E.text(el).split())
        return {'id': self.ids[id(el)], 'text': t} if t else None

    def sections(self):
        """split body into sections: front, report, statements (one per section break), one per note"""
        ks = self.pg.kids()
        secs, cur = [], {'title': 'الغلاف والفهرس والمعلومات العامة', 'kind': 'front', 'els': []}
        region = 'front'
        for el in ks:
            if el is self.rep_s:
                secs.append(cur); cur = {'title': 'تقرير مدقق الحسابات المستقل', 'kind': 'report', 'els': []}; region = 'report'
            elif el is self.notes_s:
                secs.append(cur); cur = {'title': self.pg.txt(el), 'kind': 'note', 'els': []}; region = 'notes'
            elif region == 'notes' and self.pg.kind(el, 'notes') == 'main':
                secs.append(cur); cur = {'title': self.pg.txt(el), 'kind': 'note', 'els': []}
            cur['els'].append(el)
            if region in ('report', 'statements') and self.pg.has_sect(el) and el is not self.notes_s:
                secs.append(cur); region = 'statements'
                cur = {'title': '', 'kind': 'statement', 'els': []}
        secs.append(cur)
        secs = [s for s in secs if s['els']]
        for i, s in enumerate(secs):
            s['sid'] = f'S{i}'
            s['blocks'] = [b for b in (self.block(e) for e in s['els'] if id(e) in self.ids) if b]
            if s['kind'] == 'statement':
                first = next((b for b in s['blocks'] if 'table' in b), None)
                labs = [r[0] for r in first['table'] if r and r[0]][:4] if first else []
                s['title'] = 'قائمة مالية: ' + ' | '.join(labs)
        return [s for s in secs if s['blocks']]

    def donors(self):
        E, pg = self.E, self.pg
        d = {'tables': []}
        for el in pg.kids():
            if id(el) not in self.ids:
                continue
            bid = self.ids[id(el)]
            if el.tag == W('tbl'):
                rows = E.rows(el)
                if rows:
                    d['tables'].append({'id': bid, 'cols': len(E.tcs(rows[0])), 'rows': len(rows),
                                        'head': [' '.join(E.text(c).split())[:18] for c in E.tcs(rows[0])]})
                continue
            if self.notes_s is None:
                continue
            k = pg.kind(el, 'notes')
            ks = pg.kids()
            if ks.index(el) < ks.index(self.notes_s):
                continue
            if k == 'main' and 'heading' not in d:
                d['heading'] = bid
            elif k == 'sub' and 'subheading' not in d:
                d['subheading'] = bid
            elif k == 'par' and 'body' not in d and len(pg.txt(el)) > 80:
                d['body'] = bid
        return d

    # ---------- applying a plan ----------
    def anchor(self, after):
        el = self.el(after)
        if el is None:
            return None
        return self.tail.get(id(el), el)

    def raw(self, bid):
        """the template element even if it was deleted (fine as a pattern to copy)"""
        e = self.el(bid)
        if e is not None:
            return e
        if isinstance(bid, str) and len(bid) > 1 and bid[0] in 'PT' and bid[1:].isdigit():
            return (self.E.P if bid[0] == 'P' else self.E.T).get(int(bid[1:]))
        return None

    def el_or_prev(self, bid):
        """the element, or — if it was deleted — the nearest earlier element still in the document"""
        e = self.el(bid)
        if e is not None:
            return e
        raw = None
        if isinstance(bid, str) and len(bid) > 1 and bid[0] in 'PT' and bid[1:].isdigit():
            raw = (self.E.P if bid[0] == 'P' else self.E.T).get(int(bid[1:]))
        if raw is None:
            return None
        try:
            i = self._order.index(raw)
        except ValueError:
            return None
        for k in range(i - 1, -1, -1):
            if self._order[k].getparent() is not None:
                self.E.warn.append('عنصر جديد اتحط بعد أقرب فقرة موجودة (مكانه الأصلي اتحذف) — راجع مكانه.')
                return self.tail.get(id(self._order[k]), self._order[k])
        return None

    def put_after(self, after, new_el):
        base = self.el(after)
        if base is None:
            base = self.el_or_prev(after)
            self.tail[id(base)] = self.tail.get(id(base), base)
        cur = self.tail.get(id(base), base)
        cur.addnext(new_el)
        self.tail[id(base)] = new_el

    def table_spec(self, tbl, rows):
        E = self.E; trs = E.rows(tbl); spec = []
        for r in rows:
            src = r.get('from'); kind = 'k'
            if src is None:
                src = r.get('like', 1); kind = 'n'
            src = max(0, min(int(src), len(trs) - 1))
            n = len(E.tcs(trs[src]))
            cells = list(r.get('cells') or [])
            cells = (cells + [None] * n)[:n]
            cells = [None if c is None else str(c) for c in cells]
            if kind == 'n':
                cells = ['' if c is None else c for c in cells]
            spec.append((kind, src, cells))
        return spec

    def _pg(self, o, page):
        try:
            return int(o.get('page')) if o.get('page') not in (None, '') else page
        except (TypeError, ValueError):
            return page

    def _tm_text(self, o):
        """the op's text, with "=E12" turned into the saved translation -> (text, english ids) or (None, ids)"""
        from . import tm
        t = str(o.get('text', ''))
        near = tm.near_ids(t)
        if near:                                       # "~E12" + "fix": his saved translation with the difference changed
            text, bad = tm.resolve_near(near, o.get('fix'), getattr(self, 'tm_plan', None))
            if bad:
                self.near_bad = getattr(self, 'near_bad', []) + [(bad, (text or '')[:70])]
            return text, near.split('+')
        ids = tm.ref_ids(t)
        if ids:
            return tm.resolve(t, getattr(self, 'tm_plan', None)), ids
        return t, _ids(o.get('en'))

    def apply(self, ops, sec_title='', page=None):
        E = self.E
        known = getattr(self, 'tm_known', None) or {}
        pairs = getattr(self, 'tm_pairs', None)
        if pairs is None:
            pairs = self.tm_pairs = []
        for o in ops or []:
            if not isinstance(o, dict):
                continue
            try:
                op = o.get('op')
                pg = self._pg(o, page)
                if op == 'keep':
                    continue
                if op in ('edit', 'delete') and o.get('id') in known:
                    continue                       # a paragraph from the translation memory stays as it is
                if op == 'edit':
                    el = self.el(o['id'])
                    text, en = self._tm_text(o)
                    if text is None:
                        E.warn.append(f'ترجمة محفوظة مش لاقيها ({o.get("text")}) في "{sec_title[:30]}" — الفقرة {o.get("id")} ما اتعدلتش، راجعها.')
                        continue
                    if el is not None and el.tag == W('p') and text.strip():
                        self.before.setdefault(el, ' '.join(E.text(el).split()))
                        E.set_par(el, text)
                        if pg: self.el_page[el] = pg
                        if en: pairs.append((en, el))
                elif op == 'delete':
                    el = self.el(o['id'])
                    if el is not None:
                        E.delete(el)
                elif op == 'insert_par':
                    like = self.raw(o.get('like')) if o.get('like') else None
                    text, en = self._tm_text(o)
                    if text is None:
                        E.warn.append(f'ترجمة محفوظة مش لاقيها ({o.get("text")}) في "{sec_title[:30]}" — فقرة جديدة ما اتحطتش، راجع الـPDF.')
                        text = ''
                    if like is None or like.tag != W('p'):
                        d = self._donors
                        key = 'body'
                        if len(text) < 95 and repage.RX_SUB.match(text):
                            key = 'subheading'
                        elif len(text) < 95 and repage.RX_MAIN.match(text) and not text.endswith(('.', ':')):
                            key = 'heading'
                        like = self.el(d.get(key) or d.get('body'))
                    if like is None or self.el_or_prev(o.get('after')) is None:
                        E.warn.append(f'insert_par بدون مكان: {text[:40]}'); continue
                    if not text.strip():
                        continue
                    p = E.new_par(like, text, hl=True)
                    self.put_after(o['after'], p)
                    if pg: self.el_page[p] = pg
                    if en: pairs.append((en, p))
                    if o.get('blank_before', True) and E.text(self.tail_prev(p)).strip():
                        b = E.new_par(like, '', hl=False); p.addprevious(b)
                    if o.get('new_id'):
                        self.new[o['new_id']] = p
                elif op == 'table':
                    tbl = self.el(o['id'])
                    if tbl is None or tbl.tag != W('tbl'):
                        continue
                    ac = o.get('add_cols')
                    if ac:
                        E.add_columns(tbl, int(ac.get('copy_col', 1)), int(ac.get('count', 1)))
                    E.sync_table(tbl, self.table_spec(tbl, o.get('rows') or []))
                    if pg: self.el_page[tbl] = pg
                elif op == 'insert_table':
                    src = self.raw(o.get('like'))
                    if src is None or src.tag != W('tbl'):
                        src = self._like_table(o)
                    if src is None or src.tag != W('tbl') or self.el_or_prev(o.get('after')) is None:
                        E.warn.append('insert_table بدون نموذج/مكان'); continue
                    t = copy.deepcopy(src)
                    ac = o.get('add_cols')
                    if ac:
                        E.add_columns(t, int(ac.get('copy_col', 1)), int(ac.get('count', 1)))
                    rows = [dict(r, **{'from': None}) for r in (o.get('rows') or [])]
                    for r in rows:
                        r.pop('from', None)
                    E.sync_table(t, self.table_spec(t, rows), log=False)
                    self.put_after(o['after'], t)
                    if pg: self.el_page[t] = pg
                    if o.get('new_id'):
                        self.new[o['new_id']] = t
            except Exception as ex:
                E.warn.append(f'تعذّر تطبيق عملية في "{sec_title[:30]}": {o.get("op")} {o.get("id", "")} ({ex})')
            # an insert that could not land still gives its new_id a place, so the next inserts that chain after it land
            if o.get('new_id') and o['new_id'] not in self.new and o.get('op', '').startswith('insert'):
                prev = self.el_or_prev(o.get('after'))
                if prev is not None:
                    self.new[o['new_id']] = self.tail.get(id(prev), prev)

    def _like_table(self, o):
        """a pattern table with as many columns as the rows need"""
        rows = o.get('rows') or []
        n = max((len(r.get('cells') or []) for r in rows), default=0)
        best = None
        for t in self.E.T.values():
            try:
                k = len(self.E.tcs(self.E.rows(t)[0]))
            except Exception:
                continue
            if k == n:
                return t
            if best is None or abs(k - n) < abs(len(self.E.tcs(self.E.rows(best)[0])) - n):
                best = t
        return best

    def tail_prev(self, p):
        prev = p.getprevious()
        return prev if prev is not None and prev.tag == W('p') else p


def _ids(v):
    """"E12", ["E12","E13"], "E12+E13" -> ['E12', 'E13']"""
    if isinstance(v, str):
        v = re.split(r'[\s,+،]+', v)
    if not isinstance(v, (list, tuple)):
        return []
    return [str(x).strip() for x in v if re.fullmatch(r'E\d+', str(x).strip())]


# ============================ the model ============================
RULES = '''أنت مترجم ومحرر تقارير مالية مدققة (audit) من الإنجليزية إلى العربية.
معك: (1) النص الكامل للتقرير المدقق الإنجليزي للشركة الجديدة، (2) بيانات السجل التجاري، (3) جزء من ملف ورد عربي لشركة سابقة يُستخدم كقالب.
المطلوب: تحديث القالب ليطابق التقرير الإنجليزي بالضبط، بنفس صياغة وتنسيق القالب.

القواعد:
1. فقرة موجودة في الاثنين ومتطابقة المعنى: اتركها (keep) ولا تعد صياغتها.
2. فقرة موجودة في الاثنين وفيها اختلاف (كلمة زادت/نقصت، رقم، تاريخ، اسم): op=edit وأعد النص الكامل مع تغيير الجزء المختلف فقط وإبقاء باقي الصياغة حرفياً.
3. فقرة أو صف في القالب بلا مقابل في الـPDF: احذفه (delete، أو لا تذكر الصف في rows).
4. محتوى في الـPDF غير موجود في القالب: ترجمه وأضفه في مكانه (insert_par / صف جديد / insert_table).
5. اسم الشركة والملاك والمدراء بالعربية من السجل التجاري حصراً. الأسماء غير الموجودة في السجل (شركات تابعة/شقيقة) تُكتب بالحروف العربية وتضاف ملاحظة في flags.
6. الأرقام من الـPDF كما هي بأرقام إنجليزية (1,234)، السالب بين قوسين (1,234)، والفارغ "-". لا تحسب ولا تصحح. أي رقم أو اسم قانوني غير واضح أو متناقض داخل الـPDF: لا تخمّن، اكتبه كما ورد وأضف ملاحظة في flags.
7. تقسيم السطور مثل الـPDF: ما كان في سطر واحد يبقى سطراً، وما كان في سطرين يبقى سطرين (عناوين، أسماء، عناوين بريدية، رؤوس صفحات).
8. المصطلحات: assets = موجودات، liabilities = مطلوبات (والمفرد: الموجود/المطلوب) بمعنى بنود الميزانية فقط. أبقِ "بيان الالتزام"، "التزامات الأداء"، "الالتزامات المحتملة"، "الوفاء بالتزاماتها". استخدم قاموس المصطلحات المرفق.
9. أرقام الإيضاحات وترقيم العناوين كما في الـPDF (مثال: "8. المخزون"، "10.1. تجارية"). لا تكتب عناوين "(تتمة)" ولا فواصل صفحات؛ البرنامج يضيفها.
10. أرقام الصفحات في الفهرس وجملة "الإيضاحات ... في الصفحات" اتركها كما هي؛ البرنامج يحسبها.
11. "for the year ended" = "عن السنة المنتهية في" (و"للسنة المنتهية في")، و"for the period from ... to ..." = "عن الفترة من ... حتى ...". اتبع الإنجليزي حرفياً في كل مكان (العنوان، رؤوس الصفحات، أعمدة المقارنة، الفقرات): لو القالب أو صياغة معتمدة أو القاموس فيها "الفترة" والإنجليزي بيقول year، اكتب "السنة" (op=edit)، والعكس. لا تعتبرهما نفس المعنى أبداً.

صيغة الإخراج: JSON فقط بدون أي شرح:
{"ops":[
 {"op":"edit","id":"P12","text":"النص الكامل الجديد"},
 {"op":"delete","id":"P13"},
 {"op":"insert_par","after":"P12","text":"...","like":"P10","new_id":"N1"},
 {"op":"table","id":"T5","rows":[{"from":0,"cells":[null,null,"2025",null,"2024"]},{"from":3,"cells":["البند","5","1,234",null,"5,678"]},{"like":3,"cells":["بند جديد","","10","","-"]}]},
 {"op":"insert_table","after":"N1","like":"T12","rows":[{"like":0,"cells":["","إيضاح","2025","","2024"]},{"like":1,"cells":["...","","1","","2"]},{"like":2,"cells":["","","1","","2"]}],"new_id":"N2"}
],"flags":[{"text":"ملاحظة ...","page":12,"src":"pdf"}]}
- أضف لكل عملية (ما عدا delete) حقل "page" = رقم صفحة الـPDF اللي فيها المحتوى المقابل (من علامات [صفحة N]).
- كل ملاحظة في flags: text = الملاحظة، page = رقم صفحة الـPDF اللي فيها الموضوع (من علامات [صفحة N])، src = "pdf" للتقرير الإنجليزي أو "cr" للسجل التجاري.

شرح العمليات:
- أي فقرة لا تذكرها تبقى كما هي.
- في op=table: اكتب كل صفوف الجدول بترتيبها النهائي. "from": رقم صف موجود في القالب (يُعدَّل)، "like": رقم صف يُنسخ تنسيقه لصف جديد. cells بنفس عدد خلايا ذلك الصف بالضبط (بما فيها خلايا الفواصل الفارغة)؛ null = بدون تغيير. الصف الذي لا تذكره يُحذف. لصف المجموع استخدم like/from لصف مجموع.
- "after": رقم العنصر الذي تُضاف بعده الفقرة/الجدول، ويمكن أن يكون new_id لعنصر أضفته قبل. عدة إضافات بعد نفس العنصر تُرتَّب بترتيب ورودها.
- "like" للفقرة: عنصر يُنسخ تنسيقه (اختياري). "like" للجدول: جدول من قائمة الجداول المتاحة بنفس عدد الأعمدة المطلوب؛ إن لم يوجد أضف "add_cols":{"copy_col":1,"count":2}.
'''


# ============================ pipeline ============================
def run(pdf_path, cr_path, xlsx_path, template_path, out_dir, api_key, model, log=print, progress=lambda x: None, llm=None, page_fn=None, word=None, stop=None, xlsx_name=None, out_base=None, provider='claude', effort=None, batch=False, state_dir=None):
    t0 = time.time()
    from . import dictionary
    dict_entries = dictionary.load()
    matcher = dictionary.Matcher(dict_entries)
    terms_en, terms_avoid = dictionary.terms_for_model(dict_entries)
    os.makedirs(out_dir, exist_ok=True)
    # ---- Word (optional but recommended) ----
    word_note = None
    from . import word_pages
    template_src = template_path            # the file the user gave: a .doc is converted afresh every run, so the
                                            # saved replies are keyed by this one (else no-key mode asks message 1 forever)
    own_word = word is None and page_fn is None and word_pages.available()   # Word opened only for its steps, one report at a time
    wturn = None
    try:
        if template_path.lower().endswith('.doc'):
            if word is None and not own_word:
                raise RuntimeError('القالب بصيغة .doc ويحتاج Word لتحويله. احفظه .docx أولاً.')
            try:
                if own_word:
                    with word_pages.session(log, stop) as w_:
                        template_path = w_.to_docx(template_path, os.path.join(out_dir, '_template.docx'))
                else:
                    template_path = word.to_docx(template_path, os.path.join(out_dir, '_template.docx'))
            except Exception as ex:
                raise RuntimeError('تعذّر تحويل القالب من .doc إلى .docx عن طريق Word. افتحه في Word واحفظه .docx وارفعه تاني. (%s)' % str(ex)[:120])
        if page_fn is None and word is not None:
            page_fn = word.page_fn
        # ---- inputs ----
        log('قراءة الملفات...'); progress(0.02)
        pages = pdf_pages(pdf_path)
        pdf_block = None
        if has_text(pages):
            pdf_text = '\n'.join(f'[صفحة {i}]\n{p}' for i, p in enumerate(pages, 1))
            pdf_block = {'type': 'text', 'text': '=== التقرير المدقق الإنجليزي (PDF) ===\n' + pdf_text}
        else:
            log('التقرير صور (scan): هيتبعت للنموذج كملف يقراه مباشرة.')
            pdf_block = {'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': pdf_b64(pdf_path)}}
        reg_flags = []
        rg = {}
        cr_block = None
        try:
            from . import register
            rg = register.read(cr_path)
            if rg.get('name_ar') and rg.get('owners') and rg.get('directors'):
                keep = {k: v for k, v in rg.items() if k not in ('source', 'missing', 'flags')}
                cr_block = {'type': 'text', 'text': '=== السجل التجاري (مقروء من الملف، الأسماء العربية كما وردت حرفياً) ===\n' + json.dumps(keep, ensure_ascii=False, indent=1)}
                if rg.get('missing'):
                    reg_flags.append('حقول لم تُقرأ من السجل: ' + '، '.join(rg['missing']))
                if 'محجوز' in (rg.get('status_ar') or ''):
                    reg_flags.append('حالة السجل التجاري «' + rg['status_ar'] + '» — غير مذكورة في التقرير، قرار الإفصاح لك.')
                if str(rg.get('branches') or '').strip() not in ('', '0'):
                    reg_flags.append('عدد الفروع في السجل: ' + str(rg['branches']) + ' — راجع التقرير.')
                ya = sorted({w for p in rg.get('owners', []) + rg.get('directors', []) for w in (p.get('name_ar') or '').split() if w.endswith('ى')})
                if ya:
                    reg_flags.append('السجل يكتب الياء ألفاً مقصورة في: ' + '، '.join(ya) + ' — اتكتبت زي السجل، غيّرها لـ«ي» لو ده أسلوبكم.')
        except Exception:
            rg = {}
        if cr_block is None:
            cr_pages = pdf_pages(cr_path)
            if has_text(cr_pages):
                part = {k: v for k, v in (rg or {}).items() if k not in ('source', 'missing', 'flags') and v}
                cr_block = {'type': 'text', 'text': '=== السجل التجاري ===\n' + '\n'.join(cr_pages)
                            + ('\n\n=== ما اتقرا من السجل بشكل منظم (ناقص، كمّله من النص فوق) ===\n' + json.dumps(part, ensure_ascii=False, indent=1) if part else '')}
                if part:
                    reg_flags.append('السجل اتقرا ناقص (' + '، '.join((rg or {}).get('missing') or ['الملاك أو المديرين']) + ') — راجع الأسماء العربية.')
            else:
                cr_block = {'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': pdf_b64(cr_path)}}
        xl_rows, xl_all = excel_index(xlsx_path)
        conflicts, hashes = excel_conflicts(pages, xl_rows, xl_all) if has_text(pages) else ([], [])
        log(f'الإكسيل: {len(xl_all)} رقم. أرقام في الـPDF غير موجودة في الإكسيل: {len(conflicts)}')

        D = Doc(template_path, log)
        E = D.E
        secs = D.sections()
        D._donors = donors = D.donors()
        log(f'القالب: {len(secs)} قسم.'); progress(0.05)

        manual = provider == 'manual'
        if manual:
            from .manual import ManualLLM
            llm, batch, effort = llm or ManualLLM(log), True, None
            log('وضع بدون مفتاح: الأسئلة هتتنقل لـClaude العادي بالنسخ واللصق.')
        llm = llm or make_llm(provider, api_key, model, log, stop, effort)
        use_batch = bool(batch) and getattr(llm, 'supports_batch', False)
        if batch and not use_batch:
            log('وضع الدفعة مش متاح مع المزوّد ده؛ هيشتغل بالوضع العادي.')
        if effort in ('low', 'medium', 'high'):
            log('مستوى تفكير النموذج: ' + {'low': 'منخفض', 'medium': 'متوسط', 'high': 'عالي'}[effort])
        # batch requests run later than 5 minutes, so the 1-hour cache keeps the PDF cached between the calls
        cr_block['cache_control'] = {'type': 'ephemeral', 'ttl': '1h'} if use_batch and provider == 'claude' else {'type': 'ephemeral'}
        bstate = batch_state(state_dir, [pdf_path, cr_path, xlsx_path, template_src], provider, '' if manual else model, effort) if use_batch else {}
        if manual:
            llm.state = bstate
        # ---- translation memory: exact English paragraphs translated and approved before (نسخة ٤٢) ----
        from . import tm
        units, tmp = [], None
        D.tm_plan, D.tm_known, D.tm_pairs = {}, {}, []
        if has_text(pages):
            try:
                if use_batch and 'tm' not in bstate and (bstate.get('outline') or bstate.get('answers')):
                    tmp = None                     # a run started by an older version: its message 1 had no marks
                else:
                    units = pdftext.units(pdf_path)
                    if use_batch and isinstance(bstate.get('tm'), dict):
                        tmp = bstate['tm']
                    else:
                        tpars = [(D.ids[id(el)], E.text(el)) for el in E.P.values()
                                 if id(el) in D.ids and el.getparent() is not None and E.text(el).strip()]
                        tmp = tm.prepare(units, tpars)
                        if use_batch:
                            bstate['tm'] = tmp; bstate['save']()
                    pdf_block['text'] = '=== التقرير المدقق الإنجليزي (PDF) ===\n' + tm.pdf_text(units, tmp)
                    D.tm_plan, D.tm_known = tmp, tm.known_pids(tmp)
                    st = tmp.get('stat') or {}
                    sent = st.get('units', 0) - st.get('same', 0) - st.get('have', 0)
                    log('ذاكرة الترجمة (%d فقرة محفوظة): من %d فقرة إنجليزي، %d زي القالب حرفياً و%d ترجمتها محفوظة — مش هيتبعتوا لـClaude. %d هيتبعتوا.'
                        % (tm.count(), st.get('units', 0), st.get('same', 0), st.get('have', 0), sent))
                    if st.get('near'):
                        log('ومنهم %d فقرة شبه المحفوظ: Claude هيعدّل على ترجمتك المعتمدة بدل ما يترجمها من الأول.' % st['near'])
                    if st.get('slot'):
                        log('منهم %d فقرة ثابتة اتغيّر فيها بس اسم الشركة أو التواريخ أو المبالغ، والبرنامج حط الجديد مكانهم.' % st['slot'])
            except Exception as ex:
                units, tmp = [], None
                D.tm_plan, D.tm_known = {}, {}
                log('تنبيه: ذاكرة الترجمة ما اشتغلتش في التقرير ده (%s)، هيتبعت كله زي الأول.' % ex)
        phrases_block = ''
        try:
            from . import phrases
            phrases_block = phrases.for_prompt([E.text(el) for el in E.P.values() if el.getparent() is not None])
            if phrases_block:
                log('صياغاتك المعتمدة: %d صياغة اتبعتت مع التقرير.' % phrases_block.count('\n- '))
        except Exception as ex:
            log('تنبيه: الصياغات المعتمدة ما اتبعتتش (%s).' % ex)
        system = [{'type': 'text', 'text': RULES + (tm.RULE if units else '') + '\nقاموس المصطلحات (إنجليزي ← العربي الصحيح):\n' + json.dumps(terms_en, ensure_ascii=False)
                   + '\nكلمات لا تُستخدم أبداً في الترجمة، واستخدم بدلها الكلمة الصحيحة (الغلط ← الصح):\n' + json.dumps(terms_avoid, ensure_ascii=False)
                   + phrases_block
                   + '\n\nعناصر التنسيق المتاحة للنسخ (donors):\n' + json.dumps(donors, ensure_ascii=False)}]
        ctx = [pdf_block, cr_block]

        # ---- 1) outline: match template sections with PDF sections ----
        log('مطابقة أقسام القالب مع أقسام التقرير...')
        outline_q = ('هذه قائمة أقسام القالب العربي بالترتيب:\n' + json.dumps([{'sid': s['sid'], 'title': s['title'], 'kind': s['kind']} for s in secs], ensure_ascii=False)
                     + '\n\nطابِق كل قسم في الـPDF (الغلاف والفهرس والمعلومات العامة، تقرير المدقق، كل قائمة مالية، وكل إيضاح رئيسي برقمه) مع قسم القالب المقابل له في المعنى.'
                     ' أخرج JSON فقط: {"company_old_ar":"اسم الشركة في القالب","company_new_ar":"اسم الشركة الجديد من السجل التجاري بصيغة القالب (مثال: شركة ... ذ.م.م)",'
                     '"sections":[{"pdf":"عنوان القسم في الـPDF كما ورد (بالإنجليزية ورقمه)","tpl":"S3 أو null إن لم يوجد مقابل","page":"رقم أول صفحة للقسم في الـPDF"}],"flags":[]}'
                     ' القائمة بترتيب الـPDF وتشمل كل أقسامه. أقسام القالب التي لا تذكرها ستُحذف.')
        if bstate.get('outline'):
            outline = bstate['outline']
            log('  (المطابقة محفوظة من التشغيل السابق)')
        else:
            outline = llm.ask(system, ctx + [{'type': 'text', 'text': outline_q}], 8000)
            if use_batch:
                bstate['outline'] = outline; bstate['save']()
        if isinstance(D.tm_plan, dict):
            nm = ' '.join(str(outline.get('company_new_ar') or '').split())
            cw_ = company_word(nm) if nm else None
            D.tm_plan['co_ar'] = cw_(nm) if cw_ else nm
        flags = [item(x, 'cr', 1) for x in reg_flags] + ([word_note] if word_note else []) + list(outline.get('flags') or [])
        by_sid = {s['sid']: s for s in secs}
        plan, used = [], set()
        for it in outline.get('sections') or []:
            sid = it.get('tpl')
            if sid in by_sid and sid not in used:
                used.add(sid); plan.append((it.get('pdf') or '', by_sid[sid], D._pg(it, None)))
            else:
                plan.append((it.get('pdf') or '', None, D._pg(it, None)))
        progress(0.1)

        # ---- 2) per-section plans ----
        jobs = []      # (order, pdf_title, sec or None, blocks chunk, anchor id)
        last_anchor = None
        for pdf_title, sec, spage in plan:
            if sec is not None:
                if spage:
                    for el in sec['els']:
                        D.el_page.setdefault(el, spage)
                bl = sec['blocks']
                chunks = [bl[i:i + 45] for i in range(0, len(bl), 45)]
                for ci, ch in enumerate(chunks):
                    jobs.append((pdf_title, sec, ch, None, ci, len(chunks), spage))
                last_anchor = bl[-1]['id']
            else:
                jobs.append((pdf_title, None, [], last_anchor, 0, 1, spage))
                # later new sections chain after the same anchor in order (handled by put_after)

        def make_q(job):
            """question text for one job, or a ready result dict when no model call is needed"""
            pdf_title, sec, blocks, anchor, ci, n, _sp = job
            if sec is not None:
                kp = D.tm_known
                blocks = [{'id': b['id'], 'known': kp[b['id']]} if b.get('id') in kp else b for b in blocks]
                q = (f'قسم الـPDF: "{pdf_title}"\nقسم القالب المقابل ("{sec["title"]}")' + (f' — الجزء {ci + 1} من {n}' if n > 1 else '') + ':\n'
                     + json.dumps(blocks, ensure_ascii=False)
                     + '\n\nحدّث هذه العناصر لتطابق قسم الـPDF المذكور حسب القواعد.'
                     + (' عالج فقط ما يقابل هذه العناصر من القسم، والمحتوى الجديد الذي يقع بينها.' if n > 1 else ' أضف أي محتوى من هذا القسم في الـPDF غير موجود في القالب.'))
            else:
                if anchor is None:
                    return {'ops': [], 'flags': [f'قسم جديد بلا مكان: {pdf_title}']}
                q = (f'قسم الـPDF: "{pdf_title}" غير موجود في القالب إطلاقاً.\nترجمه كاملاً وأضفه بعد العنصر "{anchor}" باستخدام insert_par و insert_table فقط '
                     f'(أول عملية after="{anchor}" ثم كل عملية after=new_id للعنصر السابق). ابدأ بعنوان الإيضاح برقمه. اختر like للجداول من قائمة donors بعدد أعمدة مناسب.')
            return q

        def do(job):
            q = make_q(job)
            return q if isinstance(q, dict) else llm.ask(system, ctx + [{'type': 'text', 'text': q}])

        # header lines (asked together with the sections in batch mode)
        hp = {}
        for hi, hf in enumerate(E._hdr_parts()):
            for pi_, p in enumerate(hf._element.iter(W('p'))):
                if E.text(p).strip():
                    hp[f'H{hi}_{pi_}'] = p
        hq = None
        if hp:
            hq = ('هذه أسطر رؤوس الصفحات (headers) في القالب، كل عنصر سطر:\n' + json.dumps({k: ' '.join(E.text(p).split()) for k, p in hp.items()}, ensure_ascii=False)
                  + '\nحدّثها لتطابق رؤوس صفحات الـPDF (اسم الشركة من السجل، اسم البيان، التاريخ). إن كان السطر في الـPDF سطرين اكتب النص بفاصل \\n.'
                  ' لا تغيّر "(بالريال القطري)" ولا التاريخ إلا إن اختلف. أخرج JSON: {"edits":{"H0_1":"النص الجديد"},"flags":[]}. اذكر فقط ما يتغير.')
        hres_pre = None

        results = [None] * len(jobs)
        fatal = []
        done = [0]
        def wrap(i):
            if stop and stop():
                results[i] = {'ops': []}; return
            try:
                results[i] = do(jobs[i])
            except ApiError as ex:
                if ex.fatal:
                    fatal.append(ex)
                results[i] = {'ops': [], 'flags': [f'القسم "{jobs[i][0]}" لم يُعالج ({ex}) — راجعه يدوياً.']}
            except Exception as ex:
                results[i] = {'ops': [], 'flags': [f'القسم "{jobs[i][0]}" لم يُعالج ({ex}) — راجعه يدوياً.']}
            done[0] += 1; progress(0.1 + 0.6 * done[0] / len(jobs)); log(f'  تم {done[0]} من {len(jobs)}: {jobs[i][0][:50]}')
        log(f'ترجمة ومطابقة {len(jobs)} جزء...')
        if use_batch:
            reqs = []
            for i, job in enumerate(jobs):
                q = make_q(job)
                if isinstance(q, dict):
                    results[i] = q
                else:
                    reqs.append((f's{i}', system, ctx + [{'type': 'text', 'text': q}], 24000))
            if hq:
                reqs.append(('hdr', system, ctx + [{'type': 'text', 'text': hq}], 6000))
            got = llm.batch(reqs, bstate, progress=lambda f: progress(0.1 + 0.6 * f))
            for i in range(len(jobs)):
                if results[i] is None:
                    results[i] = got.get(f's{i}') or {'ops': [], 'flags': [f'القسم "{jobs[i][0]}" لم يُعالج — راجعه يدوياً.']}
            hres_pre = got.get('hdr')
        else:
            # first job alone to warm the prompt cache, the rest three at a time
            if jobs:
                wrap(0)
            if not fatal:
                with ThreadPoolExecutor(3) as ex:
                    list(ex.map(wrap, range(1, len(jobs))))
        if fatal:
            raise fatal[0]
        if stop and stop():
            raise ApiError('اتوقف بطلبك.', fatal=True)

        # ---- 3) apply ----
        log('تطبيق التعديلات على الورد...'); progress(0.72)
        for sec in secs:
            if sec['sid'] not in used:
                for el in sec['els']:
                    if not D.pg.has_sect(el):
                        E.delete(el)
        for job, res in zip(jobs, results):
            D.apply(res.get('ops'), job[0], job[6])
            same = res.get('same')
            if isinstance(same, dict):
                for pid_, ids_ in same.items():
                    if pid_ not in D.tm_known:
                        D.tm_pairs.append((_ids(ids_), D.el(pid_)))
            for f in (res.get('flags') or []):         # every section's notes (before نسخة ٥٨ only the last one's were kept)
                f = item(f)
                f['text'] = f'{job[0][:40]}: ' + f['text']
                flags.append(f)
        for sid_, pid_ in (D.tm_plan.get('same') or {}).items():
            D.tm_pairs.append((sid_.split('+'), D.el(pid_)))

        for why_, t_ in getattr(D, 'near_bad', []):
            flags.append('فقرة شبه المحفوظ اتحطت بترجمتك المعتمدة، بس %s. راجعها على الإنجليزي: «%s…»' % (why_, t_))

        # ---- 3b) notes in the PDF's order (the template may have them in another order) ----
        try:
            moved = reorder_notes(E, D, plan)
            if moved:
                log('ترتيب الإيضاحات اتظبط زي الـPDF (%d إيضاح اتنقل).' % moved)
                flags.append('ترتيب الإيضاحات اتغير عن القالب عشان يطابق الـPDF (%d إيضاح اتنقل) — راجع الترتيب.' % moved)
        except Exception as ex:
            log('تنبيه: ترتيب الإيضاحات ما اتظبطش (%s).' % ex)

        # ---- 4) headers ----
        log('رؤوس الصفحات...')
        if hp:
            try:
                hres = hres_pre if hres_pre is not None else llm.ask(system, ctx + [{'type': 'text', 'text': hq}], 6000)
                for k, t in (hres.get('edits') or {}).items():
                    p = hp.get(k)
                    if p is None or not str(t).strip():
                        continue
                    lines = str(t).split('\n')
                    clones = [copy.deepcopy(p) for _ in lines[1:]]
                    E.set_par(p, lines[0], force=True)
                    cur = p
                    for c, ln in zip(clones, lines[1:]):
                        E.set_par(c, ln, mode='all', force=True); cur.addnext(c); cur = c
                flags += list(hres.get('flags') or [])
            except Exception as ex:
                flags.append(f'رؤوس الصفحات لم تُحدَّث ({ex}) — راجعها.')
        fix_header_units(E)

        # ---- 5) fixed wording, brackets ----
        en_f = encheck.facts(pages if has_text(pages) else [])   # نسخة ٥٢: what the English says, to hold back changes that disagree
        held = []
        E.fix_letters()                        # ی / ک from the PDFs -> ي / ى / ك, so the dictionary finds them (نسخة ٥١)
        try:                                   # paragraphs the user rewrote in earlier reports
            from . import memory
            memory.apply_wording(E, log, chk=lambda o, n: encheck.guard(lambda t, _=None: n, en_f, held, 'صياغتك المحفوظة')(o))
        except Exception as ex:
            log('تنبيه: الصياغات المحفوظة ما اتطبقتش (%s).' % ex)
        try:                                   # his approved wording, put in by itself when it is the same paragraph (نسخة ٥١)
            nph = auto_phrases(D, en_f, held)
            if nph:
                log('صياغاتك المعتمدة: اتحطت لوحدها مكان %d فقرة (متعلّمة بالأصفر).' % nph)
        except Exception as ex:
            log('تنبيه: الصياغات المعتمدة ما اتحطتش لوحدها (%s).' % ex)
        n1 = E.apply_dictionary(encheck.guard(matcher.apply, en_f, held), src='قاموس')
        if held:
            log('%d تغيير من القاموس/صياغاتك ما اتعملش لوحده لأنه مش زي التقرير الإنجليزي — هتلاقيه في المراجعة «مستنية موافقتك».' % len(held))
        try:                                   # «عن الفترة» where the English says «for the year» (نسخة ٥١)
            npf = period_fix(E, pages if has_text(pages) else [])
            if npf:
                log('«عن الفترة» اتغيرت لـ«عن السنة المنتهية في» في %d مكان، لأن التقرير الإنجليزي بيقول for the year.' % npf)
                flags.append('اتغيرت «عن الفترة ...» لـ«عن السنة المنتهية في ...» في %d مكان، لأن التقرير الإنجليزي بيقول «for the year» ومفيهوش «period». راجعهم (متعلّمين بالأصفر).' % npf)
            for t in period_check(E, pages if has_text(pages) else []):
                flags.append(t)
        except Exception as ex:
            log('تنبيه: فحص «عن الفترة / عن السنة» ما اشتغلش (%s).' % ex)
        try:                                   # «شركة» always before the company's name (his rule)
            cw = company_word((rg or {}).get('name_ar') or '')
            if cw:
                n1 += E.apply_dictionary(cw)
        except Exception as ex:
            log('تنبيه: كلمة «شركة» قبل اسم الشركة ما اتحطتش (%s).' % ex)
        n2 = E.fix_parens()
        E.normalize_font('Sakkal Majalla', 24)
        log(f'القاموس: {n1} كلمة اتصلحت، الأقواس: {n2}')

        # ---- 6) Excel conflicts ----
        xl_name = xlsx_name or os.path.basename(xlsx_path)
        conf_notes = []
        for c in conflicts:
            a = fmt_num(c['pdf']).strip('()')
            hits = [p for p in E.body.iter(W('p')) if a in E.text(p)]
            if c['excel'] is None:
                conf_notes.append(item(f'الرقم {fmt_num(c["pdf"])} في الـPDF غير موجود في الإكسيل ولم يُعثر على مقابله. السطر: {c["line"]}', 'pdf', c['page']))
                continue
            b = fmt_num(c['excel']).strip('()')
            if len(hits) != 1:
                conf_notes.append(item(f'PDF {fmt_num(c["pdf"])} / الإكسيل {fmt_num(c["excel"])} ({c["ref"]}) — لم يُستبدل تلقائياً (الرقم يظهر {len(hits)} مرة في الورد). السطر: {c["line"]}', 'pdf', c['page']))
                continue
            p = hits[0]
            E.sub_in_par(p, a, b)
            runs = [r for r in p.iter(W('r')) if E.text(r) == b] or [r for r in p.iter(W('r')) if b in E.text(r)]
            try:
                E.excel_flag(runs, xl_name, c['ref'], f'رقم مختلف بين الملفين. تم وضع رقم الإكسيل {fmt_num(c["excel"])} — الـPDF مكتوب فيه {fmt_num(c["pdf"])}. المصدر: {c["ref"]}. Ctrl+Click يفتح الخلية.')
            except Exception:
                pass
            conf_notes.append(item(f'تم وضع رقم الإكسيل {fmt_num(c["excel"])} بدل رقم الـPDF {fmt_num(c["pdf"])} — {c["ref"]}', 'pdf', c['page']))
        for pi_, ln in hashes:
            conf_notes.append(item(f'الـPDF يظهر "####" (رقم غير ظاهر). راجعه من الإكسيل. السطر: {ln}', 'pdf', pi_))

        # ---- 7) pages: continuation headings + page-number fields ----
        progress(0.8)
        base = out_base or os.path.splitext(os.path.basename(pdf_path))[0]
        out_path = os.path.join(out_dir, base + '_عربي.docx')
        if own_word:
            try:
                wturn = word_pages.turn(log, stop); wturn.__enter__()
                word = word_pages.WordSession(); log('تم تشغيل Word في الخلفية لحساب الصفحات.')
                page_fn = word.page_fn
                if not word.has_font('Sakkal Majalla'):
                    word_note = 'الخط Sakkal Majalla مش متسطب: أماكن الصفحات والتتمة تقريبية.'
                    flags.append(word_note)
            except Exception as ex:
                if stop and stop():
                    raise
                log(f'تنبيه: تعذّر تشغيل Word ({ex}). هيتم التحديث بدون ضبط الصفحات والتتمة.')
        if page_fn is not None:
            log('ضبط الصفحات والتتمة (قد يأخذ دقائق)...')
            try:
                finish_pages(D, page_fn, out_path)
            except Exception as ex:
                flags.append(f'ضبط الصفحات/التتمة لم يكتمل ({ex}).'); log(traceback.format_exc()[-600:])
        else:
            flags.append('لم يتم ضبط الصفحات والتتمة لأن Word غير متاح.')
        E.normalize_font('Sakkal Majalla', 24)
        try:
            review = build_review(D)
        except Exception:
            review = []; log('تعذّر تجهيز شاشة المراجعة: ' + traceback.format_exc()[-300:])
        try:
            from .fixhdr import split_header_rows, bold_defined, renumber_notes, renumber_main
            split_header_rows(E.doc)          # header: one line per row, like his approved reports
            from .fixhdr import header_currency
            header_currency(E.doc)            # «(بالريال القطري)» in the left cell of the date row
            bold_defined(E.doc)               # («الشركة») always bold
            rm = renumber_main(E.doc)         # 1, 2, 4 -> 1, 2, 3 (statements' note column follows)
            if rm:
                log('ترقيم الإيضاحات الرئيسية اتصلح: ' + '، '.join('%s←%s' % (n, o) for o, n in rm[:12]))
                flags.append('ترقيم الإيضاحات الرئيسية اتصلح عن الإنجليزي (ومعاه عمود «إيضاح» في القوائم): ' + '، '.join('%s بقى %s' % (o, n) for o, n in rm[:12]))
            from .fixhdr import fix_note_refs
            rn = renumber_notes(E.doc)        # 3.1, 3.3 -> 3.1, 3.2 whatever the English did
            fr = fix_note_refs(E.doc)         # «إيضاح» column -> the note whose title matches the row
            from .fixhdr import note_range
            note_range(E.doc)                 # «الإيضاحات المبينة 1 إلى N»
            if fr:
                flags.append('رقم الإيضاح في القوائم اتصلح ليطابق عنوان الإيضاح: ' + '، '.join('«%s» %s بقى %s' % x for x in fr[:15]))
            if rn:
                log('ترقيم الإيضاحات الفرعية اتصلح: ' + '، '.join('%s←%s' % (n, o) for o, n in rn[:12]))
                flags.append('ترقيم الإيضاحات الفرعية اتصلح عن الإنجليزي: ' + '، '.join('%s بقى %s' % (o, n) for o, n in rn[:12]))
        except Exception:
            pass
        sanitize(E.doc)
        if units:
            try:
                npend = tm.save_pending(out_dir, D.tm_pairs, units, E.text, lambda el: el.getparent() is not None, base, (D.tm_plan or {}).get('co_ar') or '')
                if npend:
                    log('ذاكرة الترجمة: %d فقرة من التقرير ده هتتحفظ في الذاكرة لما تدوس «تسليم نهائي» أو «علّمه من المعتمدة».' % npend)
            except Exception as ex:
                log('تنبيه: فقرات ذاكرة الترجمة ما اتحفظتش (%s).' % ex)
        E.doc.save(out_path)
        pdf_prev = None
        if word is not None:
            try:
                log('تحديث أرقام الصفحات وعمل نسخة PDF للمعاينة...')
                pdf_prev = os.path.join(out_dir, base + '_معاينة.pdf')
                for n_ in (word.finish(out_path, pdf_prev) or []):
                    flags.append(n_); log(n_)
            except Exception as ex:
                pdf_prev = None
                flags.append(f'تحديث أرقام الصفحات لم يتم ({ex}). افتح الملف واضغط Ctrl+A ثم F9.')
        for f in (out_path + '.tmp.docx', template_path + '.tmp.docx'):
            try:
                os.remove(f)
            except OSError:
                pass
        try:                                   # untouched copy, to learn the user's word fixes at delivery
            from . import learn
            learn.keep_original(out_path)
        except Exception:
            pass

        # ---- 8) report ----
        rep_path = os.path.join(out_dir, base + '_ملاحظات.docx')
        flags = [item(x) for x in flags + [w for w in E.warn if not w.startswith('special-par')] + E.notes]
        seen_ = set(); flags = [x for x in flags if not (x['text'] in seen_ or seen_.add(x['text']))]
        write_report(rep_path, base, conf_notes, flags, E.deleted, E.deleted_rows)
        try:
            items = review + encheck.held_items(held, 0) + [dict(kind='conflict', title='فرق أرقام PDF / إكسيل', html=esc(c['text']), page=c.get('page'), src=c.get('src') or 'pdf') for c in conf_notes] \
                + [dict(kind='flag', title='ملاحظة', html=esc(f['text']), page=f.get('page'), src=f.get('src') or 'pdf') for f in flags] \
                + [dict(kind='deleted', title='فقرة محذوفة من القالب', html=esc(t) + ' …', page=None, src=None) for t in E.deleted] \
                + [dict(kind='deleted', title='صف/جدول محذوف من القالب', html=esc(t), page=None, src=None) for t in E.deleted_rows]
            for i, it in enumerate(items):
                it['id'] = i
            json.dump({'title': base, 'docx': os.path.basename(out_path), 'notes': os.path.basename(rep_path),
                       'pdf': os.path.basename(pdf_path), 'cr': os.path.basename(cr_path), 'items': items, 'done': {},
                       'company': {'name_ar': (rg or {}).get('name_ar') or '', 'cr': (rg or {}).get('cr_number') or ''},
                       'dict_applied': dictionary.signature(dict_entries), 'en': en_f, 'auto_ph': [it['id'] for it in items if it.get('auto_ph')]},
                      open(os.path.join(out_dir, 'مراجعة.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception:
            log('تعذّر حفظ بيانات المراجعة: ' + traceback.format_exc()[-300:])
        if bstate.get('path') and not manual:     # no-key answers are kept, so a re-run costs no new messages
            try:
                os.remove(bstate['path'])
            except OSError:
                pass
        progress(1.0)
        u = llm.usage if hasattr(llm, 'usage') else {}
        log(f'تم في {round((time.time() - t0) / 60, 1)} دقيقة.' + ('' if manual else f' استخدام النموذج: {u}'))
        return {'docx': out_path, 'notes': rep_path, 'pdf': pdf_prev if pdf_prev and os.path.exists(pdf_prev) else None,
                'usage': u, 'conflicts': conf_notes, 'flags': flags, 'deleted': E.deleted, 'deleted_rows': E.deleted_rows}
    finally:
        if word is not None:
            word.close()
        if own_word and wturn is not None:
            try:
                wturn.__exit__(None, None, None)
            except RuntimeError:
                pass


def reorder_notes(E, D, plan):
    """move each note (with whatever was added after it) so the notes follow the PDF's order. Section breaks stay
    where they are (a landscape page keeps its table): notes are reordered inside each section. -> notes moved"""
    body = E.body
    notes = [sec for _t, sec, _p in plan if sec is not None and sec.get('kind') == 'note']
    if len(notes) < 2:
        return 0
    is_sect = lambda k: k.tag == W('p') and k.find(W('pPr') + '/' + W('sectPr')) is not None
    kids = [k for k in body.iterchildren() if k.tag in (W('p'), W('tbl'))]
    pos = {id(k): i for i, k in enumerate(kids)}

    def first_el(sec):
        alive = [e for e in sec['els'] if id(e) in pos]
        return min(alive, key=lambda e: pos[id(e)]) if alive else None
    starts = [(first_el(sec), sec) for sec in notes]
    starts = [x for x in starts if x[0] is not None]
    by_body = sorted(starts, key=lambda x: pos[id(x[0])])
    if len(by_body) < 2 or [id(x[1]) for x in by_body] == [id(x[1]) for x in starts]:
        return 0
    seg = {}                                           # section number of each note's start
    n_sect = 0
    marks = []
    for k in kids:
        marks.append(n_sect)
        if is_sect(k):
            n_sect += 1
    pdf_rank = {id(sec): r for r, (_e, sec) in enumerate(starts)}
    moved = 0
    groups = {}
    for el, sec in by_body:
        groups.setdefault(marks[pos[id(el)]], []).append((el, sec))
    for g, items in groups.items():
        if len(items) < 2:
            continue
        want = sorted(items, key=lambda x: pdf_rank[id(x[1])])
        if [id(x[1]) for x in want] == [id(x[1]) for x in items]:
            continue
        # block of each note: from its start to the next note's start in this section, or to the section's end
        blocks = {}
        for j, (el, sec) in enumerate(items):
            a = pos[id(el)]
            if j + 1 < len(items):
                b = pos[id(items[j + 1][0])]
            else:
                b = a
                while b < len(kids) and marks[b] == g and not is_sect(kids[b]):
                    b += 1
            blocks[id(sec)] = [k for k in kids[a:b] if not is_sect(k)]
        tail = blocks[id(items[-1][1])]
        anchor = tail[-1].getnext() if tail else None
        for _el, sec in items:
            for k in blocks[id(sec)]:
                body.remove(k)
        for _el, sec in want:
            for k in blocks[id(sec)]:
                if anchor is not None:
                    anchor.addprevious(k)
                else:
                    body.append(k)
        moved += sum(1 for a, b in zip(items, want) if a[1] is not b[1])
    return moved


LEGAL = r'(?:ذ\.?\s*م\.?\s*م\.?|ش\.?\s*م\.?\s*[قخع]\.?|ش\.?\s*ش\.?\s*و\.?|ذات\s+مسؤولية\s+محدودة)'


def company_word(name_ar):
    """-> fn(text) that writes «شركة» before every mention of the company that lacks it
    («مطعم بيت الوالده» -> «شركة مطعم بيت الوالده», «لمطعم …» -> «لشركة مطعم …»); None if not needed"""
    name = ' '.join((name_ar or '').split())
    core = re.sub(LEGAL + r'\s*$', '', name).strip(' .،,-')
    if len(core) < 3 or core.startswith(('شركة', 'الشركة')):
        return None
    words = core.split()
    rx = re.compile(r'(?<![\u0600-\u06FF])([وفلب]{0,2})(' + r'\s+'.join(re.escape(w) for w in words) + r')(?![\u0600-\u06FF])')

    def fn(text, in_table=None):
        out, last = [], 0
        for m in rx.finditer(text):
            before = text[max(0, m.start() - 12):m.start()]
            if re.search(r'شركة\s*$', before):
                continue
            out.append(text[last:m.start()] + m.group(1) + 'شركة ' + m.group(2))
            last = m.end()
        if not out:
            return text
        return ''.join(out) + text[last:]
    return fn


PPR_ORDER = ['pStyle', 'keepNext', 'keepLines', 'pageBreakBefore', 'framePr', 'widowControl', 'numPr',
             'suppressLineNumbers', 'pBdr', 'shd', 'tabs', 'suppressAutoHyphens', 'kinsoku', 'wordWrap',
             'overflowPunct', 'topLinePunct', 'autoSpaceDE', 'autoSpaceDN', 'bidi', 'adjustRightInd', 'snapToGrid',
             'spacing', 'ind', 'contextualSpacing', 'mirrorIndents', 'suppressOverlap', 'jc', 'textDirection',
             'textAlignment', 'textboxTightWrap', 'outlineLvl', 'divId', 'cnfStyle', 'rPr', 'sectPr', 'pPrChange']
LVL_ORDER = ['start', 'numFmt', 'lvlRestart', 'pStyle', 'isLgl', 'suff', 'lvlText', 'lvlPicBulletId', 'legacy',
             'lvlJc', 'pPr', 'rPr']


def _reorder(el, order):
    rank = {n: i for i, n in enumerate(order)}
    kids = list(el)
    key = lambda c: rank.get(c.tag.split('}')[-1], len(order)) if isinstance(c.tag, str) else len(order)
    if [key(c) for c in kids] != sorted(key(c) for c in kids):
        for c in sorted(kids, key=key):      # stable: same-rank children keep their order
            el.append(c)
        return 1
    return 0


def sanitize(doc):
    """things Word refuses as 'corrupted' even though most readers accept them:
    paragraph properties out of the schema's order, numbering levels out of order, duplicate bookmarks"""
    n = 0
    roots = [doc.element.body]
    for s in doc.sections:
        for hf in (s.header, s.first_page_header, s.even_page_header, s.footer, s.first_page_footer, s.even_page_footer):
            try:
                if not hf.is_linked_to_previous:
                    roots.append(hf._element)
            except Exception:
                pass
    try:
        roots.append(doc.styles.element)
    except Exception:
        pass
    for r in roots:
        for ppr in r.iter(W('pPr')):
            n += _reorder(ppr, PPR_ORDER)
    try:
        num = doc.part.numbering_part.element
        for lvl in num.iter(W('lvl')):
            n += _reorder(lvl, LVL_ORDER)
            for ppr in lvl.iter(W('pPr')):
                n += _reorder(ppr, PPR_ORDER)
    except Exception:
        pass
    fix_bookmarks(doc.element.body)
    return n


def fix_bookmarks(root):
    """copied paragraphs bring copies of their bookmarks; Word calls a file with duplicate bookmarks 'corrupted'.
    Keep the first bookmark of each name and give every bookmark its own id."""
    seen, drop_ids, n = set(), set(), 0
    for bs in list(root.iter(W('bookmarkStart'))):
        name = bs.get(W('name'))
        if name in seen:
            drop_ids.add(id(bs)); bs.getparent().remove(bs); continue
        seen.add(name)
    # pair starts/ends by document order of the old id, then renumber
    open_ids, new_id = {}, 0
    for el in list(root.iter(W('bookmarkStart'), W('bookmarkEnd'))):
        old = el.get(W('id'))
        if el.tag == W('bookmarkStart'):
            new_id += 1
            open_ids.setdefault(old, []).append(str(new_id))
            el.set(W('id'), str(new_id))
        else:
            q = open_ids.get(old)
            if q:
                el.set(W('id'), q.pop(0))
            else:
                el.getparent().remove(el); n += 1        # an end without its start
    return n


def batch_state(state_dir, files, provider, model, effort):
    """saved progress of a batch run, keyed by the input files' content, so re-running the same files after a
    restart picks up the same batch instead of paying again"""
    import hashlib
    h = hashlib.sha1()
    for f in files:
        try:
            with open(f, 'rb') as fh:
                h.update(hashlib.sha1(fh.read()).digest())
        except OSError:
            h.update(b'-')
    h.update(f'{provider}|{model}|{effort}'.encode('utf-8'))
    st = {}
    path = None
    if state_dir:
        os.makedirs(state_dir, exist_ok=True)
        path = os.path.join(state_dir, h.hexdigest()[:16] + '.json')
        try:
            with open(path, encoding='utf-8') as fh:
                st = json.load(fh)
            if time.time() - st.get('t', time.time()) > 25 * 86400:     # results are kept by the provider for a limited time
                st = {}
        except (OSError, ValueError):
            st = {}
    st.setdefault('t', time.time())

    def save():
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump({k: v for k, v in st.items() if k not in ('save', 'path')}, fh, ensure_ascii=False)
    st['save'], st['path'] = save, path
    return st


def fix_header_units(E):
    """statement/notes headers: date line and (بالريال القطري) on one line, brackets fixed"""
    QR = '(بالريال القطري)'
    for hf in E._hdr_parts():
        root = hf._element
        ps = list(root.iter(W('p')))
        if not any('بالريال' in E.text(p) for p in ps):
            continue
        date_p = None
        for p in ps:
            t = E.text(p)
            if 'بالريال' in t and not re.search(r'\d{4}', t):
                p.getparent().remove(p)
            elif re.search(r'\d{4}', t):
                date_p = p
        if date_p is None:
            continue
        hl = [E.text(r) for r in date_p.iter(W('r')) if r.find(W('rPr')) is not None and r.find(W('rPr')).find(W('highlight')) is not None]
        txt = ' '.join(E.text(date_p).replace('(', ' ').replace(')', ' ').replace('بالريال القطري', ' ').split())
        rp = E.base_rpr(date_p); rl = E.base_rpr(date_p, None, True)
        segs = [(w + ' ', any(w in h for h in hl)) for w in txt.split(' ')]
        E._write(date_p, segs, rp, rl)
        r = date_p.makeelement(W('r'), {}); r.append(E._mk_rpr(rp, True, None)); r.append(r.makeelement(W('tab'), {})); date_p.append(r)
        tmp = date_p.makeelement(W('p'), {})
        for x in E._write(tmp, [(QR, False)], rp, rl):
            date_p.append(x._r)
        date_p.set('QRTAB', '1')
    E.header_tabs()
    for p in E.all_pars():
        if p.get('QRTAB'):
            del p.attrib['QRTAB']


def finish_pages(D, page_fn, tmp_path):
    E = D.E
    P = repage.Pager(E, page_fn, tmp_path + '.tmp.docx', D.log)
    rep_s, rep_e, notes_s, notes_e = P.find_regions()
    if rep_s is not None and rep_e is not None:
        extra = D.extra_report
        if extra:
            # refresh the company line of the continuation block from the current report
            ks = P.kids(); a, b = ks.index(rep_s), ks.index(rep_e)
            to = next((e for e in ks[a:b] if P.txt(e).startswith(repage.TO_PREFIX)), None)
            extra = [P.cont_par(rep_s, '')] + ([P.cont_par(to)] if to is not None else [])
        P.clean_region(rep_s, rep_e, 'report')
        P.run_region(rep_s, rep_e, 'report', extra)
    if notes_s is not None:
        P.clean_region(notes_s, notes_e, 'notes')
        P.run_region(notes_s, notes_e, 'notes')
    if rep_e is None or notes_s is None:
        return
    # statements: drop padding blank lines until each one fits its page
    for _ in range(40):
        ks = P.kids(); pg = P.pages()
        a, b = ks.index(rep_e), ks.index(notes_s)
        secs, cur = [], []
        for e in ks[a + 1:b]:
            cur.append(e)
            if P.has_sect(e):
                secs.append(cur); cur = []
        changed = False
        for sec in secs:
            first, last = pg[ks.index(sec[0])][0], pg[ks.index(sec[-1])][1]
            blanks = [e for e in sec if P.is_blank(e)]
            span = any(e.tag == W('tbl') and pg[ks.index(e)][1] > pg[ks.index(e)][0] for e in sec)
            if last > first and blanks and not span:
                x = blanks[len(blanks) // 2]; x.getparent().remove(x); changed = True
        if not changed:
            break
    # bookmarks + fields
    ks = P.kids()
    ri = ks.index(rep_e)
    sect_after = [i for i, e in enumerate(ks) if P.has_sect(e) and ri <= i < ks.index(notes_s)]
    stm = [ks[i + 1] for i in sect_after]
    gen = next((e for e in ks if e.tag == W('tbl') and 'سجل تجاري' in E.text(e)), None)
    marks = {'pg_rep_s': rep_s, 'pg_rep_e': rep_e, 'pg_notes_s': notes_s, 'pg_notes_e': ks[-1]}
    if gen is not None:
        marks['pg_gen'] = gen
    for i, e in enumerate(stm):
        marks[f'pg_st{i}'] = e
    for n, (name, el) in enumerate(marks.items()):
        repage.add_bookmark(el, name, 9100 + n)
    toc = next((e for e in ks if e.tag == W('tbl') and 'رقم الصفحة' in E.text(e)), None)
    if toc is not None:
        si = 0
        for tr in E.rows(toc)[1:]:
            tcs = E.tcs(tr)
            title = ' '.join(E.text(tr).replace('ـ', '').split())
            if not title or len(tcs) < 2:
                continue
            if 'معلومات عامة' in title:
                names = ('pg_gen',)
            elif 'مدقق' in title:
                names = ('pg_rep_s', 'pg_rep_e')
            elif 'إيضاحات' in title or 'ايضاحات' in title:
                names = ('pg_notes_s', 'pg_notes_e')
            elif 'بيان' in title or 'قائمة' in title:
                names = (f'pg_st{si}',); si += 1
            else:
                continue
            if any(n not in marks for n in names):
                continue
            p = tcs[0].find(W('p'))
            rpl = E.base_rpr(p, None, True)
            if rpl is None:
                rpl = E.base_rpr(p)
            for r in list(p.iter(W('r'))):
                r.getparent().remove(r)
            for k, n in enumerate(names):
                if k:
                    r = p.makeelement(W('r'), {}); r.append(E._mk_rpr(rpl, False, None)); t = r.makeelement(W('t'), {}); t.text = '‎-‎'; r.append(t); p.append(r)
                r = p.makeelement(W('r'), {}); r.append(E._mk_rpr(rpl, False, None)); t = r.makeelement(W('t'), {}); t.text = '0'; r.append(t); p.append(r)
                repage.field_runs(r, n, 0)
    for p in E.body.iter(W('p')):
        t = E.text(p)
        if 'الصفحات' in t and re.search('الإيض|الايض', t.replace('ـ', '')):
            seen, nums = False, []
            for r in p.iter(W('r')):
                x = E.text(r)
                if 'الصفحات' in x:
                    seen = True
                elif seen and re.fullmatch(r'\d+', x.strip() or '-'):
                    nums.append(r)
            for r, n in zip(nums[:2], ('pg_notes_s', 'pg_notes_e')):
                repage.field_runs(r, n, E.text(r).strip())
    st = E.doc.settings.element
    for x in st.findall(W('updateFields')):
        st.remove(x)
    st.insert(0, st.makeelement(W('updateFields'), {W('val'): 'true'}))


def write_report(path, title, conflicts, flags, deleted, deleted_rows):
    d = docx.Document()
    st = d.styles['Normal']; st.font.name = 'Arial'; st.font.size = Pt(11)
    st.element.rPr.rFonts.set(qn('w:cs'), 'Arial')
    def P(t, bold=False, size=None):
        p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        ppr = p._p.get_or_add_pPr(); ppr.append(ppr.makeelement(qn('w:bidi'), {}))
        r = p.add_run(t); r.bold = bold; r.font.rtl = True
        if size:
            r.font.size = Pt(size)
    P(f'تقرير المراجعة — {title}', True, 15)
    P('الأخضر في ملف الورد = إضافة جديدة. الأصفر = تعديل على موجود أو رقم مأخوذ من الإكسيل.')
    P(f'أولاً: فروق الأرقام بين الـPDF والإكسيل ({len(conflicts)})', True, 13)
    for i, c in enumerate(conflicts or ['لا يوجد'], 1):
        P(f'{i}) {c}')
    def where(x):
        if not x.get('page'):
            return ''
        return ' — صفحة %s في %s' % (x['page'], 'السجل التجاري' if x.get('src') == 'cr' else 'التقرير الإنجليزي')
    conflicts = [c['text'] + where(c) for c in conflicts]
    fl = [f['text'] + where(f) for f in flags]
    P(f'ثانياً: ملاحظات تحتاج مراجعة ({len(fl)})', True, 13)
    for i, c in enumerate(fl or ['لا يوجد'], 1):
        P(f'{i}) {c}')
    P(f'ثالثاً: الفقرات المحذوفة ({len(deleted)}) — أول كلماتها', True, 13)
    for i, c in enumerate(deleted, 1):
        P(f'{i}. {c} ...')
    P(f'رابعاً: صفوف وجداول محذوفة ({len(deleted_rows)})', True, 13)
    for i, c in enumerate(deleted_rows, 1):
        P(f'{i}. {c}')
    d.save(path)
