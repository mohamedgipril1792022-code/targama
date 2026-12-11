# -*- coding: utf-8 -*-
"""PDF -> text per page, keeping table columns apart (pure Python via pdfminer, no external tools).

lines(path) is read once per file (cached); pages() is the page text the model gets, and units() splits the
English prose into paragraphs for the translation memory (نسخة ٤٢)."""
import os, re
from . import pdfwords as P

_CACHE = {}


def lines(path):
    """-> per page [(top, line_text, n_cells, is_arabic_row)]"""
    try:
        k = (os.path.abspath(path), os.path.getmtime(path), os.path.getsize(path))
    except OSError:
        k = None
    if k and k in _CACHE:
        return _CACHE[k]
    out = []
    for W_, H_, words in P.pages_words(path):
        pl = []
        for top, cells in P.segments(words, gap=10.0, row_tol=3.5):
            ar_row = sum(1 for c in cells if c[3]) > len(cells) / 2
            cs = sorted(cells, key=lambda c: c[0], reverse=ar_row)
            parts = []
            prev = None
            for x0, x1, text, is_ar, ws in cs:
                if prev is not None:
                    gap = (prev - x1) if ar_row else (x0 - prev)
                    parts.append('    ' if gap > 14 else ' ')
                parts.append(text)
                prev = x0 if ar_row else x1
            pl.append((top, ''.join(parts), len(cells), ar_row))
        out.append(pl)
    if k:
        if len(_CACHE) >= 4:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[k] = out
    return out


def pages(path):
    return ['\n'.join(t for _top, t, _n, _a in pl) for pl in lines(path)]


BULLET = re.compile(r'^(?:[•·▪●○◦\-–—*]|\(?[a-zA-Z]\)|\(?[ivxIVX]{1,4}\)|\d{1,2}(?:\.\d{1,2})*\.?\s)')
LETTER = re.compile(r'[A-Za-z]{2,}')


def _prose(text, n, ar):
    """an English text line (not a table row, not Arabic, not just numbers)"""
    if ar or n > 1 or '    ' in text:
        return False
    return len(LETTER.findall(text)) >= 2


def units(path):
    """English paragraphs: [{'id': 'E12', 'page': 3, 'text': '...'}] plus table rows as {'id': None, ...}.
    A new paragraph starts at a bigger gap between lines, a bullet/number, or after a short heading line."""
    out, n = [], 0
    for pi, pl in enumerate(lines(path), 1):
        prose = [(top, t) for top, t, k, a in pl if _prose(t, k, a)]
        gaps = sorted(b[0] - a[0] for a, b in zip(prose, prose[1:]) if 4 < b[0] - a[0] < 40)
        step = gaps[len(gaps) // 2] if gaps else 14.0
        cur, prev = None, None
        for top, t, k, a in pl:
            t = ' '.join(t.split())
            if not t:
                continue
            if not _prose(t, k, a):
                if cur:
                    out.append(cur); cur = None
                out.append({'id': None, 'page': pi, 'text': t})
                prev = None
                continue
            new = cur is None or prev is None
            if not new:
                ptop, pt = prev
                short_head = len(pt.split()) <= 8 and not pt.endswith(('.', ',', ';', ':', 'and', 'or', 'the', 'of'))
                new = (top - ptop) > step * 1.45 or bool(BULLET.match(t)) or (short_head and t[:1].isupper())
            if new:
                if cur:
                    out.append(cur)
                n += 1
                cur = {'id': 'E%d' % n, 'page': pi, 'text': t}
            else:
                cur['text'] += ' ' + t
            prev = (top, t)
        if cur:
            out.append(cur)
    return out


def has_text(pg):
    return sum(len(p.strip()) for p in pg) > 200
