# -*- coding: utf-8 -*-
"""PDF -> words with positions (pure Python, pdfminer.six). No OCR, no LLM."""
import re, unicodedata

AR = re.compile('[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]')


def fix_word(t):
    """PDF stores Arabic as presentation forms in visual (reversed) order.
    Reverse the characters first, then expand each form (so ligatures
    such as lam-alef keep their order), giving the logical word."""
    if not AR.search(t):
        return t
    out = ''.join(unicodedata.normalize('NFKC', c) for c in reversed(t))
    return out


def _slanted(c):
    """a letter of a watermark written across the page («DRAFT»). Text turned by exactly 90° is not one"""
    m = [abs(x) for x in c.matrix[:4]]
    k = max(m) or 1
    return m[0] > .05 * k and m[1] > .05 * k and m[2] > .05 * k


def pages_words(path, x_tol=2.0, y_tol=3.0):
    """Return [(page_width, page_height, [word dict])]."""
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTChar, LAParams, LTContainer
    res = []

    def chars(o):
        if isinstance(o, LTChar):
            yield o
        elif isinstance(o, LTContainer):
            for c in o:
                yield from chars(c)
    for pg in extract_pages(path, laparams=LAParams(boxes_flow=None)):
        H = pg.height
        cs = [c for c in chars(pg) if c.get_text() != '\n' and not _slanted(c)]      # نسخة ٥٨
        cs.sort(key=lambda c: (round((H - c.y1) / y_tol), c.x0))
        # group into lines by top coordinate
        lines = []
        for c in sorted(cs, key=lambda c: (H - c.y1)):
            top = H - c.y1
            for ln in lines:
                if abs(ln[0] - top) <= y_tol:
                    ln[1].append(c)
                    break
            else:
                lines.append([top, [c]])
        words = []
        for top, ln in lines:
            ln.sort(key=lambda c: c.x0)
            solid = [c for c in ln if not c.get_text().isspace()]
            # right-aligned numbers are padded with overlapping spaces: drop spaces sitting on glyphs
            ln = [c for c in ln if not c.get_text().isspace() or not any(c.x0 < n.x1 - 0.2 and c.x1 > n.x0 + 0.2 for n in solid)]
            cur = []
            for c in ln:
                if c.get_text().isspace():
                    if (c.x1 - c.x0) < 1.0 and cur and cur[-1].get_text() in '0123456789,.':
                        continue        # zero-width space inside a number (bold totals)
                    if cur:
                        words.append(cur)
                        cur = []
                    continue
                numch = '0123456789,.()-'
                tol = 5.0 if (cur and c.get_text() in numch and cur[-1].get_text() in numch and c.get_text() != '-' ) else x_tol
                if cur and c.get_text().isalpha() and c.get_text().isascii() and cur[-1].get_text().isascii() \
                        and (cur[-1].get_text().isalpha() or cur[-1].get_text() in '.,;:)'):
                    tol = min(tol, .13 * (c.y1 - c.y0))     # نسخة ٥٨: in tight lines a space is thinner than 2 points
                if cur and c.x0 - cur[-1].x1 > tol:
                    words.append(cur)
                    cur = []
                cur.append(c)
            if cur:
                words.append(cur)
        out = []
        for w in words:
            raw = ''.join(c.get_text() for c in w)
            out.append({'raw': raw, 'text': fix_word(raw), 'x0': min(c.x0 for c in w),
                        'x1': max(c.x1 for c in w), 'top': H - max(c.y1 for c in w)})
        res.append((pg.width, H, out))
    return res


def segments(words, gap=10.0, row_tol=4.0):
    """Cluster words into rows then into segments (cells). Arabic segments are
    read right-to-left. Returns [(top, [(x0, x1, text, is_ar, [words])])]."""
    rows = []
    for w in sorted(words, key=lambda w: (w['top'], w['x0'])):
        if rows and abs(rows[-1][0] - w['top']) < row_tol:
            rows[-1][1].append(w)
        else:
            rows.append([w['top'], [w]])
    out = []
    for top, r in rows:
        r.sort(key=lambda w: w['x0'])
        sg = [[r[0]]]
        for w in r[1:]:
            if w['x0'] - sg[-1][-1]['x1'] > gap:
                sg.append([w])
            else:
                sg[-1].append(w)
        cells = []
        for s in sg:
            ar = any(AR.search(w['text']) for w in s)
            ws = list(reversed(s)) if ar else s
            cells.append((s[0]['x0'], s[-1]['x1'], ' '.join(w['text'] for w in ws), ar, s))
        out.append((top, cells))
    return out
