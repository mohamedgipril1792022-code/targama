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
    _repair(path, log)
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


def _repair(path, log):
    """before Word recounts pages: lost section breaks / end-of-notes bookmark back (else «Error! Bookmark not defined»)"""
    try:
        from . import fixhdr
        o = os.path.join(os.path.dirname(path), '.targama', 'original.docx')
        if os.path.exists(o):
            nb, nf = fixhdr.fix(path, o)
            if nb or nf:
                log('اتصلّح %d فاصل سكشن و%d رقم صفحة.' % (nb, nf))
    except Exception as ex:
        log('تصليح الهيدرز ما اشتغلش (%s).' % ex)


def _fields(path, log, stop):
    if not word_pages.available():
        return
    try:
        with word_pages.session(log, stop) as ws:
            ws.finish(path, None, fit=False)
    except Exception as ex:
        log('أرقام الصفحات ما اتحدثتش (%s). افتح الملف واضغط Ctrl+A ثم F9.' % ex)


def note_range(path):
    """«الإيضاحات المبينة 1 إلى N»: N = the last main note number in the notes; returns N or None"""
    import re
    from .docx_edit import W
    from .engine import sanitize
    E = Editor(path)
    P = repage.Pager(E, None, path + '.pg.docx', print)
    _, _, notes_s, notes_e = P.find_regions()
    if notes_s is None:
        return None
    ks = P.kids(); a = ks.index(notes_s); b = ks.index(notes_e) if notes_e in ks else len(ks)
    last = 0
    for e in ks[a:b + 1]:
        if e.tag != W('p'):
            continue
        m = re.match(r'^\s*(\d{1,3})\s*[.\-–]\s*(?!\d)\S', P.txt(e))
        if m:
            last = max(last, int(m.group(1)))
    if not last:
        return None
    changed = False
    for p in E.body.iter(W('p')):
        t = E.text(p).replace('ـ', '')
        if not ('الصفحات' in t and re.search('الإيض|الايض', t)):
            continue
        nums = []
        for r in p.iter(W('r')):
            x = E.text(r)
            if 'الصفحات' in x:
                break
            if re.fullmatch(r'\d+', x.strip() or '-'):
                nums.append(r)
        if len(nums) >= 2:
            tt = nums[1].find(W('t'))
            if tt is not None and tt.text.strip() != str(last):
                tt.text = tt.text.replace(tt.text.strip(), str(last)); changed = True
    if changed:
        sanitize(E.doc); E.doc.save(path)
    return last


def pages(path, log=print, stop=None):
    """page numbers in the contents and in «الإيضاحات ... في الصفحات X إلى Y» under each statement: recalculated by Word;
    the note range «1 إلى N» follows the last note"""
    if not word_pages.available():
        raise RuntimeError('تحديث أرقام الصفحات محتاج Word.')
    _check_closed(path)
    _repair(path, log)
    try:
        n = note_range(path)
        if n:
            log('الإيضاحات من 1 إلى %d.' % n)
    except Exception as ex:
        log('أرقام الإيضاحات ما اتحدثتش (%s).' % ex)
    with word_pages.session(log, stop) as ws:
        ws.finish(path, None, fit=False)
    return 0
