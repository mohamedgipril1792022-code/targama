# -*- coding: utf-8 -*-
"""نسخة احتياطية (نسخة ٤٠): everything the program learned, in one .zip the user can keep on a flash drive / Drive.

In the zip: the dictionary, the remembered wording, the company templates and the library of approved reports.
Not in it: API keys and settings (they stay on this computer only)."""
import datetime
import io
import json
import os
import shutil
import zipfile

BASE = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Targama')
FILES = ('dictionary.json', 'memory.json', 'tm.json', 'phrases.json')
DIRS = ('templates', 'library')
AUTO = os.path.join(BASE, 'backups')
KEEP = 8
MARK = 'targama_backup.json'


def _items():
    for f in FILES:
        p = os.path.join(BASE, f)
        if os.path.isfile(p):
            yield p, f
    for dn in DIRS:
        root = os.path.join(BASE, dn)
        for cur, _dirs, files in os.walk(root):
            for f in files:
                if f.endswith('.tmp'):
                    continue
                p = os.path.join(cur, f)
                yield p, os.path.relpath(p, BASE).replace('\\', '/')


def summary():
    from . import memory, dictionary
    tpl = memory._load(memory.TPL_IDX, {})
    lib = memory._load(os.path.join(BASE, 'library', 'index.json'), {})
    from . import tm
    return {'dict': len(dictionary.load()), 'wording': memory.wording_count(), 'templates': len(tpl), 'library': len(lib),
            'tm': tm.count(), 'phrases': __import__('engine.phrases', fromlist=['x']).count()}


