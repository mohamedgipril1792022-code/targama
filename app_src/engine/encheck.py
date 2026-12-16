# -*- coding: utf-8 -*-
"""نسخة ٥٢ — his rule (his words): «ميروحش للقاموس ولا الصياغات المعتمده بشكل تلقائى اذا كانت غير مطابقة للملف الانجلش
تتعرض عليا الأول».

A dictionary word or an approved wording is put in by itself only when the result still agrees with the English
report. When it doesn't, the paragraph is left as it is and the change is shown to him in the review first:
- it would write «الفترة» where the English says only «for the year» (or «السنة» where it says only «period»);
- it would write a number or date that is not in the English report and was not in the paragraph before.
With no English text (a scanned PDF) nothing can be checked, so nothing is held back."""
import re

_EN_YEAR = re.compile(r'\b(?:for|during)\s+the\s+(?:financial\s+)?year\b|\byear\s+(?:then\s+)?ended\b', re.I)
_EN_PERIOD = re.compile(r'\bperiod\b', re.I)
_AR_PERIOD = re.compile(r'(?<![ء-ي])(?:[وفب]?(?:لل|ال)?)فتر[ةه]')
_AR_YEAR = re.compile(r'(?<![ء-ي])(?:[وفب]?(?:لل|ال))سن[ةه]')
DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩٬٫', '0123456789,.')
NUM = re.compile(r'\d[\d,]*(?:\.\d+)?')


def _nums(t):
    return {n.replace(',', '').lstrip('0') or '0' for n in NUM.findall((t or '').translate(DIG))}


def facts(pages):
    """what the English report says, kept small enough for the review file"""
    en = '\n'.join(pages or [])
    if len(en.strip()) < 200:
        return {}
    return {'year': bool(_EN_YEAR.search(en)), 'period': bool(_EN_PERIOD.search(en)), 'nums': sorted(_nums(en))}


def conflict(old, new, f):
    """-> why «new» does not agree with the English (Arabic, for him), or None"""
    if not f or old == new:
        return None
    if f.get('year') and not f.get('period') and len(_AR_PERIOD.findall(new)) > len(_AR_PERIOD.findall(old)):
        return 'كان هيكتب «الفترة» والتقرير الإنجليزي بيقول «for the year»'
    if f.get('period') and not f.get('year') and len(_AR_YEAR.findall(new)) > len(_AR_YEAR.findall(old)):
        return 'كان هيكتب «السنة» والتقرير الإنجليزي بيقول «period»'
    en = set(f.get('nums') or [])
    extra = sorted(_nums(new) - _nums(old) - en)
    if extra:
        return 'كان هيكتب %s ومش موجود في التقرير الإنجليزي' % '، '.join(extra[:3])
    return None


def guard(fn, f, held, src='القاموس'):
    """fn(text[, in_table]) -> the same, but a change that does not agree with the English is not made;
    it goes to «held» as {'old', 'new', 'why', 'src'} to be shown to him first"""
    if not f:
        return fn

    def g(text, in_table=None):
        try:
            new = fn(text, in_table)
        except TypeError:
            new = fn(text)
        if new == text:
            return text
        why = conflict(text, new, f)
        if why:
            o, n = ' '.join(text.split()), ' '.join(new.split())
            if not any(h['old'] == o and h['new'] == n for h in held):
                held.append({'old': o, 'new': n, 'why': why, 'src': src})
            return text
        return new
    return g


def held_items(held, start_id):
    """review items for the changes held back: shown first, he puts each one in with a press"""
    import html as H
    out = []
    for i, h in enumerate(held):
        out.append({'id': start_id + i, 'kind': 'flag', 'title': 'مستنية موافقتك', 'page': None, 'src': 'pdf',
                    'html': H.escape('%s كان هيغيّر الفقرة دي، وما اتغيرتش لأنه %s.' % (h['src'], h['why'])),
                    'held': h})
    return out
