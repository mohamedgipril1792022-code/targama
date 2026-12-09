# -*- coding: utf-8 -*-
"""مكتبة المعتمدات (نسخة ٤٠): the user's old approved Arabic reports, uploaded once.

- each one becomes the template of its company (matched next time by the company name on the register,
  even when written a little differently), so next year starts from his own approved report;
- every paragraph in them is «approved wording»: in the review, items whose text is already approved wording
  (only the numbers changed) go to the end when the review is sorted by importance."""
import datetime
import hashlib
import os
import re
import shutil

from . import memory
from .learn import paragraphs, to_docx

BASE = memory.BASE
LIB = os.path.join(BASE, 'library')
IDX = os.path.join(LIB, 'index.json')
STD = os.path.join(LIB, 'standard.json')
COMP = re.compile(r'(شركة|مؤسسة|مجموعة|مطعم|مكتب|مصنع)|ذ\s*\.?\s*م\s*\.?\s*م|ش\s*\.?\s*م\s*\.?\s*[قخ]|W\.?L\.?L', re.I)


def std_key(t):
    t = memory.NUM.sub('#', t or '')
    t = re.sub(r'[ً-ْـ‌-‏]', '', t)
    t = re.sub('[إأآ]', 'ا', t).replace('ة', 'ه').replace('ى', 'ي')
    return ' '.join(re.sub(r'[^\w#]+', ' ', t).split())


def cover_name(paras):
    for t in paras[:15]:
        if 4 <= len(t) <= 120 and COMP.search(t) and not t.startswith(('إلى', 'الى', 'السادة')):
            return t.strip()
    return ''


def add(path, fname):
    """an approved report (.doc/.docx) -> its entry"""
    os.makedirs(LIB, exist_ok=True)
    tmp = os.path.join(LIB, '_in')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        src = os.path.join(tmp, 'in' + os.path.splitext(fname)[1].lower())
        shutil.copyfile(path, src)
        docx_path = to_docx(src, tmp)
        paras = paragraphs(docx_path)
        if len(paras) < 30:
            raise RuntimeError('الملف ده قصير قوي، مش شبه تقرير مدقق.')
        name = cover_name(paras) or os.path.splitext(fname)[0]
        year = memory.year_of(docx_path)
        h = hashlib.sha1(open(docx_path, 'rb').read()).hexdigest()[:12]
        idx = memory._load(IDX, {})
        if h in idx:
            return dict(idx[h], id=h, dup=True)
        dst = os.path.join(LIB, h + '.docx')
        shutil.move(docx_path, dst)
        # the company template: the newest year wins
        tpl_p, tpl_i = memory.find_template({'name_ar': name})
        newer = not tpl_i or (year and year >= (tpl_i.get('year') or memory.year_of(tpl_p) or '0'))
        tpl = None
        if newer:
            tpl = memory.save_template(dst, {'name_ar': name}, 'من مكتبة المعتمدات' + (' ' + year if year else ''), year=year)
        std = memory._load(STD, {})
        for t in set(paras):
            if len(t.split()) >= 4:
                k = std_key(t)
                std[k] = std.get(k, 0) + 1
        memory._save(STD, std)
        idx[h] = {'name_ar': name, 'year': year, 'file': fname, 'paras': len(paras),
                  'date': datetime.date.today().isoformat(), 'template': bool(tpl)}
        memory._save(IDX, idx)
        return dict(idx[h], id=h)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def add_paras(docx_path):
    """an approved final learned through «علّمه من المعتمدة»: its wording counts as approved too"""
    std = memory._load(STD, {})
    for t in set(paragraphs(docx_path)):
        if len(t.split()) >= 4:
            k = std_key(t)
            std[k] = std.get(k, 0) + 1
    memory._save(STD, std)


def items():
    idx = memory._load(IDX, {})
    return sorted((dict(v, id=k) for k, v in idx.items()), key=lambda x: (x.get('name_ar', ''), x.get('year', '')))


def remove(i):
    idx = memory._load(IDX, {})
    if i in idx:
        idx.pop(i)
        memory._save(IDX, idx)
        try:
            os.remove(os.path.join(LIB, i + '.docx'))
        except OSError:
            pass
    return len(idx)


def standard():
    return memory._load(STD, {})
