# -*- coding: utf-8 -*-
"""Learn word fixes from the user's own edits in Word.

The program keeps an untouched copy of the Word file it produced (.targama/original.docx in the report folder).
At final delivery the user's edited file is compared with it, and short word swaps (1-3 words -> 1-3 words)
are offered for the dictionary."""
import difflib, os, re, shutil, zipfile

from lxml import etree

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
PUNCT = '.,،:؛;()[]«»"\'!?؟-–—/'
ORIG_DIR = '.targama'


def keep_original(docx_path):
    d = os.path.join(os.path.dirname(docx_path), ORIG_DIR)
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(docx_path, os.path.join(d, 'original.docx'))
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(d, 0x02)        # hidden folder
        except Exception:
            pass


def original_of(docx_path):
    p = os.path.join(os.path.dirname(docx_path), ORIG_DIR, 'original.docx')
    return p if os.path.exists(p) else None


def paragraphs(path):
    with zipfile.ZipFile(path) as z:
        root = etree.fromstring(z.read('word/document.xml'))
    out = []
    for p in root.iter('{%s}p' % W_NS):
        t = ''.join(x.text or '' for x in p.iter('{%s}t' % W_NS))
        t = ' '.join(t.split())
        if t:
            out.append(t)
    return out


def _clean(words):
    s = ' '.join(w.strip(PUNCT) for w in words).strip()
    return re.sub(r'^[\d٠-٩]+[.)\-]*\s*', '', s).strip(PUNCT + ' ')


def _wordy(s):
    """has Arabic or Latin letters, not just numbers"""
    return bool(re.search(r'[A-Za-z؀-ۿ]', s)) and not re.fullmatch(r'[\d\s,.()\-٠-٩]+', s)


def _skel(s):
    """spelling skeleton: spaces, dots, ى/ي, ة/ه, hamza forms, case — a swap that only changes these is not a word fix"""
    s = re.sub(r'[\s.()\u0640\u064B-\u0652]', '', s.lower())
    return s.translate(str.maketrans('ىةأإآؤئ', 'يهاااوي'))


def word_swaps(orig, edited, max_words=3):
    """-> [{'wrong','right','n'}] most frequent first"""
    a, b = paragraphs(orig), paragraphs(edited)
    found = {}
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'replace':
            continue
        for pa, pb in zip(a[i1:i2], b[j1:j2]):
            wa, wb = pa.split(), pb.split()
            if len(wa) > 4 and difflib.SequenceMatcher(None, wa, wb, autojunk=False).ratio() < 0.5:
                continue                                    # a rewritten paragraph, not a word fix
            for t2, x1, x2, y1, y2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
                if t2 != 'replace' or x2 - x1 > max_words or y2 - y1 > max_words:
                    continue
                w, r = _clean(wa[x1:x2]), _clean(wb[y1:y2])
                if w and r and w != r and _wordy(w) and _wordy(r) and _skel(w) != _skel(r) \
                        and not re.search(r'\d|تتم', w + r):
                    found[(w, r)] = found.get((w, r), 0) + 1
    for (w, r) in list(found):                              # بالمخزون/بالبضاعة is covered by المخزون/البضاعة
        for k in range(1, 3):
            base = (w[k:], r[k:])
            if w[:k] == r[:k] and base in found and base != (w, r):
                found[base] += found.pop((w, r)); break
    return [{'wrong': w, 'right': r, 'n': n} for (w, r), n in sorted(found.items(), key=lambda x: -x[1])][:40]


def suggestions(docx_path, known_wrong=()):
    o = original_of(docx_path)
    if not o:
        return []
    try:
        kw = set(known_wrong)
        return [s for s in word_swaps(o, docx_path) if s['wrong'] not in kw]
    except Exception:
        return []


# ---------------- learning from an approved final report ----------------
_PRES = re.compile('[\uFB50-\uFDFF\uFE70-\uFEFF]+')


def to_docx(src, out_dir):
    """.doc -> .docx through Word (Windows); Arabic presentation forms (copied from PDFs) turned into normal letters"""
    import unicodedata, zipfile as zf
    src = os.path.abspath(src)
    os.makedirs(out_dir, exist_ok=True)
    mid = os.path.join(out_dir, 'final_in.docx')
    if src.lower().endswith('.doc'):
        from . import word_pages
        if not word_pages.available():
            raise RuntimeError('ملف .doc محتاج Word عشان يتحوّل. احفظه من Word بصيغة .docx وارفعه تاني.')
        with word_pages.turn(lambda *a: None):           # one Word job at a time
            ws = word_pages.WordSession(fonts=False)
            try:
                ws.to_docx(src, mid)
            finally:
                ws.close()
    else:
        shutil.copyfile(src, mid)
    out = os.path.join(out_dir, 'final.docx')
    with zf.ZipFile(mid) as zin, zf.ZipFile(out, 'w', zf.ZIP_DEFLATED) as zo:
        for i in zin.infolist():
            b = zin.read(i.filename)
            if i.filename.startswith('word/') and i.filename.endswith('.xml'):
                b = _PRES.sub(lambda m: unicodedata.normalize('NFKC', m.group()), b.decode('utf-8')).encode('utf-8')
            zo.writestr(i, b)
    os.remove(mid)
    return out


def similarity(a_docx, b_docx):
    """word-level match between two reports, 0..100"""
    wa = ' '.join(paragraphs(a_docx)).split(); wb = ' '.join(paragraphs(b_docx)).split()
    if not wa and not wb:
        return 100.0
    m = sum(x.size for x in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_matching_blocks())
    return round(200.0 * m / (len(wa) + len(wb)), 1)
