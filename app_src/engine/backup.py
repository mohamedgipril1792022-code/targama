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
