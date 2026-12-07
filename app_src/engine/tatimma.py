# -*- coding: utf-8 -*-
"""Buttons on the review page (نسخة ٢٤):
add()    — put the «(تتمة)» headings at the page tops again, the way the program does it (needs Word)
remove() — take every «(تتمة)» heading (and the repeated report title) off all pages
A copy of the file before the change is kept in .targama\\قبل_التتمة.docx"""
import os, shutil

from .docx_edit import Editor
from . import repage, word_pages


def _check_closed(path):
    try:
        os.rename(path, path)                       # fails while Word has the file open
    except OSError:
        raise RuntimeError('ملف الورد مفتوح. احفظه واقفله الأول، وبعدين دوس تاني.')


def _backup(path):
    d = os.path.join(os.path.dirname(path), '.targama')
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(path, os.path.join(d, 'قبل_التتمة.docx'))


def _count(E, P):
    return sum(1 for e in P.kids() if e.tag.endswith('}p') and repage.RX_CONT.search(P.txt(e)) and len(P.txt(e)) < 200)


def remove(path, log=print, stop=None):
    _check_closed(path); _backup(path)
    from .engine import sanitize
    E = Editor(path)
    P = repage.Pager(E, None, path + '.pg.docx', log)
    before = _count(E, P)
    rep_s, rep_e, notes_s, notes_e = P.find_regions()
    if rep_s is not None and rep_e is not None:
        P.clean_region(rep_s, rep_e, 'report')
    if notes_s is not None:
        P.clean_region(notes_s, notes_e, 'notes')
    n = before - _count(E, P)
    sanitize(E.doc); E.doc.save(path)
    _fields(path, log, stop)
    return n


def add(path, log=print, stop=None):
    if not word_pages.available():
        raise RuntimeError('إضافة التتمة محتاجة Word عشان يعرف كل صفحة بتبدأ منين.')
    _check_closed(path); _backup(path)
    from .engine import sanitize
    with word_pages.session(log, stop) as ws:
        E = Editor(path)
        P = repage.Pager(E, ws.page_fn, path + '.pg.docx', log)
        P.run()                                   # cleans the old ones, then adds them where pages start now
        n = _count(E, P)
        sanitize(E.doc); E.doc.save(path)
        try:
            ws.finish(path, None, fit=False)      # page numbers in the contents
        except Exception as ex:
            log('أرقام الصفحات ما اتحدثتش (%s). افتح الملف واضغط Ctrl+A ثم F9.' % ex)
    for f in (path + '.pg.docx',):
        try:
            os.remove(f)
        except OSError:
            pass
    return n


def _fields(path, log, stop):
    if not word_pages.available():
        return
    try:
        with word_pages.session(log, stop) as ws:
            ws.finish(path, None, fit=False)
    except Exception as ex:
        log('أرقام الصفحات ما اتحدثتش (%s). افتح الملف واضغط Ctrl+A ثم F9.' % ex)


def pages(path, log=print, stop=None):
    """page numbers in the contents and in «الإيضاحات ... في الصفحات X إلى Y» under each statement: recalculated by Word"""
    if not word_pages.available():
        raise RuntimeError('تحديث أرقام الصفحات محتاج Word.')
    _check_closed(path)
    with word_pages.session(log, stop) as ws:
        ws.finish(path, None, fit=False)
    return 0
