# -*- coding: utf-8 -*-
"""Microsoft Word through comtypes (Windows + installed Word only): page numbers, .doc -> .docx,
field update, PDF preview. Every call is wrapped by the caller; nothing here is required to get a report."""
import os, sys
import docx
from .docx_edit import W

WD_PAGE = 3            # wdActiveEndPageNumber
WD_DOCX = 16           # wdFormatDocumentDefault
WD_PDF = 17            # wdFormatPDF


def available():
    return sys.platform == 'win32'


# ---- one report at a time uses Word; the others wait their turn (their translation keeps going meanwhile) ----
import threading, time
from contextlib import contextmanager
WORD_LOCK = threading.Lock()
WAITING = [0]


@contextmanager
def turn(log=print, stop=None):
    """hold Word for this report; logs when it has to wait for another report"""
    if not WORD_LOCK.acquire(blocking=False):
        WAITING[0] += 1
        log('مستني الورد: فيه تقرير تاني بيستخدمه دلوقتي، هيكمل أول ما يخلص...')
        try:
            while not WORD_LOCK.acquire(timeout=2):
                if stop and stop():
                    raise RuntimeError('اتوقف بطلبك.')
        finally:
            WAITING[0] -= 1
        log('دور الورد جه، كمّلنا.')
    try:
        yield
    finally:
        WORD_LOCK.release()


@contextmanager
def session(log=print, stop=None):
    """a Word session for one step, inside this report's turn"""
    with turn(log, stop):
        ws = WordSession()
        try:
            yield ws
        finally:
            ws.close()


def _next_id(body):
    ids = [int(x) for x in (b.get(W('id')) for b in body.iter(W('bookmarkStart'))) if x and x.lstrip('-').isdigit()]
    return (max(ids) if ids else 0) + 1


def _mark(el, name, bid, at_end):
    ps = [el] if el.tag == W('p') else list(el.iter(W('p')))
    p = ps[-1] if at_end else ps[0]
    s = p.makeelement(W('bookmarkStart'), {W('id'): str(bid), W('name'): name})
    e = p.makeelement(W('bookmarkEnd'), {W('id'): str(bid)})
    if at_end:
        p.append(s); p.append(e)
    else:
        idx = 1 if p.find(W('pPr')) is not None else 0
        p.insert(idx, e); p.insert(idx, s)