def make():
    """-> zip bytes"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for p, arc in _items():
            z.write(p, arc)
        info = dict(summary(), date=datetime.datetime.now().isoformat(timespec='seconds'))
        z.writestr(MARK, json.dumps(info, ensure_ascii=False))
    return buf.getvalue()


def name():
    return 'نسخة احتياطية برنامج الترجمة %s.zip' % datetime.date.today().isoformat()


def _safe(arc):
    arc = arc.replace('\\', '/')
    if arc.startswith('/') or '..' in arc.split('/') or ':' in arc:
        return False
    return arc in FILES or arc.split('/')[0] in DIRS


def restore(data):
    """replace what was learned with the zip's content. What's there now is kept first in backups\\ (so a wrong
    file can be undone). -> summary after restoring"""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RuntimeError('الملف ده مش نسخة احتياطية من البرنامج (مش ملف zip).')
    names = z.namelist()
    if MARK not in names:
        raise RuntimeError('الملف ده مش نسخة احتياطية من «برنامج الترجمة».')
    auto('قبل_الاسترجاع')
    for f in FILES:
        if f in names:
            p = os.path.join(BASE, f)
            if os.path.exists(p):
                os.remove(p)
    for dn in DIRS:
        if any(n.startswith(dn + '/') for n in names):
            shutil.rmtree(os.path.join(BASE, dn), ignore_errors=True)
    for n in names:
        if n.endswith('/') or not _safe(n):
            continue
        dst = os.path.join(BASE, *n.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with z.open(n) as src, open(dst, 'wb') as out:
            shutil.copyfileobj(src, out)
    return summary()


PACK = 'targama_pack.json'


def merge_pack(data):
    """«حزمة تعلّم» (نسخة ٥٧): words, approved wordings and fixed paragraphs studied outside the program, ADDED to what is
    here. Nothing he already has is changed or removed, except a line the pack marks as his own decision ("force"). -> how many of each were new"""
    from . import dictionary, memory, phrases, tm
    z = zipfile.ZipFile(io.BytesIO(data))
    get = lambda n, d: json.loads(z.read(n).decode('utf-8')) if n in z.namelist() else d
    auto('قبل_الإضافة')
    out = {}
    ents, pd = dictionary.load(), get('dictionary.json', {})
    force = {e['en'].lower(): e for e in pd.get('entries', []) if e.pop('force', None) and e.get('en')}
    ents = [e for e in ents if e['en'].lower() not in force]        # his written decisions replace the old line
    for e in ents:                                                  # «مستحقات والتزامات أخرى» stays inside أصول/التزامات rules
        e['except'] += [x for x in (pd.get('add_except') or {}).get(e['wrong'], []) if x not in e['except']]
    en = {e['en'].lower() for e in ents if e['en']}
    wr = {e['wrong'] for e in ents if e['wrong']}
    new = [e for e in pd.get('entries', [])
           if not (e.get('wrong') and e['wrong'] in wr) and (e.get('wrong') or e.get('en', '').lower() not in en)]
    for e in new:
        if e.get('en', '').lower() in en:
            e['en'] = ''
    dictionary.save(ents + new)
    out['dict'] = len(new)
    out['phrases'] = phrases.add('\n\n'.join(x['ar'] for x in get('phrases.json', {}).get('items', [])))
    mem, add, n = memory._load(tm.TM, {'items': {}}), get('tm.json', {}), 0
    for part in ('items', 'slots'):
        have = mem.setdefault(part, {})
        for k, v in (add.get(part) or {}).items():
            if k not in have:
                have[k] = v; n += 1
            elif v.get('en') and not have[k].get('en'):
                have[k]['en'] = v['en']            # نسخة ٥٨: the readable English, for «شبه المحفوظ»
    memory._save(tm.TM, mem)
    out['tm'] = n
    return out


def start_over(data):
    """«ابدأ من جديد بالحزمة» (نسخة ٥٧): what he added (dictionary, approved wordings, translation memory, remembered
    edits) is removed and the pack takes its place. The program's own base correction rules, the company templates, the
    library and the keys stay. A full backup is made first; with no backup nothing is removed."""
    if not is_pack(data):
        raise RuntimeError('الملف ده مش «حزمة تعلّم» لبرنامج الترجمة.')
    from . import dictionary
    json.loads(zipfile.ZipFile(io.BytesIO(data)).read('tm.json').decode('utf-8'))      # readable before removing anything
    saved = auto('قبل_البدء_من_جديد')
    if any(os.path.isfile(os.path.join(BASE, f)) for f in FILES) and not (saved and zipfile.is_zipfile(saved)):
        raise RuntimeError('النسخة الاحتياطية ما اتعملتش، فما اتمسحش حاجة.')
    try:
        for f in FILES:
            p = os.path.join(BASE, f)
            if os.path.isfile(p):
                os.remove(p)
        dictionary.save(dictionary.DEFAULT + dictionary.HOUSE)
        out = merge_pack(data)
    except Exception:
        if saved:
            with open(saved, 'rb') as fh:
                restore(fh.read())
        raise
    out['saved'] = os.path.basename(saved or '')
    return out


def is_pack(data):
    try:
        return PACK in zipfile.ZipFile(io.BytesIO(data)).namelist()
    except zipfile.BadZipFile:
        return False


def default_dir():
    """OneDrive (when the laptop has it) so the daily copy also leaves the laptop"""
    od = os.environ.get('OneDrive') or os.environ.get('OneDriveConsumer') or os.environ.get('OneDriveCommercial')
    if od and os.path.isdir(od):
        return os.path.join(od, 'برنامج الترجمة - نسخ احتياطية')
    return ''


def auto(tag='تلقائي', extra=None):
    """the daily copy (نسخة ٤٣): in %APPDATA%\\Targama\\backups (last few kept) and, when set, in the folder the user
    chose (flash drive / OneDrive / D:) — there the last 30 days are kept. Once a day; also before every restore."""
    os.makedirs(AUTO, exist_ok=True)
    today = datetime.date.today().isoformat()
    if tag == 'تلقائي' and any(f.startswith(today) for f in os.listdir(AUTO)):
        _extra(extra, today)
        return None
    if not any(True for _ in _items()):
        return None
    p = os.path.join(AUTO, '%s_%s_%s.zip' % (today, datetime.datetime.now().strftime('%H%M%S'), tag))
    with open(p, 'wb') as f:
        f.write(make())
    _trim(AUTO, KEEP)
    if tag == 'تلقائي':
        _extra(extra, today)
    return p


def _trim(d, keep):
    old = sorted(f for f in os.listdir(d) if f.endswith('.zip'))
    for f in old[:-keep]:
        try:
            os.remove(os.path.join(d, f))
        except OSError:
            pass


def _extra(d, today):
    """today's copy in the user's folder, if it isn't there yet (a flash drive that wasn't plugged in gets it next time)"""
    if not d:
        return None
    try:
        os.makedirs(d, exist_ok=True)
        if any(f.startswith(today) and f.endswith('.zip') for f in os.listdir(d)):
            return None
        src = sorted(f for f in os.listdir(AUTO) if f.startswith(today) and f.endswith('.zip'))
        dst = os.path.join(d, '%s نسخة احتياطية برنامج الترجمة.zip' % today)
        if src:
            shutil.copyfile(os.path.join(AUTO, src[-1]), dst + '.tmp')
        else:
            with open(dst + '.tmp', 'wb') as f:
                f.write(make())
        os.replace(dst + '.tmp', dst)
        _trim(d, 30)
        return dst
    except OSError:
        return None                                   # folder not reachable now (flash drive out): next time


def status(extra=None):
    def last(d):
        try:
            z = sorted(f for f in os.listdir(d) if f.endswith('.zip'))
            return z[-1][:10] if z else ''
        except OSError:
            return ''
    return {'last_auto': last(AUTO), 'dir': extra or '', 'last_dir': last(extra) if extra else '',
            'dir_ok': bool(extra) and os.path.isdir(extra)}
