# -*- coding: utf-8 -*-
"""Start-up housekeeping (نسخة ٢٣):
- old copies of the program that are idle are closed (a copy still working on a report is left alone)
- Word windows the program started in the background and left behind are closed (your own Word files are never touched)
- leftover temporary Word files (.tmp.docx, .pg.docx, .scaled.docx) are deleted so Word doesn't "AutoRecover" them
- old upload folders in %TEMP% are removed"""
import json, os, shutil, subprocess, sys, time, urllib.request

APPDIR = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Targama')
INST = os.path.join(APPDIR, 'instances.json')
TMP_MARKS = ('.tmp.docx', '.pg.docx', '.scaled.docx', '.tmp.pdf')


def _get(url, data=None, timeout=2):
    req = urllib.request.Request(url, data=data, method='POST' if data is not None else 'GET')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8') or '{}')


def _load():
    try:
        return json.load(open(INST, encoding='utf-8'))
    except Exception:
        return []


def close_old_instances(log=print):
    """-> True if another copy is still busy (then leftover Word must not be touched)"""
    busy = False
    keep = []
    for it in _load():
        if it.get('pid') == os.getpid():
            continue
        base = 'http://127.0.0.1:%s' % it.get('port')
        try:
            st = _get(base + '/busy')
        except Exception:
            continue                                   # not running any more
        if st.get('busy'):
            busy = True; keep.append(it)
            log('نسخة تانية من البرنامج شغالة على تقرير، سيبناها.')
            continue
        try:
            _get(base + '/quit', b'{}')
            log('اتقفلت نسخة قديمة من البرنامج كانت فاضية.')
        except Exception:
            pass
    return busy, keep


def register(port, keep=()):
    os.makedirs(APPDIR, exist_ok=True)
    lst = [x for x in keep] + [{'pid': os.getpid(), 'port': port, 't': time.time(),
                                 'dir': os.path.dirname(os.path.abspath(sys.executable))}]   # the app finds the program folder here
    try:
        json.dump(lst, open(INST, 'w', encoding='utf-8'))
    except OSError:
        pass


def close_background_word(log=print):
    """only Word processes started by automation (/Automation -Embedding); a Word you opened yourself stays"""
    if os.name != 'nt':
        return 0
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='WINWORD.EXE'\" | "
          "Where-Object { $_.CommandLine -match 'Automation|Embedding' } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.ProcessId }")
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True,
                             text=True, timeout=30, creationflags=0x08000000).stdout
        n = len([x for x in out.split() if x.strip().isdigit()])
        if n:
            log('اتقفل %d Word كان مفتوح في الخلفية من تشغيل قديم.' % n)
        return n
    except Exception:
        return 0


def delete_tmp(root, log=print):
    n = 0
    if not os.path.isdir(root):
        return 0
    for dp, dn, fn in os.walk(root):
        for f in fn:
            low = f.lower()
            if low.endswith(TMP_MARKS) or (low.startswith('~$') and low.endswith(('.docx', '.doc'))) or low == '_tmp.docx':
                try:
                    os.remove(os.path.join(dp, f)); n += 1
                except OSError:
                    pass
    if n:
        log('اتمسح %d ملف مؤقت.' % n)
    return n


def clean_work(work, days=2):
    if not os.path.isdir(work):
        return
    lim = time.time() - days * 86400
    for n in os.listdir(work):
        p = os.path.join(work, n)
        try:
            if os.path.getmtime(p) < lim:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass


def to_recycle_bin(path):
    """Windows Recycle Bin (can be restored); elsewhere move into a «_محذوفات» folder next to it"""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT), ('pFrom', wintypes.LPCWSTR),
                        ('pTo', wintypes.LPCWSTR), ('fFlags', ctypes.c_uint16), ('fAnyOperationsAborted', wintypes.BOOL),
                        ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', wintypes.LPCWSTR)]
        op = SHFILEOPSTRUCTW()
        op.wFunc = 3                                   # FO_DELETE
        op.pFrom = os.path.abspath(path) + '\0'
        op.fFlags = 0x40 | 0x10 | 0x4 | 0x400          # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
        if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(path):
            return 'recycle'
    trash = os.path.join(os.path.dirname(path), '_محذوفات')
    os.makedirs(trash, exist_ok=True)
    dst = os.path.join(trash, os.path.basename(path))
    if os.path.exists(dst):
        dst += ' ' + time.strftime('%H-%M-%S')
    shutil.move(path, dst)
    return 'moved'