class WordSession:
    def __init__(self, fonts=True):
        import comtypes, comtypes.client
        try:
            comtypes.CoInitialize()
        except Exception:
            pass
        self.app = comtypes.client.CreateObject('Word.Application')
        self.app.Visible = False
        self.app.DisplayAlerts = 0
        self.fonts = set()
        if fonts:                                   # reading every font name is slow; only the report needs it
            try:
                self.fonts = {self.app.FontNames.Item(i) for i in range(1, self.app.FontNames.Count + 1)}
            except Exception:
                self.fonts = set()

    def has_font(self, name):
        return (not self.fonts) or name in self.fonts

    def close(self):
        try:
            self.app.Quit(False)
        except Exception:
            pass

    def _open(self, path, ro=True):
        # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
        try:
            return self.app.Documents.Open(os.path.abspath(path), False, ro, False)
        except Exception:
            # Word thinks the file is damaged: let it repair it quietly (OpenAndRepair is the 13th argument)
            return self.app.Documents.Open(os.path.abspath(path), False, ro, False, '', '', False, '', '', 0, 0, False, True)

    def to_docx(self, src, dst):
        d = self._open(src)
        try:
            d.SaveAs2(os.path.abspath(dst), WD_DOCX)
        finally:
            d.Close(False)
        return dst

    def page_fn(self, path, keys, pdf=None):
        d = docx.Document(path)
        kids = [e for e in d.element.body if e.tag in (W('p'), W('tbl'))]
        base = _next_id(d.element.body) + 10
        for i, k in enumerate(kids):
            _mark(k, '_pa%d' % i, base + 2 * i, False)
            _mark(k, '_pb%d' % i, base + 2 * i + 1, True)
        tmp = os.path.abspath(path) + '.pg.docx'
        d.save(tmp)
        doc = self._open(tmp)
        try:
            doc.Repaginate()
            bm = doc.Bookmarks
            out = []
            for i in range(len(kids)):
                a = bm.Item('_pa%d' % i).Range.Information(WD_PAGE)
                b = bm.Item('_pb%d' % i).Range.Information(WD_PAGE)
                out.append((int(a), int(b)))
            return out
        finally:
            try:
                doc.Close(False)
            except Exception:
                pass
            try:
                os.remove(tmp)
            except OSError:
                pass

    # ---------- statements: one page each ----------
    STATEMENT_KEYS = ('بيان المركز المالي', 'بيان الأرباح', 'بيان التغيرات', 'بيان التدفقات')
    MAX_ROUNDS = 8

    @staticmethod
    def _norm(t):
        return ' '.join((t or '').replace('\u0640', '').split())

    def _sec_pages(self, doc, i):
        r = doc.Sections.Item(i).Range
        a = doc.Range(r.Start, r.Start).Information(WD_PAGE)
        e = max(r.Start, r.End - 1)
        b = doc.Range(e, e).Information(WD_PAGE)
        return int(a), int(b)

    def _statement_sections(self, doc):
        out = []
        for i in range(1, doc.Sections.Count + 1):
            try:
                h = self._norm(doc.Sections.Item(i).Headers.Item(1).Range.Text)
            except Exception:
                continue
            name = next((k for k in self.STATEMENT_KEYS if k in h), None)
            if name and not any(o[1] == name for o in out):
                out.append((i, name))
        return out

    def _tighten(self, rng):
        # walk with First/Next: Paragraphs.Item(k) restarts from the top every time, so a long section took minutes
        par = rng.Paragraphs.First
        end = rng.End
        guard = 0
        while par is not None and guard < 5000:
            guard += 1
            try:
                p = par.Format
                if p.SpaceBefore > 0:
                    p.SpaceBefore = round(p.SpaceBefore * 0.7, 1)
                if p.SpaceAfter > 0:
                    p.SpaceAfter = round(p.SpaceAfter * 0.7, 1)
                rule = p.LineSpacingRule
                if rule in (3, 4):                          # at least / exactly (points)
                    if p.LineSpacing > 9:
                        p.LineSpacing = max(9, round(p.LineSpacing * 0.94, 1))
                elif rule in (0, 1, 2, 5):                  # single / 1.5 / double / multiple (12 pt = single)
                    cur = {0: 12.0, 1: 18.0, 2: 24.0}.get(rule, p.LineSpacing)
                    new = max(10.0, round(cur * 0.94, 1))
                    if new < cur:
                        p.LineSpacingRule = 5
                        p.LineSpacing = new
            except Exception:
                pass
            try:
                if par.Range.End >= end:
                    break
                par = par.Next(1)
            except Exception:
                break

    def fit_statements(self, doc):
        notes = []
        doc.Repaginate()
        for idx, name in self._statement_sections(doc):
            a, b = self._sec_pages(doc, idx)
            rounds = 0
            while b > a and rounds < self.MAX_ROUNDS:
                rounds += 1
                self._tighten(doc.Sections.Item(idx).Range)
                doc.Repaginate()
                a, b = self._sec_pages(doc, idx)
            if rounds and b == a:
                notes.append('%s: المسافات اتضيّقت %d مرة لحد ما دخل في صفحة واحدة (الخط ما اتصغّرش).' % (name, rounds))
            elif b > a:
                notes.append('%s: لسه أطول من صفحة بعد تضييق المسافات %d مرة. راجعه يدوياً.' % (name, rounds))
        return notes

    def finish(self, path, pdf_path=None, fit=True):
        """statements on one page each, update all fields (TOC page numbers), save, optional PDF preview"""
        doc = self._open(path, ro=False)
        notes = []
        try:
            if fit:
                try:
                    notes = self.fit_statements(doc)
                except Exception as ex:
                    notes = ['تضييق مسافات القوائم المالية لم يتم (%s).' % ex]
            doc.Repaginate()
            doc.Fields.Update()
            for i in range(1, doc.Sections.Count + 1):
                s = doc.Sections.Item(i)
                for hf in (s.Headers, s.Footers):
                    for k in range(1, hf.Count + 1):
                        try:
                            hf.Item(k).Range.Fields.Update()
                        except Exception:
                            pass
            # SaveAs2, not Save: if Word had to repair the file it opened it as a new document,
            # and Save would then pop a hidden "Save this file" dialog and wait forever
            doc.SaveAs2(os.path.abspath(path), WD_DOCX)
            if pdf_path:
                doc.ExportAsFixedFormat(os.path.abspath(pdf_path), WD_PDF)
        finally:
            doc.Close(False)
        return notes
