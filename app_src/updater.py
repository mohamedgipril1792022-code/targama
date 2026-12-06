# -*- coding: utf-8 -*-
"""Self-update from the public GitHub repo (code only — the template, keys, dictionary and reports stay on the PC).

version.json in the repo: {"v": 13, "label": "١٣", "date": "٢-١٢-٢٠٢٦", "notes": "..."}
The update replaces the files of app_src with the repo's app_src, keeps app_src/config as it is,
keeps a backup in app_src_old, then restarts the program."""
import io, json, os, shutil, ssl, subprocess, sys, urllib.request, zipfile

REPO = 'mohamedgipril1792022-code/targama'
BRANCH = 'main'
VERSION_URL = 'https://raw.githubusercontent.com/%s/%s/version.json' % (REPO, BRANCH)
ZIP_URL = 'https://codeload.github.com/%s/zip/refs/heads/%s' % (REPO, BRANCH)
HERE = os.path.dirname(os.path.abspath(__file__))           # .../app_src
ROOT = os.path.dirname(HERE)
KEEP = ('config',)                                          # never replaced (the embedded template lives here)


def _get(url, timeout=30):
    try:
        import netctx
        ctx = netctx.ctx()
    except Exception:
        ctx = None
    req = urllib.request.Request(url, headers={'User-Agent': 'Targama-updater', 'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.read()
    except Exception as ex:
        if os.name != 'nt':
            raise
        return _get_windows(url, timeout, ex)


def _get_windows(url, timeout, first_error):
    """download with Windows itself (same as the browser), when Python's check of the certificate fails"""
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix='.dl'); os.close(fd)
    ps = ("$ProgressPreference='SilentlyContinue';[Net.ServicePointManager]::SecurityProtocol='Tls12';"
          "Invoke-WebRequest -UseBasicParsing -Headers @{'User-Agent'='Targama-updater'} -Uri '%s' -OutFile '%s'" % (url, tmp))
    try:
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], check=True,
                       timeout=max(60, timeout * 2), creationflags=0x08000000, capture_output=True)
        with open(tmp, 'rb') as f:
            data = f.read()
        if not data:
            raise first_error
        return data
    except subprocess.CalledProcessError:
        raise first_error
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def check(local_v):
    """-> {'new': bool, 'v', 'label', 'date', 'notes'} or {'error': ...}"""
    try:
        j = json.loads(_get(VERSION_URL, 15).decode('utf-8'))
        return {'new': int(j.get('v', 0)) > int(local_v), 'v': j.get('v'), 'label': j.get('label', str(j.get('v'))),
                'date': j.get('date', ''), 'notes': j.get('notes', '')}
    except Exception as ex:
        return {'new': False, 'error': 'تعذّر فحص التحديثات (%s)' % str(ex)[:100]}


def apply():
    """download + replace app_src code. Returns a short Arabic message; raises on failure (old files restored)."""
    data = _get(ZIP_URL, 120)
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    top = names[0].split('/')[0] + '/'
    pre = top + 'app_src/'
    files = [n for n in names if n.startswith(pre) and not n.endswith('/')]
    if not any(n == pre + 'server.py' for n in files):
        raise RuntimeError('ملف التحديث ناقص (مافيهوش server.py).')
    new = os.path.join(ROOT, 'app_src_new')
    old = os.path.join(ROOT, 'app_src_old')
    shutil.rmtree(new, ignore_errors=True)
    for n in files:
        rel = n[len(pre):]
        if rel.split('/')[0] in KEEP:
            continue
        dst = os.path.join(new, *rel.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(z.read(n))
    for k in KEEP:                                           # carry the local config over unchanged
        src = os.path.join(HERE, k)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(new, k))
    shutil.rmtree(old, ignore_errors=True)
    try:
        os.rename(HERE, old)
    except OSError:
        # folder busy (Windows): back up a copy, then overwrite the files in place
        shutil.copytree(HERE, old, ignore=shutil.ignore_patterns('__pycache__'))
        for r, _d, fs in os.walk(new):
            for f in fs:
                s = os.path.join(r, f)
                dst = os.path.join(HERE, os.path.relpath(s, new))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(s, dst)
        shutil.rmtree(new, ignore_errors=True)
    else:
        try:
            os.rename(new, HERE)
        except Exception:
            os.rename(old, HERE)
            raise
    # also refresh the guide next to the exe if the repo has one
    for n in names:
        if n == top + 'اقرأني.txt':
            try:
                with open(os.path.join(ROOT, 'اقرأني.txt'), 'wb') as f:
                    f.write(z.read(n))
            except OSError:
                pass
    return 'اتحدّث'


def restart():
    """start a fresh copy of the program, then this one exits (caller does that)."""
    exe = sys.executable
    args = [exe]
    if sys.argv and sys.argv[0].lower().endswith('.py'):
        args.append(os.path.join(HERE, os.path.basename(sys.argv[0])))
    flags = 0x00000008 if os.name == 'nt' else 0          # DETACHED_PROCESS
    subprocess.Popen(args, cwd=ROOT, close_fds=True, creationflags=flags)
