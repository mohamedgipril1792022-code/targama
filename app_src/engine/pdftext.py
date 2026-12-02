# -*- coding: utf-8 -*-
"""PDF -> text per page, keeping table columns apart (pure Python via pdfminer, no external tools)."""
from . import pdfwords as P


def pages(path):
    out = []
    for W_, H_, words in P.pages_words(path):
        lines = []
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
            lines.append(''.join(parts))
        out.append('\n'.join(lines))
    return out


def has_text(pg):
    return sum(len(p.strip()) for p in pg) > 200
