# -*- coding: utf-8 -*-
"""Local web UI (127.0.0.1 only) for the audit-report updater."""
import subprocess, uuid, json, os, re, shutil, socket, sys, tempfile, threading, time, traceback, webbrowser
from email.parser import BytesParser
from email.policy import default as email_default
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

VERSIONS = [('٦٠', '٢٩-١٢-٢٠٢٦'), ('٥٩', '٢٩-١٢-٢٠٢٦'), ('٥٨', '٢٢-١٢-٢٠٢٦'), ('٥٧', '٢٠-١٢-٢٠٢٦'), ('٥٦', '١٦-١٢-٢٠٢٦'), ('٥٥', '١٦-١٢-٢٠٢٦'), ('٥٤', '١٦-١٢-٢٠٢٦'), ('٥٣', '١٦-١٢-٢٠٢٦'), ('٥٢', '١٦-١٢-٢٠٢٦'), ('٥١', '١٦-١٢-٢٠٢٦'), ('٥٠', '١٣-١٢-٢٠٢٦'), ('٤٩', '١٣-١٢-٢٠٢٦'), ('٤٨', '١٣-١٢-٢٠٢٦'), ('٤٧', '١٣-١٢-٢٠٢٦'), ('٤٦', '١٣-١٢-٢٠٢٦'), ('٤٥', '١٢-١٢-٢٠٢٦'), ('٤٤', '١٢-١٢-٢٠٢٦'), ('٤٣', '١٢-١٢-٢٠٢٦'), ('٤٢', '١١-١٢-٢٠٢٦'), ('٤١', '٩-١٢-٢٠٢٦'), ('٤٠', '٩-١٢-٢٠٢٦'), ('٣٩', '٨-١٢-٢٠٢٦'), ('٣٨', '٧-١٢-٢٠٢٦'), ('٣٧', '٧-١٢-٢٠٢٦'), ('٣٦', '٧-١٢-٢٠٢٦'), ('٣٥', '٧-١٢-٢٠٢٦'), ('٣٤', '٧-١٢-٢٠٢٦'), ('٣٣', '٧-١٢-٢٠٢٦'), ('٣٢', '٧-١٢-٢٠٢٦'), ('٣١', '٧-١٢-٢٠٢٦'), ('٣٠', '٧-١٢-٢٠٢٦'), ('٢٩', '٧-١٢-٢٠٢٦'), ('٢٨', '٦-١٢-٢٠٢٦'), ('٢٧', '٦-١٢-٢٠٢٦'), ('٢٦', '٦-١٢-٢٠٢٦'), ('٢٥', '٦-١٢-٢٠٢٦'), ('٢٤', '٦-١٢-٢٠٢٦'), ('٢٣', '٦-١٢-٢٠٢٦'), ('٢٢', '٦-١٢-٢٠٢٦'), ('٢١', '٦-١٢-٢٠٢٦'), ('٢٠', '٦-١٢-٢٠٢٦'), ('١٩', '٦-١٢-٢٠٢٦'), ('١٨', '٦-١٢-٢٠٢٦'), ('١٧', '٦-١٢-٢٠٢٦'), ('١٦', '٦-١٢-٢٠٢٦'), ('١٥', '٢-١٢-٢٠٢٦'), ('١٤', '٢-١٢-٢٠٢٦'), ('١٣', '٢-١٢-٢٠٢٦'), ('١٢', '٢-١٢-٢٠٢٦'), ('١١', '٢-١٢-٢٠٢٦'), ('١٠', '١-١٢-٢٠٢٦'), ('٩', '١-١٢-٢٠٢٦'), ('٨', '١-١٢-٢٠٢٦'), ('٧', '١-١٢-٢٠٢٦'), ('٦', '١-١٢-٢٠٢٦'), ('٥', '١-١٢-٢٠٢٦'), ('٤', '١-١٢-٢٠٢٦'), ('٣', '١-١٢-٢٠٢٦'), ('٢', '٣٠-١١-٢٠٢٦'), ('١', '١٦-١١-٢٠٢٦')]
MODELS = [('claude-opus-5-5', 'Opus 5.5 — الأدق (الأغلى)'), ('claude-sonnet-5-5', 'Sonnet 5.5 — متوازن'), ('claude-haiku-5-5', 'Haiku 5.5 — الأسرع والأرخص')]
APPDIR = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Targama')
CFG = os.path.join(APPDIR, 'config.json')
WORK = os.path.join(tempfile.gettempdir(), 'targama_jobs')
ERRLOG = os.path.join(tempfile.gettempdir(), 'targama_error.txt')
CONFIG_DIR = os.path.join(HERE, 'config')
JOBS = {}


def out_root():
    docs = os.path.join(os.path.expanduser('~'), 'Documents')
    return os.path.join(docs if os.path.isdir(docs) else os.path.expanduser('~'), 'برنامج الترجمة')


def load_cfg():
    try:
        return json.load(open(CFG, encoding='utf-8'))
    except Exception:
        return {}


def remember(provider, key, model, batch=None, effort=None):
    c = load_cfg()
    if c.get('key') and not c.get('keys'):
        c['keys'] = {'claude': c['key']}
    c.pop('key', None); c.pop('model', None)
    c.setdefault('keys', {})[provider] = key.strip()
    c.setdefault('models', {})[provider] = (model or '').strip()
    c['provider'] = provider
    if batch is not None:
        c['batch'] = bool(batch)
    if effort is not None:
        c['effort'] = effort if effort in ('low', 'medium', 'high') else ''
    save_cfg(c)


def backup_dir():
    c = load_cfg()
    if 'backup_dir' in c:
        return c['backup_dir']
    from engine import backup
    return backup.default_dir()


def backup_daily():
    """the daily backup: at start, then checked every hour while the program stays open"""
    from engine import backup
    while True:
        try:
            backup.auto(extra=backup_dir())
        except Exception:
            err(traceback.format_exc())
        time.sleep(3600)


def save_cfg(c):
    os.makedirs(APPDIR, exist_ok=True)
    json.dump(c, open(CFG, 'w', encoding='utf-8'), ensure_ascii=False)


def err(msg):
    try:
        with open(ERRLOG, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')
    except Exception:
        pass


def review_dir(f):
    """folder name from the URL -> its path under the results folder (no path escape)"""
    name = os.path.basename((f or '').strip().replace('\\', '/').rstrip('/'))
    if not name or name in ('.', '..'):
        return None
    p = os.path.join(out_root(), name)
    return p if os.path.isfile(os.path.join(p, 'مراجعة.json')) else None


RV_LOCK = threading.Lock()


def rv_load(d):
    return json.load(open(os.path.join(d, 'مراجعة.json'), encoding='utf-8'))


def rv_save(d, r):
    p = os.path.join(d, 'مراجعة.json')
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(r, f, ensure_ascii=False)
    os.replace(p + '.tmp', p)


def rv_list():
    out = []
    try:
        for n in os.listdir(out_root()):
            d = os.path.join(out_root(), n)
            if os.path.isfile(os.path.join(d, 'مراجعة.json')):
                try:
                    r = rv_load(d)
                    ap = r.get('approved') or {}
                    out.append({'f': n, 'n': len(r.get('items', [])), 'done': sum(1 for v in r.get('done', {}).values() if v),
                                'ap': {'sim': ap.get('sim'), 'file': ap.get('file'), 'learned': ap.get('learned'),
                                       'suggest': ap.get('suggest') or []} if ap.get('ok') else None,
                                't': os.path.getmtime(os.path.join(d, 'مراجعة.json'))})
                except Exception:
                    pass
    except OSError:
        pass
    return sorted(out, key=lambda x: -x['t'])[:15]


TAG = re.compile(r'<[^>]+>')


def rank_items(r):
    """for «ترتيب حسب الأهم»: per item 'chg' = 'num' (only numbers changed from the template), 'std' (the text is
    already approved wording from the library / an approved final) or '' (real change)"""
    from engine import library, phrases
    std = library.standard()
    ph = phrases.count()
    import html as _h
    for it in r.get('items', []):
        t = ' '.join(_h.unescape(TAG.sub(' ', it.get('html') or '')).split())
        k = library.std_key(t)
        chg = ''
        if it.get('kind') in ('edit', 'table') and it.get('before') and library.std_key(it['before']) == k:
            chg = 'num'
        elif it.get('kind') == 'table' and k and not re.search('[\u0621-\u064A]', TAG.sub('', it.get('html') or '').replace('&nbsp;', '')):
            chg = 'num'
        elif k and len(k.split()) >= 4 and std.get(k):
            chg = 'std'
        it['chg'] = chg
        if ph and it.get('kind') in ('edit', 'new') and chg != 'std':
            n = phrases.nearest(t)
            if n:
                it['phr'], it['phr_sim'] = n


_RANK = {}


def rank_cached(d, r):
    """rank_items, kept until the review, the phrases or the library change (opening the review was slow)"""
    from engine import library, phrases
    def mt(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0
    key = (mt(os.path.join(d, 'مراجعة.json')), mt(phrases.PH), mt(library.STD), mt(library.IDX))
    c = _RANK.get(d)
    if c and c[0] == key:
        for it in r.get('items', []):
            v = c[1].get(it.get('id'))
            if v:
                it.update(v)
        return
    rank_items(r)
    _RANK[d] = (key, {it.get('id'): {k: it[k] for k in ('chg', 'phr', 'phr_sim') if k in it} for it in r.get('items', [])})


def make_final(d):
    """clean copy for delivery: no colours, no comments, no Excel links"""
    try:
        r = rv_load(d)
        src = os.path.join(d, os.path.basename(r.get('docx', '')))
        if not os.path.exists(src):
            return {'ok': False, 'error': 'ملف الورد مش موجود في الفولدر.'}
        base = os.path.splitext(os.path.basename(src))[0]
        if base.endswith('_عربي'):
            base = base[:-5]
        dst = os.path.join(d, base + '_نهائي.docx')
        from engine import final
        n = final.make_final(src, dst)
        files = [os.path.basename(dst)]
        note = ''
        fixed = (0, 0)
        try:                                # a section break or the end-of-notes bookmark lost while editing
            from engine import fixhdr
            fixed = fixhdr.fix(dst, os.path.join(d, '.targama', 'original.docx'))
        except Exception:
            err(traceback.format_exc())
        from engine import word_pages
        if word_pages.available():
            try:
                with word_pages.session(err) as ws:
                    pdf = os.path.join(d, base + '_نهائي.pdf')
                    ws.finish(dst, pdf, fit=False)
                    if os.path.exists(pdf):
                        files.append(os.path.basename(pdf))
            except Exception as ex:
                note = 'أرقام الصفحات ما اتحدثتش تلقائياً (%s)، Word هيحدثها لما تفتح الملف.' % ex
                err(traceback.format_exc())
        try:
            import docx as _dx
            bad = sum(p.text.count('Error!') for p in _dx.Document(dst).paragraphs)
            for t in _dx.Document(dst).tables:
                bad += sum(c.text.count('Error!') for row in t.rows for c in row.cells)
            if bad:
                note = (note + ' ' if note else '') + '⚠ فيه %d رقم صفحة طالع «Error!» في الملف النهائي: ابعته وأنا أشوفه.' % bad
        except Exception:
            pass
        try:
            from engine import check
            from engine import meaning
            probs = [x for x in check.check(dst) + meaning.check(d, src) if x['lvl'] == 'err']
            if probs:
                note = (note + ' ' if note else '') + '⚠ الفحص لقى %d مشكلة مهمة (زي %s). دوس «افحص التقرير» في شاشة المراجعة.' % (len(probs), probs[0]['what'])
        except Exception:
            err(traceback.format_exc())
        if fixed[0] or fixed[1]:
            note = (note + ' ' if note else '') + 'اتصلّح لوحده: %d فاصل سكشن اتمسح (فرجعت الهيدرز) و%d رقم صفحة اتكتب بالإيد.' % fixed
        sug, learned, tpl = [], 0, None
        try:
            from engine import learn, dictionary
            sug = learn.suggestions(src, [e.get('wrong') for e in dictionary.load()])
        except Exception:
            err(traceback.format_exc())
        try:
            from engine import memory
            learned = memory.learn_wording(src)
            if r.get('company'):
                tpl = memory.save_template(dst, r['company'], r.get('title', ''))
        except Exception:
            err(traceback.format_exc())
        tmn = 0
        try:
            from engine import tm
            tmn = tm.learn(src)
        except Exception:
            err(traceback.format_exc())
        open_path(d)
        return {'ok': True, 'files': files, 'removed': n, 'note': note, 'suggest': sug, 'learned': learned,
                'template': bool(tpl), 'tm': tmn}
    except PermissionError:
        return {'ok': False, 'error': 'ملف "النهائي" مفتوح في Word. اقفله وجرّب تاني.'}
    except Exception as ex:
        err(traceback.format_exc())
        return {'ok': False, 'error': 'تعذّر عمل الملف النهائي: %s' % ex}


def learn_final(d, data, fname, mark=None):
    """the user's approved final report (.doc/.docx) for this review: learn words, wording and the company template"""
    try:
        from engine import learn, memory, dictionary
        hid = os.path.join(d, learn.ORIG_DIR)
        orig = os.path.join(hid, 'original.docx')
        if not os.path.exists(orig):
            return {'ok': False, 'error': 'النسخة الأصلية اللي البرنامج عملها مش موجودة في فولدر المراجعة دي.'}
        ext = '.doc' if fname.lower().endswith('.doc') else '.docx'
        if not fname.lower().endswith(('.doc', '.docx')):
            return {'ok': False, 'error': 'ارفع ملف ورد (.doc أو .docx).'}
        raw = os.path.join(hid, 'approved' + ext)
        if data is None:                                  # automatic: the file is already in the report folder
            shutil.copyfile(os.path.join(d, fname), raw)
        else:
            with open(raw, 'wb') as f:
                f.write(data)
        final = learn.to_docx(raw, hid)
        before = learn.similarity(orig, final)
        ents = dictionary.load()
        known = {e.get('wrong') for e in ents}
        rev = {(e.get('right'), e.get('wrong')) for e in ents}          # never offer the opposite of a rule he has
        sug = [x for x in learn.word_swaps(orig, final) if x['wrong'] not in known and (x['wrong'], x['right']) not in rev
               and not (x['n'] == 1 and len(x['wrong'].split()) == 1 and len(x['right'].split()) == 1)]
        learned = memory.learn_wording(final, orig=orig)
        tmn = 0
        try:
            from engine import tm
            tmn = tm.learn(final, orig=orig, run_dir=d)
        except Exception:
            err(traceback.format_exc())
        try:
            from engine import library
            library.add_paras(final)
        except Exception:
            err(traceback.format_exc())
        r = rv_load(d); tpl = None
        if r.get('company'):
            tpl = memory.save_template(final, r['company'], r.get('title', ''))
        res = {'ok': True, 'sim': before, 'suggest': sug, 'learned': learned, 'template': bool(tpl), 'tm': tmn}
        with RV_LOCK:
            r = rv_load(d)
            r['approved'] = dict(res, file=fname, mark=mark or '', date=time.strftime('%Y-%m-%d'))
            json.dump(r, open(os.path.join(d, 'مراجعة.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        return res
    except Exception as ex:
        err(traceback.format_exc())
        return {'ok': False, 'error': 'تعذّر التعلّم من الملف: %s' % ex}


OWN = ('_عربي', '_نهائي', '_ملاحظات', '_template', '_معاينة')
SCAN_LOCK = threading.Lock()


def approved_in(d):
    """the approved final the user dropped into the report folder (a Word file the program didn't make)"""
    best = None
    for n in os.listdir(d):
        low = n.lower()
        if not low.endswith(('.doc', '.docx')) or n.startswith(('~$', '.')) or '.tmp' in low or '.pg' in low:
            continue
        stem = os.path.splitext(n)[0]
        if stem.endswith(OWN) or stem.startswith('_'):
            continue
        t = os.path.getmtime(os.path.join(d, n))
        if best is None or t > best[1]:
            best = (n, t)
    return best


def auto_learn():
    """every report folder: if an approved final was put there (or changed), learn from it once — no button needed"""
    if not SCAN_LOCK.acquire(blocking=False):
        return
    try:
        for n in os.listdir(out_root()):
            d = os.path.join(out_root(), n)
            try:
                if not os.path.isfile(os.path.join(d, 'مراجعة.json')):
                    continue
                a = approved_in(d)
                if not a:
                    continue
                mark = '%s|%d' % (a[0], int(a[1]))
                if (rv_load(d).get('approved') or {}).get('mark') == mark:
                    continue
                r = learn_final(d, None, a[0], mark)
                err('auto-learn %s: %s' % (n, {k: v for k, v in r.items() if k != 'suggest'}))
            except Exception:
                err(traceback.format_exc())
    except OSError:
        pass
    finally:
        SCAN_LOCK.release()


def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|]+', ' ', s or '').strip().strip('.')
    return s[:80] or 'تقرير'


def open_path(p):
    try:
        if hasattr(os, 'startfile'):
            os.startfile(p)
        else:
            webbrowser.open('file://' + p)
    except Exception:
        pass


V0, D0 = VERSIONS[0]
VERSION_NUM = int(V0.translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')))
PAGE = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>برنامج الترجمة</title>
<style>
:root{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a63;--card:#fff;--bd:#dcd9cf;--ac:#2f5d50;--acf:#fff;--y:#fff2a8;--g:#bfe8c2;--er:#a33}
@media (prefers-color-scheme:dark){:root{--bg:#17181a;--fg:#ecebe6;--mut:#a09f97;--card:#222427;--bd:#3a3d41;--ac:#7fc0aa;--acf:#10201a;--y:#5a4d10;--g:#1f4a2a;--er:#f08a8a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.7 "Segoe UI",Tahoma,sans-serif}
main{max-width:800px;margin:0 auto;padding:22px 16px 60px}h1{font-size:1.5rem;margin:0}h2{font-size:1.05rem;margin:1.3em 0 .4em}
.s{color:var(--mut);margin:.2em 0 1em}.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px 14px;margin:10px 0}
label{display:block;font-weight:600;margin-bottom:6px}label small{font-weight:400;color:var(--mut)}
input[type=file],input[type=password],select{width:100%;font:inherit}input[type=password],select{padding:8px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--fg)}
button{font:inherit;font-weight:600;background:var(--ac);color:var(--acf);border:0;border-radius:10px;padding:11px 18px;cursor:pointer}
button.sec{background:transparent;color:var(--ac);border:1px solid var(--ac)}button:disabled{opacity:.45;cursor:default}
.wide{width:100%;margin-top:12px}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.row>*{flex:1;min-width:180px}
.bar{height:8px;background:var(--bd);border-radius:6px;overflow:hidden;margin:10px 0}.bar i{display:block;height:100%;width:0;background:var(--ac);transition:width .4s}
#log{font-size:.88rem;color:var(--mut);white-space:pre-wrap;max-height:220px;overflow:auto}#log.er{color:var(--er)}
ul{padding-inline-start:1.2em;margin:.3em 0}li{margin:.25em 0;overflow-wrap:anywhere}
.k{display:inline-block;padding:0 8px;border-radius:4px}.ky{background:var(--y)}.kg{background:var(--g)}
#ver{color:var(--ac);cursor:pointer;text-decoration:none}a.dl,label.dl{display:block;border:1px solid var(--bd);border-radius:10px;padding:10px 14px;margin:6px 0;color:var(--fg);text-decoration:none;background:var(--card)}
#keymsg{font-size:.9rem}a.pg{font-size:.85rem;color:var(--ac);white-space:nowrap;border:1px solid var(--ac);border-radius:6px;padding:0 6px;text-decoration:none;margin-inline-start:4px}
</style></head><body><main>
<h1>برنامج الترجمة</h1>
<p class="s"><a id="ver">نسخة %V0% · %D0%</a></p>
<div id="verbox" class="card" hidden>%VERLIST%</div>
<div id="upd" class="card" hidden style="border:2px solid #d9a400;background:#fff8e1"><b id="updt"></b><p class="s" id="updn" style="margin:.3em 0 .6em"></p>
<button id="updb" type="button">حدّث دلوقتي</button> <span id="updm"></span></div>
<p class="s">يحدّث القالب العربي من التقرير المدقق الإنجليزي والسجل التجاري والإكسيل. <span class="k kg">أخضر</span> إضافة جديدة، <span class="k ky">أصفر</span> تعديل أو رقم من الإكسيل.</p>

<div class="card"><label for="prov">المزوّد والنموذج</label>
<div class="row"><select id="prov">%PROVS%</select><input id="model" list="mlist" placeholder="اسم النموذج" autocomplete="off" style="padding:8px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--fg);font:inherit"><datalist id="mlist"></datalist></div>
<p id="manhint" class="s" hidden style="margin:.5em 0 0;font-size:.9rem">من غير مفتاح ولا رصيد: البرنامج هيجهّزلك رسايل تبعتها لـClaude في claude.ai أو التطبيق (محادثة جديدة)، وتلصق رده هنا. كل الباقي (الأرقام، الصفحات، التتمة، الخط، القاموس) البرنامج بيعمله لوحده. التقرير الواحد غالباً رسالة أولى + ٣ لـ٦ رسايل قصيرة.</p>
<div id="keybox"><label for="key" style="margin-top:8px">مفتاح API <small id="keyhint">— بيتحفظ على الجهاز ده بس</small></label>
<input id="key" type="password" placeholder="الصق المفتاح هنا" autocomplete="off">
<div class="row" style="margin-top:8px"><button class="sec" id="test" type="button">اختبار المفتاح</button><span id="keymsg"></span></div></div></div>

<div class="card" id="costcard"><label>توفير التكلفة</label>
<div class="row"><label style="font-weight:400;margin:0"><input type="checkbox" id="batch"> وضع الدفعة <small>— أرخص 50%، والنتيجة تتأخر (دقايق لحد ساعة غالباً). متاح مع Claude وOpenAI</small></label></div>
<div class="row" style="margin-top:8px"><label for="effort" style="margin:0;flex:0 0 auto">مستوى تفكير النموذج</label>
<select id="effort"><option value="low">منخفض — الأرخص (الافتراضي)</option><option value="medium">متوسط</option><option value="high">عالي — أدق وأغلى</option><option value="">إعداد النموذج الافتراضي</option></select></div>
<p class="s" id="costhint" style="margin:.4em 0 0;font-size:.88rem"></p></div>

<div class="card"><label for="pdf">١. PDF التقرير المدقق (إنجليزي)</label><input id="pdf" type="file" accept=".pdf"></div>
<div class="card"><label for="cr">٢. PDF السجل التجاري</label><input id="cr" type="file" accept=".pdf"></div>
<div class="card"><label for="xl">٣. ملف الإكسيل</label><input id="xl" type="file" accept=".xlsx,.xlsm"></div>
<div id="libbox" class="card" hidden style="border:2px solid #2f6b4f"><label style="font-weight:400;margin:0"><input type="checkbox" id="uselib" checked> <b id="libttl">استخدم آخر تقرير اتسلّم لنفس الشركة كقالب</b></label><div class="s" id="libinfo" style="margin:.3em 0 0;font-size:.9rem"></div></div>
<div class="card"><label for="tpl">٤. قالب تاني <small>— اختياري. لو فاضي هيستخدم القالب المدمج (الوفاق)</small></label><input id="tpl" type="file" accept=".docx,.doc"></div>
<div class="row"><a class="dl" href="/dictionary" target="_blank" style="text-align:center;color:var(--ac);border-color:var(--ac);font-weight:600;margin:0">القاموس</a><button class="sec" type="button" id="outdir">فتح فولدر النتائج</button></div>
<div class="card"><label>اللي البرنامج اتعلّمه</label><div class="s" id="lrn" style="margin:0 0 .5em">...</div>
<div class="row"><a class="dl" href="/backup" style="text-align:center;margin:0" title="ملف واحد فيه القاموس والصياغات وقوالب الشركات والمكتبة. احفظه على فلاشة أو درايف">⬇ نسخة احتياطية</a>
<label class="dl" style="text-align:center;margin:0;cursor:pointer" title="يرجّع اللي البرنامج اتعلّمه من ملف نسخة احتياطية">⬆ استرجاع من نسخة<input type="file" id="restore" accept=".zip" hidden></label>
<label class="dl" style="text-align:center;margin:0;cursor:pointer" title="يضيف كلمات وصياغات وفقرات ثابتة جديدة على اللي عندك، ومش بيمسح ولا بيغيّر حاجة موجودة">➕ إضافة حزمة تعلّم<input type="file" id="packadd" accept=".zip" hidden></label>
<label class="dl" style="text-align:center;margin:0;cursor:pointer" title="يمسح القاموس والصياغات والذاكرة اللي عندك ويحط الحزمة مكانهم. القواعد الأساسية وقوالب الشركات والمكتبة بتفضل، ونسخة احتياطية بتتحفظ الأول">↺ ابدأ من جديد بالحزمة<input type="file" id="packnew" accept=".zip" hidden></label></div>
<div class="s" id="lrnmsg" style="margin:.4em 0 0;font-size:.9rem"></div>
<div class="s" id="bkd" style="margin:.5em 0 0;font-size:.9rem"></div>
<div class="row" style="margin-top:.3em"><button class="sec" type="button" id="bkpick" style="margin:0" title="كل يوم البرنامج بيحط نسخة في الفولدر ده لوحده (آخر ٣٠ يوم)">📁 فولدر النسخة اليومية</button><button class="sec" type="button" id="bkoff" style="margin:0" hidden>وقّف النسخة في الفولدر</button></div>
<details style="margin-top:.6em" id="phd"><summary style="cursor:pointer;font-weight:600">صياغاتي المعتمدة (عربي بس) <span id="phn"></span></summary>
<p style="margin:.3em 0"><a href="/phrasebook" target="_blank" style="color:var(--ac);font-weight:600">افتحها في صفحة لوحدها</a></p>
<p class="s" style="margin:.4em 0;font-size:.9rem">اكتب أو الزق فقرات بالصياغة اللي بتحبها. فقرة واحدة، أو كذا فقرة بينهم سطر فاضي. Claude بياخدها وهو بيترجم: لو الإنجليزي معناه نفس المعنى بيكتبه بصياغتك ويغيّر الأرقام والتواريخ بس. وفي المراجعة، لو بند قريب من صياغة منهم ومش زيها، بتظهرلك جنبه تنسخها.</p>
<textarea id="phin" rows="4" style="width:100%;box-sizing:border-box;direction:rtl;font:inherit;padding:.5em;border:1px solid var(--bd);border-radius:8px;background:var(--bg);color:var(--fg)" placeholder="الصق الصياغة هنا..."></textarea>
<button type="button" id="phadd" style="margin:.4em 0">حفظ الصياغات</button>
<input id="phq" placeholder="دوّر في صياغاتك..." style="width:100%;box-sizing:border-box;margin:.3em 0;padding:.4em;border:1px solid var(--bd);border-radius:8px;background:var(--bg);color:var(--fg)">
<div id="phlist" style="font-size:.92rem;max-height:50vh;overflow:auto"></div></details>
<details style="margin-top:.6em"><summary style="cursor:pointer;font-weight:600">مكتبة المعتمدات <span id="libn"></span></summary>
<p class="s" style="margin:.4em 0;font-size:.9rem">ارفع تقاريرك العربي المعتمدة القديمة (ورد). كل تقرير بيبقى قالب شركته للسنة الجاية حتى لو اسمها في السجل مكتوب مختلف شوية، وصياغته بتتحسب «صياغة معتمدة» في ترتيب المراجعة. تقدر تختار ملفات كتير مرة واحدة.</p>
<label class="dl" style="text-align:center;cursor:pointer">+ أضف تقارير معتمدة<input type="file" id="libadd" accept=".doc,.docx" multiple hidden></label>
<div id="liblist" style="font-size:.92rem"></div></details></div>

<div id="prevrv" class="card" hidden><label>مراجعات سابقة</label><div id="rvlist"></div></div>
<div id="paste" hidden class="card" style="border:2px solid var(--ac,#2f6b4f)"><label>ردود Claude</label>
<div id="bridgenote" hidden style="background:#e6f1ec;border-radius:8px;padding:.6em .8em;margin:.3em 0 .6em;font-weight:700">✓ تطبيق «برنامج الترجمة» في Claude مفتوح، وبيبعت الرسايل دي لـClaude ويرجّع الردود لوحده. مش محتاج تعمل حاجة، سيبه يكمّل. (لو حابب تلصق بإيدك، المربعات تحت لسه شغالة.)</div>
<p class="s" style="margin:.2em 0 .6em;font-size:.9rem" id="pastehelp"></p><div id="parts"></div></div>
<button id="go" class="wide" disabled>ابدأ التحديث</button><div id="need" class="s" style="text-align:center;margin:.3em 0 0"></div>
<button id="stop" class="wide sec" hidden>إيقاف</button>
<a id="another" class="dl" href="/" target="_blank" hidden style="text-align:center">+ ابدأ تقرير تاني في نفس الوقت (بيفتح صفحة جديدة)</a>
<div class="bar"><i id="pb"></i></div><div id="log"></div>
<div id="res" hidden>
<a id="rvbtn" class="dl" style="background:var(--ac);color:var(--acf);text-align:center;font-weight:600">ابدأ المراجعة (العربي جنب الإنجليزي)</a>
<button id="finbtn" type="button" class="wide sec">تسليم نهائي (ورد نضيف من غير ألوان ولا ملاحظات)</button><div id="finmsg" class="s"></div>
<div id="files"></div>
<p class="s">الملفات اتحفظت في فولدر واحد ومعاها نسخة من الإكسيل بنفس اسمه، عشان لينكات الأرقام تشتغل (Ctrl+Click). راجع الأخضر والأصفر قبل التسليم.</p>
<h2>فروق الأرقام بين الـPDF والإكسيل</h2><div class="card"><ul id="conf"></ul></div>
<h2>ملاحظات تحتاج مراجعة</h2><div class="card"><ul id="flags"></ul></div>
<h2>الفقرات المحذوفة</h2><div class="card"><ul id="del"></ul></div>
<h2>صفوف وجداول محذوفة</h2><div class="card"><ul id="delr"></ul></div>
</div>
</main>
<script>
const $=id=>document.getElementById(id);let JOB=null,TIMER=null;const PROVS=%PROVJSON%;
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
$('ver').onclick=()=>$('verbox').hidden=!$('verbox').hidden;
fetch('/update/check').then(r=>r.json()).then(u=>{if(!u.new)return;$('upd').hidden=false;
  $('updt').textContent='فيه نسخة جديدة: نسخة '+u.label+(u.date?' · '+u.date:'');$('updn').textContent=u.notes||'';}).catch(()=>{});
$('updb').onclick=async()=>{$('updb').disabled=true;$('updm').textContent='جاري التحميل والتحديث...';
  let r;try{r=await (await fetch('/update/apply',{method:'POST',body:'{}'})).json()}catch(e){r={ok:false,error:'الاتصال اتقطع'}}
  if(r.ok){$('updm').textContent='✓ اتحدّث. البرنامج هيقفل ويفتح النسخة الجديدة في صفحة جديدة — اقفل الصفحة دي.'}
  else{$('updm').textContent='✗ '+r.error;$('updb').disabled=false}};
let RVKEY='';
function loadRv(){fetch('/rv/list').then(r=>r.json()).then(L=>{
  const key=JSON.stringify(L.map(x=>[x.f,x.done,x.ap&&x.ap.sim]));if(key===RVKEY)return;RVKEY=key;
  $('prevrv').hidden=!L.length;
  $('rvlist').innerHTML=L.map(x=>'<div class="row" style="flex-wrap:nowrap;gap:6px"><a class="dl" style="flex:1" href="/review?f='+encodeURIComponent(x.f)+'">'+esc(x.f)+' — اتراجع '+x.done+' من '+x.n+'</a>'
    +'<button class="sec" type="button" data-rerun="'+esc(x.f)+'" title="يشغّل نفس الملفات تاني من غير ما ترفعها">إعادة تشغيل</button>'
    +'<label class="sec dl" style="cursor:pointer;white-space:nowrap" title="ارفع النسخة النهائية المعتمدة للتقرير ده، والبرنامج يقارنها بشغله ويتعلم الفروق">علّمه من المعتمدة<input type="file" accept=".doc,.docx" data-appr="'+esc(x.f)+'" hidden></label>'
    +'<button class="sec" type="button" data-del="'+esc(x.f)+'" title="امسح المراجعة دي (الفولدر بيروح سلة المحذوفات)" style="color:#b00;min-width:2.2em">✕</button></div>'
    +'<div class="m" data-am="'+esc(x.f)+'">'+(x.ap?'✓ اتعلّم من المعتمدة ('+esc(x.ap.file||'')+') — التطابق كان '+x.ap.sim+'%'+(x.ap.suggest.length?' · <a href="#" data-sug="'+esc(x.f)+'">'+x.ap.suggest.length+' كلمة مقترحة للقاموس</a>':''):'')+'</div>').join('');
  $('rvlist').querySelectorAll('[data-rerun]').forEach(b=>b.onclick=()=>rerun(b.dataset.rerun));
  $('rvlist').querySelectorAll('[data-appr]').forEach(i=>i.onchange=()=>approved(i));
  $('rvlist').querySelectorAll('[data-sug]').forEach(a=>a.onclick=e=>{e.preventDefault();const x=L.find(y=>y.f===a.dataset.sug);learnBox(x.ap.suggest,a.parentNode);a.remove()});
  $('rvlist').querySelectorAll('[data-del]').forEach(b=>b.onclick=async()=>{const f=b.dataset.del;
    if(!confirm('امسح المراجعة «'+f+'»؟\\nالفولدر بملفاته هيروح سلة المحذوفات (Recycle Bin)، وتقدر ترجّعه من هناك.'))return;
    const r=await (await fetch('/rv/del',{method:'POST',body:JSON.stringify({f})})).json();
    if(r.ok){RVKEY='';loadRv()}else alert(r.error)});});}
loadRv();
let PH=[];
async function phLoad(){try{PH=(await (await fetch('/phrases')).json()).items}catch(e){PH=[]}$('phn').textContent='('+PH.length+')';phShow()}
function phShow(){const q=$('phq').value.trim();const L=PH.filter(x=>!q||x.ar.includes(q)).slice().reverse();
  $('phlist').innerHTML=L.slice(0,200).map(x=>'<div style="border-top:1px solid var(--bd);padding:.4em 0" data-pid="'+esc(x.id)+'"><div class="ptx" style="white-space:pre-wrap">'+esc(x.ar)+'</div><div style="margin-top:.2em"><button type="button" class="sec" data-a="e" style="padding:2px 10px;margin:0">تعديل</button> <button type="button" class="sec" data-a="d" style="padding:2px 10px;margin:0;color:#b00">✕ مسح</button> <small class="s">'+esc(x.date||'')+'</small></div></div>').join('')+(L.length>200?'<p class="s">فيه '+(L.length-200)+' كمان، دوّر عشان تلاقي اللي عايزه.</p>':'');
  $('phlist').querySelectorAll('[data-a]').forEach(b=>b.onclick=async()=>{const box=b.closest('[data-pid]'),id=box.dataset.pid,x=PH.find(y=>y.id===id);
    if(b.dataset.a==='d'){if(!confirm('أمسح الصياغة دي؟'))return;await fetch('/phrases/edit',{method:'POST',body:JSON.stringify({id,text:''})});return phLoad()}
    if(b.textContent==='حفظ'){await fetch('/phrases/edit',{method:'POST',body:JSON.stringify({id,text:box.querySelector('textarea').value})});return phLoad()}
    box.querySelector('.ptx').innerHTML='<textarea rows="4" style="width:100%;box-sizing:border-box;direction:rtl;font:inherit">'+esc(x.ar)+'</textarea>';b.textContent='حفظ'})}
$('phq').oninput=phShow;
$('phadd').onclick=async()=>{const t=$('phin').value;if(!t.trim())return;let r;try{r=await (await fetch('/phrases/add',{method:'POST',body:JSON.stringify({text:t})})).json()}catch(e){r={ok:false}}
  if(r.ok){$('phin').value='';$('lrnmsg').textContent='✓ اتحفظ '+r.added+' صياغة'+(r.added?'':' (كانت محفوظة قبل كده أو أقصر من ٣ كلمات)')+'. عندك دلوقتي '+r.n+'.'}else $('lrnmsg').textContent='✗ ما اتحفظش، جرّب تاني.';phLoad();learned()};
phLoad();
async function learned(){try{const L=await (await fetch('/learned')).json();
  $('lrn').textContent='القاموس: '+L.dict+' كلمة · صياغاتك: '+L.wording+' · ذاكرة الترجمة: '+(L.tm||0)+' فقرة · صياغاتي: '+(L.phrases||0)+' · قوالب شركات: '+L.templates+' · مكتبة المعتمدات: '+L.library+(L.last_auto?' · آخر نسخة احتياطية تلقائية على الجهاز: '+L.last_auto:'');
  $('libn').textContent='('+L.lib.length+')';
  const B=L.bk||{};$('bkoff').hidden=!B.dir;
  $('bkd').innerHTML=B.dir?('النسخة اليومية التلقائية بتتحفظ كمان في: <b>'+esc(B.dir)+'</b>'+(B.dir_ok?(B.last_dir?' — آخر نسخة: '+esc(B.last_dir):''):' — <b style="color:#b00">الفولدر مش موجود دلوقتي</b> (لو فلاشة، دخّلها والنسخة هتتحط لوحدها)'))
    :'النسخة اليومية التلقائية بتتحفظ على اللاب بس. اختار فولدر (فلاشة أو OneDrive) عشان تتحفظ برا اللاب كمان.';
  $('liblist').innerHTML=L.lib.map(x=>'<div class="row" style="flex-wrap:nowrap;gap:6px;border-top:1px solid var(--bd);padding:.3em 0"><span style="flex:1">'+esc(x.name_ar)+(x.year?' — '+esc(x.year):'')+' <small class="s">('+esc(x.file)+(x.template?' · قالب الشركة':'')+')</small></span><button class="sec" type="button" data-lid="'+esc(x.id)+'" style="color:#b00;min-width:2.2em;flex:0" title="شيله من المكتبة">✕</button></div>').join('');
  $('liblist').querySelectorAll('[data-lid]').forEach(b=>b.onclick=async()=>{if(!confirm('أشيل التقرير ده من المكتبة؟ (قالب الشركة لو اتعمل منه بيفضل زي ما هو)'))return;
    await fetch('/lib/del',{method:'POST',body:JSON.stringify({id:b.dataset.lid})});learned()});}catch(e){}}
learned();
$('bkpick').onclick=async()=>{$('bkd').textContent='اختار الفولدر من النافذة اللي فتحت (ممكن تكون ورا المتصفح)...';
  let r;try{r=await (await fetch('/backup/pick')).json()}catch(e){r={ok:false,error:'الاتصال اتقطع'}}
  if(!r.ok&&!r.cancel)$('lrnmsg').textContent='✗ '+r.error;learned()};
$('bkoff').onclick=async()=>{if(!confirm('أوقف حفظ النسخة اليومية في الفولدر ده؟ (النسخة على اللاب بتفضل شغالة)'))return;await fetch('/backup/off');learned()};
$('restore').onchange=async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;
  if(!confirm('أرجّع اللي البرنامج اتعلّمه من «'+f.name+'»؟\\nالقاموس والصياغات والقوالب الحالية هتتبدل باللي في الملف. نسخة من الحالي بتتحفظ الأول على الجهاز، فلو غلطت تقدر ترجعها.'))return;
  $('lrnmsg').textContent='جاري الاسترجاع...';
  let r;try{r=await (await fetch('/restore',{method:'POST',body:await f.arrayBuffer()})).json()}catch(x){r={ok:false,error:'الاتصال اتقطع'}}
  $('lrnmsg').textContent=r.ok?'✓ اترجّع: القاموس '+r.dict+' · الصياغات '+r.wording+' · القوالب '+r.templates+' · المكتبة '+r.library:'✗ '+r.error;learned()};
$('packadd').onchange=async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;
  $('lrnmsg').textContent='جاري الإضافة...';
  let r;try{r=await (await fetch('/pack',{method:'POST',body:await f.arrayBuffer()})).json()}catch(x){r={ok:false,error:'الاتصال اتقطع'}}
  $('lrnmsg').textContent=r.ok?'✓ اتضاف الجديد بس: القاموس '+r.dict+' · صياغات معتمدة '+r.phrases+' · فقرات ثابتة '+r.tm+'. اللي كان عندك زي ما هو.':'✗ '+r.error;learned()};
$('packnew').onchange=async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;
  if(!confirm('أمسح القاموس والصياغات المعتمدة وذاكرة الترجمة اللي عندك، وأحط «'+f.name+'» مكانهم؟\\nالقواعد الأساسية وقوالب الشركات والمكتبة هتفضل. نسخة احتياطية كاملة بتتحفظ الأول.'))return;
  $('lrnmsg').textContent='جاري الحفظ ثم البدء من جديد...';
  let r;try{r=await (await fetch('/packnew',{method:'POST',body:await f.arrayBuffer()})).json()}catch(x){r={ok:false,error:'الاتصال اتقطع'}}
  $('lrnmsg').textContent=r.ok?'✓ بدأنا من جديد: القاموس '+r.dict+' · صياغات معتمدة '+r.phrases+' · فقرات ثابتة '+r.tm+(r.saved?'. القديم محفوظ في: '+r.saved:''):'✗ '+r.error;learned()};
$('libadd').onchange=async e=>{const fs=[...e.target.files];e.target.value='';let ok=0,bad=[];
  for(let i=0;i<fs.length;i++){const f=fs[i];$('lrnmsg').textContent='جاري إضافة '+(i+1)+' من '+fs.length+': '+f.name+(f.name.toLowerCase().endsWith('.doc')?' (بيتحوّل في Word)':'')+'...';
    let r;try{r=await (await fetch('/lib/add?name='+encodeURIComponent(f.name),{method:'POST',body:await f.arrayBuffer()})).json()}catch(x){r=null}
    if(!r){let alive=false;try{alive=(await fetch('/learned')).ok}catch(x){}
      if(!alive){$('lrnmsg').innerHTML='<b style="color:#b00">✗ البرنامج اتقفل أو اتفتح من جديد</b>، فالصفحة دي مبقتش متوصلة بيه. اتضاف '+ok+' من '+fs.length+'. افتح البرنامج تاني من أيقونته واختار الملفات اللي فاضلة (اللي اتضافت مش بتتكرر).';learned();return}
      r={ok:false,error:'الاتصال اتقطع'}}
    if(r.ok)ok++;else bad.push(f.name+': '+r.error)}
  $('lrnmsg').textContent='✓ اتضاف '+ok+' من '+fs.length+(bad.length?' — ✗ '+bad.join(' · '):'');learned()};
async function approved(inp){const file=inp.files[0];if(!file)return;const f=inp.dataset.appr;inp.value='';
  const m=[...$('rvlist').querySelectorAll('[data-am]')].find(x=>x.dataset.am===f);m.textContent='جاري المقارنة والتعلّم (لو الملف .doc هيتحوّل في Word)...';
  const r=await (await fetch('/rv/learnfinal?f='+encodeURIComponent(f)+'&name='+encodeURIComponent(file.name),{method:'POST',body:await file.arrayBuffer()})).json();
  if(!r.ok){m.textContent='✗ '+r.error;return}
  RVKEY='';loadRv();
  alert('✓ اتعلّم من المعتمدة. شغل البرنامج كان مطابق لها بنسبة '+r.sim+'%'+(r.learned?'\\nاتحفظت '+r.learned+' صياغة.':'')+(r.tm?'\\nذاكرة الترجمة: اتحفظت '+r.tm+' فقرة.':'')+(r.template?'\\nواتحفظت كقالب للشركة دي.':'')+(r.suggest.length?'\\nفيه '+r.suggest.length+' كلمة مقترحة للقاموس: دوس على اللينك تحت اسم التقرير.':''))}
async function rerun(f){
  if(JOB&&!$('go').textContent.startsWith('تحديث ملف جديد')&&$('go').disabled){return}
  $('go').disabled=true;$('res').hidden=true;$('log').textContent='تشغيل نفس ملفات «'+f+'» تاني...';$('log').className='';$('pb').style.width='0';
  const r=await (await fetch('/rerun',{method:'POST',body:JSON.stringify({f})})).json();
  if(!r.ok){$('log').textContent=r.error;$('log').className='er';$('go').disabled=!ready();return}
  JOB=r.job;$('stop').hidden=false;$('stop').disabled=false;TIMER=setInterval(poll,1500);$('log').scrollIntoView({behavior:'smooth'});}
let CFG={keys:{},models:{}};
function setProv(){const p=$('prov').value,P=PROVS[p],man=p==='manual';
  $('model').hidden=man;$('keybox').hidden=man;$('costcard').hidden=man;$('manhint').hidden=!man;$('mlist').innerHTML=P.models.map(m=>'<option value="'+m+'">').join('');
  $('model').value=CFG.models[p]||P.models[0]||'';$('key').value=CFG.keys[p]||'';$('keyhint').textContent='— من '+P.keys_url+' · بيتحفظ على الجهاز ده بس';$('keymsg').textContent=''}
$('prov').onchange=()=>{CFG.keys[CFG.prov]=$('key').value;CFG.models[CFG.prov]=$('model').value;CFG.prov=$('prov').value;setProv();costHint()};
fetch('/cfg').then(r=>r.json()).then(c=>{CFG.keys=c.keys||{};CFG.models=c.models||{};if(c.key&&!CFG.keys.claude)CFG.keys.claude=c.key;
  CFG.prov=c.provider&&PROVS[c.provider]?c.provider:'manual';$('prov').value=CFG.prov;setProv();
  $('batch').checked=!!c.batch;$('effort').value=(c.effort===undefined?'low':c.effort);costHint();});
async function finalize(f,box){
  const d=await (await fetch('/rv/data?f='+encodeURIComponent(f))).json();
  const left=d.items.length-Object.values(d.done||{}).filter(Boolean).length;
  if(!confirm((left?'لسه فيه '+left+' بند ما اتراجعش.\\n':'')+'احفظ أي تعديلات عملتها في ملف الورد الأول.\\nأعمل نسخة التسليم النهائي دلوقتي؟'))return;
  box.textContent='جاري عمل الملف النهائي...';
  const r=await (await fetch('/rv/final',{method:'POST',body:JSON.stringify({f})})).json();
  box.textContent=r.ok?('✓ اتعمل: '+r.files.join(' و ')+' — في نفس الفولدر. اتشال '+r.removed.hl+' تظليل و'+r.removed.cm+' تعليق و'+r.removed.link+' لينك.'+(r.note?' '+r.note:'')):('✗ '+r.error);
  if(r.ok){learnBox(r.suggest,box);
    const extra=[];if(r.learned)extra.push('اتحفظت '+r.learned+' صياغة من تعديلاتك، وهتتطبق لوحدها في التقارير الجاية');
    if(r.tm)extra.push('واتحفظت '+r.tm+' فقرة في ذاكرة الترجمة، مش هتتبعت لـClaude تاني');
    if(r.template)extra.push('واتحفظ الملف كقالب للشركة دي للسنة الجاية');
    if(extra.length)box.textContent+=' — '+extra.join('، ')+'.';}}
function learnBox(S,after){if(!S||!S.length)return;const d=document.createElement('div');d.className='card';d.style.border='2px solid #d9a400';
  d.innerHTML='<b>الكلمات اللي غيّرتها في الورد</b><p class="s" style="margin:.3em 0 .5em">علّم على اللي عايزه يتصلح لوحده في التقارير الجاية:</p>'
   +S.map((x,i)=>'<label style="display:block;font-weight:400;margin:.3em 0"><input type="checkbox" data-i="'+i+'"> '+esc(x.wrong)+' ← <b>'+esc(x.right)+'</b>'+(x.n>1?' <small>('+x.n+' مرات)</small>':'')+'</label>').join('')
   +'<button type="button">أضف للقاموس</button> <span class="m"></span>';
  after.after(d);d.querySelector('button').onclick=async()=>{const ch=[...d.querySelectorAll('input:checked')].map(c=>S[+c.dataset.i]);
    if(!ch.length){d.querySelector('.m').textContent='علّم على كلمة الأول';return}let ok=0;
    for(const x of ch){const j=await (await fetch('/dict/add',{method:'POST',body:JSON.stringify({wrong:x.wrong,right:x.right})})).json();if(j.ok)ok++}
    d.querySelector('.m').textContent='✓ اتضاف '+ok+' للقاموس';d.querySelector('button').disabled=true;};}
const NEED={pdf:'PDF التقرير',cr:'السجل التجاري',xl:'الإكسيل'};
function ready(){const miss=Object.keys(NEED).filter(k=>!$(k).files[0]).map(k=>NEED[k]);
  $('need').textContent=miss.length?'ناقص: '+miss.join('، '):'';return !miss.length}
['pdf','cr','xl','tpl'].forEach(i=>$(i).onchange=()=>{if(!JOB)$('go').disabled=!ready();if(i==='cr'||i==='pdf')libMatch();if(i==='tpl')libShow()});ready();
let LIB=null;
let LIBN=0;
async function libMatch(){LIB=null;libShow();const c=$('cr').files[0],p=$('pdf').files[0];if(!c&&!p)return;const n=++LIBN;const fd=new FormData();
  if(c)fd.append('cr',c,c.name);if(p)fd.append('pdf',p,p.name);$('libbox').hidden=false;$('libttl').textContent='بدوّر على أقرب قالب في المعتمدات...';$('libinfo').textContent='';
  let r={};try{r=await (await fetch('/tpl/match',{method:'POST',body:fd})).json()}catch(e){}if(n!==LIBN)return;LIB=r.match||null;libShow();}
function libShow(){const show=!!LIB&&!$('tpl').files[0];$('libbox').hidden=!show;
  if(!LIB)return;
  if(LIB.near){$('libttl').textContent='مفيش تقرير معتمد للشركة دي قبل كده — أقرب قالب: '+(LIB.name_ar||'')+(LIB.year?' '+LIB.year:'');
    $('libinfo').textContent='نفس الإيضاحات: '+(LIB.same.join('، ')||'—')+(LIB.miss.length?' · الجديد في التقرير ده (هيتترجم من الإنجليزي): '+LIB.miss.join('، '):'')+'. شيل العلامة لو عايز قالب الوفاق.'}
  else{$('libttl').textContent='استخدم آخر تقرير اتسلّم لنفس الشركة كقالب';
    $('libinfo').textContent=(LIB.name_ar||'')+(LIB.report?' — '+LIB.report:'')+(LIB.date?' — اتسلّم '+LIB.date:'')+'. أدق وأسرع من قالب الوفاق.'}}
function costHint(){const p=$('prov').value,b=$('batch').checked,ok=(p==='claude'||p==='openai');
  $('costhint').textContent=b&&!ok?'وضع الدفعة مش متاح مع المزوّد ده، هيشتغل عادي.':(b?'النتيجة هتتأخر. لو قفلت البرنامج، شغّل نفس الملفات تاني وهيكمل من نفس الدفعة.':'');
  CFG.batch=b;CFG.effort=$('effort').value;}
$('batch').onchange=costHint;$('effort').onchange=costHint;
$('outdir').onclick=()=>fetch('/open?what=out');
$('test').onclick=async()=>{$('keymsg').textContent='جاري الاختبار...';
  const r=await (await fetch('/test',{method:'POST',body:JSON.stringify({provider:$('prov').value,key:$('key').value,model:$('model').value})})).json();
  $('keymsg').textContent=r.ok?'✓ المفتاح شغال':'✗ '+r.error;};
$('go').onclick=async()=>{
  if($('prov').value!=='manual'&&!$('key').value.trim()){$('keymsg').textContent='✗ اكتب مفتاح API الأول';return}
  const fd=new FormData();fd.append('key',$('key').value.trim());fd.append('model',$('model').value);fd.append('provider',$('prov').value);
  fd.append('batch',$('batch').checked?'1':'');fd.append('effort',$('effort').value);
  if(LIB&&!$('tpl').files[0]&&$('uselib').checked){fd.append('lib',LIB.key);fd.append('libname',(LIB.near?'أقرب تقرير معتمد: ':'آخر تقرير اتسلّم لنفس الشركة: ')+(LIB.name_ar||'')+(LIB.year?' '+LIB.year:''))}
  for(const k of ['pdf','cr','xl','tpl'])if($(k).files[0])fd.append(k,$(k).files[0],$(k).files[0].name);
  $('go').disabled=true;$('res').hidden=true;$('log').textContent='رفع الملفات...';$('log').className='';$('pb').style.width='0';
  const r=await (await fetch('/run',{method:'POST',body:fd})).json();
  if(!r.ok){$('log').textContent=r.error;$('log').className='er';$('go').disabled=!ready();return}
  JOB=r.job;$('stop').hidden=false;TIMER=setInterval(poll,1500);};
$('stop').onclick=()=>{if(JOB)fetch('/stop?job='+JOB);$('stop').disabled=true};
let PSIG='';
async function copyText(t){try{await navigator.clipboard.writeText(t);return true}catch(e){
  const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();let ok=false;try{ok=document.execCommand('copy')}catch(_){}a.remove();return ok}}
function showPaste(P,BR){
  if(!P){$('paste').hidden=true;PSIG='';return}
  $('bridgenote').hidden=!BR;
  $('paste').hidden=false;const sig=P.parts.map(x=>x.id).join(',');
  if(sig!==PSIG){PSIG=sig;
    $('pastehelp').textContent=P.round===1?'١) افتح claude.ai (أو التطبيق) وابدأ محادثة جديدة. ٢) انسخ الرسالة والصقها هناك، أو حمّلها كملف وارفعه. ٣) انسخ رد Claude كله والصقه في المربع وادوس «حفظ الرد» — أو لو رد بملف، حمّله وادوس «رفع ملف الرد».'
      :'ابعت الرسايل دي بالترتيب في نفس المحادثة اللي بعت فيها الرسالة الأولى، والصق رد كل واحدة في المربع بتاعها.';
    $('parts').innerHTML=P.parts.map(x=>'<div style="border-top:1px solid var(--bd);padding:.6em 0" data-id="'+x.id+'"><b>'+esc(x.title)+'</b>'
      +(x.upload?'<div class="er" style="font-size:.88rem">ارفع ملف التقرير الإنجليزي PDF مع الرسالة دي (التقرير صور).</div>':'')
      +'<div class="row" style="margin:.4em 0"><button class="sec" type="button" data-a="copy">نسخ الرسالة</button><a class="dl" href="/paste/file?job='+JOB+'&id='+x.id+'">تحميل كملف</a></div>'
      +'<label class="dl" style="text-align:center;cursor:pointer;font-weight:400">⬆ رفع ملف الرد (لو Claude رد بملف)<input type="file" data-a="file" accept=".json,.txt,.md,text/*,application/json" hidden></label>'
      +'<textarea rows="4" style="width:100%;box-sizing:border-box;font:inherit" placeholder="الصق رد Claude هنا"></textarea>'
      +'<div class="row"><button type="button" data-a="save">حفظ الرد</button><span class="m"></span></div></div>').join('');
    $('paste').scrollIntoView({behavior:'smooth',block:'start'});
    $('parts').querySelectorAll('[data-id]').forEach(d=>{const id=d.dataset.id,m=d.querySelector('.m');
      d.querySelector('[data-a=copy]').onclick=async()=>{const t=await (await fetch('/paste/text?job='+JOB+'&id='+id)).text();
        m.textContent=(await copyText(t))?'✓ اتنسخت — الصقها في Claude':'✗ النسخ ما اشتغلش، استخدم «تحميل كملف»';};
      d.querySelector('[data-a=file]').onchange=async e=>{const f=e.target.files[0];if(!f)return;
        d.querySelector('textarea').value=await f.text();e.target.value='';d.querySelector('[data-a=save]').click();};
      d.querySelector('[data-a=save]').onclick=async()=>{const t=d.querySelector('textarea').value;if(!t.trim()){m.textContent='الصق الرد الأول';return}
        m.textContent='...';const r=await (await fetch('/paste',{method:'POST',body:JSON.stringify({job:JOB,id,text:t})})).json();
        m.textContent=(r.ok?'✓ ':'✗ ')+r.msg;m.className='m'+(r.ok?'':' er');};});}
  P.parts.forEach(x=>{const d=$('parts').querySelector('[data-id="'+x.id+'"]');if(d&&P.ok[x.id]){const m=d.querySelector('.m');if(!m.textContent.startsWith('✓'))m.textContent='✓ '+P.ok[x.id]}});}
async function poll(){
  let s;try{s=await (await fetch('/status?job='+JOB)).json()}catch(e){return}
  $('log').textContent=s.log.join('\\n');$('log').scrollTop=1e9;$('pb').style.width=(s.prog*100)+'%';
  $('go').textContent=s.done?'تحديث ملف جديد':(s.paste?(s.bridge?'الـapp بيكلّم Claude لوحده…':'الرسالة جاهزة ↑ انسخها من فوق'):'جاري التحديث… '+Math.round(s.prog*100)+'%'+(s.eta?' · فاضل حوالي '+s.eta+' دقيقة':''));
  showPaste(s.paste,s.bridge);$('another').hidden=!!s.done;
  if(!s.done)return;
  clearInterval(TIMER);$('stop').hidden=true;$('stop').disabled=false;
  if(s.error){$('log').className='er'}
  if(s.result){const R=s.result;
    $('rvbtn').href='/review?f='+encodeURIComponent(R.folder);
    $('finbtn').onclick=()=>finalize(R.folder,$('finmsg'));
    $('files').innerHTML=R.files.map(f=>'<a class="dl" href="#" data-f="'+esc(f)+'">فتح: '+esc(f)+'</a>').join('');
    const J=JOB;$('files').querySelectorAll('a.dl').forEach(a=>a.onclick=e=>{e.preventDefault();fetch('/open?job='+J+'&f='+encodeURIComponent(a.dataset.f))});
    const li=(id,a)=>$(id).innerHTML=(a.length?a:['لا يوجد']).map(x=>'<li>'+esc(x)+'</li>').join('');
    const lip=(id,a)=>$(id).innerHTML=(a.length?a:[{text:'لا يوجد'}]).map(x=>'<li>'+esc(x.text)+(x.page?' <a class="pg" target="_blank" href="/rv/pdf?f='+encodeURIComponent(R.folder)+'&src='+(x.src==='cr'?'cr':'pdf')+'&p='+x.page+'#page='+x.page+'">فتح الموضع ('+(x.src==='cr'?'السجل':'التقرير')+' ص '+x.page+')</a>':'')+'</li>').join('');
    lip('conf',R.conflicts);lip('flags',R.flags);li('del',R.deleted.map(x=>x+' …'));li('delr',R.deleted_rows);$('res').hidden=false;}
  JOB=null;$('go').disabled=!ready();}
</script></body></html>"""


def page():
    vl = '<br>'.join('نسخة %s — اتعملت %s' % v for v in VERSIONS)
    from engine.llm import PROVIDERS
    provs = '<option value="manual">بدون مفتاح — Claude العادي (نسخ ولصق)</option>' + ''.join(
        '<option value="%s">%s</option>' % (k, v['name']) for k, v in PROVIDERS.items())
    pj = {k: {'models': v['models'], 'keys_url': v['keys_url']} for k, v in PROVIDERS.items()}
    pj['manual'] = {'models': [], 'keys_url': ''}
    pj = json.dumps(pj, ensure_ascii=False)
    return PAGE.replace('%V0%', V0).replace('%D0%', D0).replace('%VERLIST%', vl).replace('%PROVS%', provs).replace('%PROVJSON%', pj)


def parse_multipart(handler):
    n = int(handler.headers.get('Content-Length', '0') or 0)
    raw = handler.rfile.read(n)
    msg = BytesParser(policy=email_default).parsebytes(
        b'Content-Type: ' + handler.headers.get('Content-Type', '').encode() + b'\r\n\r\n' + raw)
    fields, files = {}, {}
    for part in msg.iter_parts():
        name = part.get_param('name', header='content-disposition')
        fn = part.get_filename()
        data = part.get_payload(decode=True) or b''
        if fn:
            files[name] = (fn, data)
        else:
            fields[name] = data.decode('utf-8', 'replace')
    return fields, files


OUT_LOCK = threading.Lock()
PASTE_LOCK = threading.Lock()
BRIDGE = os.path.join(APPDIR, 'bridge')     # the «برنامج الترجمة» app in Claude answers the messages through these files


def _state_rw(sp, fn):
    try:
        with open(sp, encoding='utf-8') as fh:
            st = json.load(fh)
    except (OSError, ValueError, TypeError):
        st = {}
    fn(st)
    if sp:
        with open(sp, 'w', encoding='utf-8') as fh:
            json.dump(st, fh, ensure_ascii=False)
    return st


def accept_reply(j, part, text):
    from engine.manual import check_reply
    pid = part['id']
    ok, msg = check_reply(text, pid, part.get('expect'))
    if ok:
        with PASTE_LOCK:
            _state_rw(j.paste.get('state'), lambda st: st.setdefault('answers', {}).__setitem__(pid, text))
            j.paste['ok'][pid] = msg
            if all(x['id'] in j.paste['ok'] for x in j.paste['parts']):
                j.pasted.set()
    return ok, msg


def bridge_alive():
    try:
        return time.time() - os.path.getmtime(os.path.join(BRIDGE, 'alive.txt')) < 20
    except OSError:
        return False


def bridge_post(job):
    """put the waiting messages where the app picks them up; round 2 carries round 1 as its conversation"""
    try:
        os.makedirs(BRIDGE, exist_ok=True)
        P = job.paste; ctx = None
        if P['round'] == 1:
            _state_rw(P.get('state'), lambda st: st.__setitem__('r1_text', P['parts'][0]['text']))
        else:
            st = _state_rw(P.get('state'), lambda st: None) if P.get('state') else {}
            if st.get('r1_text') and (st.get('answers') or {}).get('outline'):
                ctx = [st['r1_text'], st['answers']['outline']]
        for x in P['parts']:
            q = {'job': job.id, 'id': x['id'], 'round': P['round'], 'title': x['title'], 'text': x['text'],
                 'upload': bool(x.get('upload')), 'ctx': ctx, 'n': len(P['parts']),
                 'report': os.path.basename(job.out or '')}
            tmp = os.path.join(BRIDGE, '%s__%s.q.tmp' % (job.id, x['id']))
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(q, fh, ensure_ascii=False)
            os.replace(tmp, tmp[:-4] + '.json')
    except Exception:
        err(traceback.format_exc())


def bridge_poll(job):
    """answers the app wrote back -> same check as a paste"""
    if not os.path.isdir(BRIDGE):
        return
    for x in job.paste['parts']:
        if x['id'] in job.paste['ok']:
            continue
        base = os.path.join(BRIDGE, '%s__%s' % (job.id, x['id']))
        ap = base + '.answer.txt'
        if not os.path.exists(ap):
            continue
        try:
            text = open(ap, encoding='utf-8').read()
            os.remove(ap)
        except OSError:
            continue
        ok, msg = accept_reply(job, x, text)
        if ok:
            job.say('✓ %s: اتسلم الرد من الـapp.' % x['title'])
            for ext in ('.q.json', '.err.json'):
                try:
                    os.remove(base + ext)
                except OSError:
                    pass
        else:
            with open(base + '.err.json', 'w', encoding='utf-8') as fh:
                json.dump({'msg': msg, 't': time.time()}, fh, ensure_ascii=False)


def bridge_clear(job):
    try:
        for n in os.listdir(BRIDGE):
            if n.startswith(job.id + '__'):
                os.remove(os.path.join(BRIDGE, n))
    except OSError:
        pass
STATS = os.path.join(APPDIR, 'stats.json')


def stats():
    try:
        return json.load(open(STATS, encoding='utf-8'))
    except Exception:
        return {}


def add_stat(sec):
    """keep the last 10 run times (without paste waits) for the remaining-time estimate"""
    st = stats(); runs = (st.get('runs') or [])[-9:] + [round(sec)]
    st = {'runs': runs, 'avg': sum(runs) / len(runs)}
    try:
        os.makedirs(APPDIR, exist_ok=True); json.dump(st, open(STATS, 'w', encoding='utf-8'))
    except OSError:
        pass


class Job:
    def __init__(self, jid):
        self.id, self.log, self.prog, self.done, self.error, self.result = jid, [], 0.0, False, None, None
        self.stopped = False
        self.dir = os.path.join(WORK, jid)
        self.out = None
        self.pdfs = {}
        self.paste = None          # no-key mode: {'round', 'parts', 'state'} while waiting for Claude's replies
        self.pasted = threading.Event()
        self.t0, self.waited, self.wait_from = time.time(), 0.0, None     # time spent waiting for your paste doesn't count

    def active(self):
        w = self.waited + ((time.time() - self.wait_from) if self.wait_from else 0)
        return max(0.0, time.time() - self.t0 - w)

    def eta(self):
        """minutes left (None when unknown): the program's own past runs + this run's speed so far"""
        if self.done or self.paste:
            return None
        p = min(max(self.prog, 0.0), 0.99)
        hist = stats().get('avg')
        guesses = []
        if p >= 0.08:
            guesses.append(self.active() / p * (1 - p))
        if hist:
            guesses.append(max(0.0, hist - self.active()) if p < 0.08 else hist * (1 - p))
        if not guesses:
            return None
        g = guesses[0] if len(guesses) == 1 else (0.6 * guesses[0] + 0.4 * guesses[1])
        return max(1, int(round(g / 60.0)))

    def say(self, m):
        self.log.append(str(m))


def worker(job, fields, files):
    try:
        from engine import engine
        os.makedirs(job.dir, exist_ok=True)
        paths = {}
        for k, (fn, data) in files.items():
            p = os.path.join(job.dir, k + os.path.splitext(fn)[1].lower())
            with open(p, 'wb') as f:
                f.write(data)
            paths[k] = p
        pdf_name = files['pdf'][0]
        base = safe_name(os.path.splitext(pdf_name)[0])
        out = os.path.join(out_root(), base)
        with OUT_LOCK:      # two runs of the same file at once must never share a folder
            if os.path.exists(out):
                stamp = out + ' ' + time.strftime('%Y-%m-%d %H-%M')
                out, n = stamp, 2
                while os.path.exists(out):
                    out = '%s (%d)' % (stamp, n); n += 1
            os.makedirs(out)
        job.out = out
        src_pdfs = {}
        for k in ('pdf', 'cr'):
            fn = os.path.basename(files[k][0]) or (k + '.pdf')
            dst = os.path.join(out, fn)
            if os.path.abspath(dst) in src_pdfs.values():
                dst = os.path.join(out, k + '_' + fn)
            shutil.copyfile(paths[k], dst); src_pdfs[k] = os.path.abspath(dst)
        job.pdfs = src_pdfs
        xl_name = os.path.basename(files['xl'][0])
        xl_copy = os.path.join(out, xl_name)
        shutil.copyfile(paths['xl'], xl_copy)
        tpl = paths.get('tpl')
        if not tpl and fields.get('lib'):
            from engine import library
            tpl = library.path_of(fields['lib'], os.path.join(CONFIG_DIR, 'template.docx'))
            if tpl:
                job.say('القالب: ' + (fields.get('libname') or 'تقرير معتمد قبل كده') + '.')
                try:                                   # «إعادة تشغيل» later uses the same template
                    os.makedirs(os.path.join(out, '.targama'), exist_ok=True)
                    json.dump({'lib': fields['lib'], 'libname': fields.get('libname', '')},
                              open(os.path.join(out, '.targama', 'lib.json'), 'w', encoding='utf-8'), ensure_ascii=False)
                except Exception:
                    err(traceback.format_exc())
        tpl = tpl or os.path.join(CONFIG_DIR, 'template.docx')
        from engine.manual import NeedPaste
        while True:
            try:
                res = engine.run(src_pdfs['pdf'], src_pdfs['cr'], xl_copy, tpl, out, fields.get('key', ''), fields.get('model', MODELS[0][0]),
                                 log=job.say, progress=lambda x: setattr(job, 'prog', float(x)), stop=lambda: job.stopped,
                                 xlsx_name=xl_name, out_base=base, provider=fields.get('provider', 'claude'),
                                 effort=fields.get('effort') or None, batch=bool(fields.get('batch')),
                                 state_dir=os.path.join(APPDIR, 'batches'))
                break
            except NeedPaste as need:
                # wait for the user to bring Claude's replies, then run again (answers are kept in the state file)
                job.pasted.clear()
                job.paste = {'round': need.round, 'parts': need.parts, 'state': need.state_path, 'ok': {}}
                job.wait_from = time.time()
                bridge_post(job)
                job.say('مستني ردود Claude: انسخ الرسالة اللي ظاهرة، ابعتها لـClaude، والصق رده.' if need.round == 1 else
                        'تمام. فاضل %d رسالة تانية في نفس المحادثة.' % len(need.parts))
                while not job.pasted.wait(1):
                    bridge_poll(job)
                    if job.stopped:
                        bridge_clear(job)
                        raise RuntimeError('اتوقف بطلبك. لو شغّلت نفس الملفات تاني هيكمل من آخر رد لصقته.')
                bridge_clear(job)
                job.paste = None
                if job.wait_from:
                    job.waited += time.time() - job.wait_from; job.wait_from = None
                job.say('جاري التكملة...')
        fl = [os.path.basename(res['docx']), os.path.basename(res['notes'])] + ([os.path.basename(res['pdf'])] if res.get('pdf') else [])
        job.result = {'folder': os.path.basename(out), 'files': fl, 'conflicts': res['conflicts'], 'flags': res['flags'],
                      'deleted': res['deleted'], 'deleted_rows': res['deleted_rows']}
        u = res.get('usage') or {}
        add_stat(job.active())
        try:
            import housekeep
            housekeep.delete_tmp(out)
        except Exception:
            pass
        job.say('الملفات في: ' + out)
        if fields.get('provider') != 'manual':
            job.say('استخدام النموذج: %s توكن دخل، %s خرج، %s من الكاش.' % (u.get('in', 0), u.get('out', 0), u.get('cache_read', 0))
                    + (' ومن الدفعة (بنص السعر): %s دخل، %s خرج.' % (u.get('batch_in', 0), u.get('batch_out', 0)) if u.get('batch_in') else ''))
        open_path(out)
    except Exception as ex:
        job.error = str(ex)
        job.say('خطأ: ' + str(ex))
        err(traceback.format_exc())
        job.say('التفاصيل محفوظة في: ' + ERRLOG)
    finally:
        job.done = True
        try:
            shutil.rmtree(job.dir, ignore_errors=True)
        except Exception:
            pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8', cache='no-store'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        b = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', cache)
        self.end_headers()
        self.wfile.write(b)

    def _json(self):
        n = int(self.headers.get('Content-Length', '0') or 0)
        try:
            return json.loads(self.rfile.read(n).decode('utf-8') or '{}')
        except Exception:
            return {}

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path in ('/', '/index.html'):
            return self._send(200, page(), 'text/html; charset=utf-8')
        if u.path == '/update/check':
            import updater
            return self._send(200, updater.check(VERSION_NUM))
        if u.path == '/cfg':
            return self._send(200, load_cfg())
        if u.path == '/status':
            j = JOBS.get(q.get('job', [''])[0])
            if not j:
                return self._send(404, {'error': 'no job'})
            pa = j.paste and {'round': j.paste['round'], 'ok': j.paste['ok'],
                              'parts': [{k: v for k, v in x.items() if k != 'text'} for x in j.paste['parts']]}
            return self._send(200, {'log': j.log[-300:], 'prog': j.prog, 'done': j.done, 'error': j.error, 'result': j.result, 'paste': pa,
                                    'eta': j.eta(), 'bridge': bridge_alive()})
        if u.path == '/busy':
            return self._send(200, {'busy': any(not j.done for j in JOBS.values())})
        if u.path in ('/paste/text', '/paste/file'):
            j = JOBS.get(q.get('job', [''])[0]); pid = q.get('id', [''])[0]
            part = next((x for x in (j.paste or {}).get('parts', []) if x['id'] == pid), None) if j else None
            if not part:
                return self._send(404, {'error': 'not found'})
            if u.path == '/paste/text':
                return self._send(200, part['text'], 'text/plain; charset=utf-8')
            b = part['text'].encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote('رسالة_لـClaude_%s.txt' % pid))
            self.send_header('Content-Length', str(len(b)))
            self.end_headers(); self.wfile.write(b)
            return
        if u.path == '/dictionary':
            from dict_page import DICT
            return self._send(200, DICT, 'text/html; charset=utf-8')
        if u.path == '/phrasebook':                 # نسخة ٥٥: a page for his approved wordings, like the dictionary's
            from phrase_page import PHRASES
            return self._send(200, PHRASES, 'text/html; charset=utf-8')
        if u.path == '/mem':
            from engine import memory
            return self._send(200, {'items': memory.wording_list()})
        if u.path == '/tm':
            from engine import tm
            return self._send(200, {'count': tm.count()})
        if u.path == '/dict':
            from engine import dictionary
            return self._send(200, {'entries': dictionary.load()})
        if u.path == '/review':
            from review_page import REVIEW
            return self._send(200, REVIEW, 'text/html; charset=utf-8')
        if u.path == '/rv/list':
            return self._send(200, rv_list())
        if u.path == '/backup':
            from engine import backup
            b = backup.make()
            self.send_response(200)
            self.send_header('Content-Type', 'application/zip')
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(backup.name()))
            self.send_header('Content-Length', str(len(b)))
            self.end_headers(); self.wfile.write(b)
            return
        if u.path == '/learned':
            from engine import backup, library
            try:
                autos = sorted(f for f in os.listdir(backup.AUTO) if f.endswith('.zip'))
            except OSError:
                autos = []
            return self._send(200, dict(backup.summary(), lib=library.items(), last_auto=autos[-1][:10] if autos else '',
                                        bk=backup.status(backup_dir())))
        if u.path == '/prefs':
            return self._send(200, load_cfg().get('ui', {}))
        if u.path == '/phrases':
            from engine import phrases
            return self._send(200, {'items': phrases.load()})
        if u.path == '/backup/pick':                           # Windows folder dialog
            ps = ("Add-Type -AssemblyName System.Windows.Forms;$f=New-Object System.Windows.Forms.FolderBrowserDialog;"
                  "$f.Description='اختار الفولدر اللي النسخة الاحتياطية اليومية تتحفظ فيه (فلاشة، OneDrive، D:)';"
                  "$f.ShowNewFolderButton=$true;$w=New-Object System.Windows.Forms.Form;$w.TopMost=$true;"
                  "if($f.ShowDialog($w) -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8;$f.SelectedPath}")
            try:
                r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, timeout=600,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                path = r.stdout.decode('utf-8', 'replace').strip()
            except Exception as ex:
                return self._send(200, {'ok': False, 'error': 'ما قدرتش أفتح اختيار الفولدر (%s)' % ex})
            if not path:
                return self._send(200, {'ok': False, 'cancel': True})
            from engine import backup
            path = os.path.join(path, 'برنامج الترجمة - نسخ احتياطية') if not path.rstrip('\\/').endswith('نسخ احتياطية') else path
            c = load_cfg(); c['backup_dir'] = path; save_cfg(c)
            backup.auto(extra=path)
            return self._send(200, dict(backup.status(path), ok=True))
        if u.path == '/backup/off':
            c = load_cfg(); c['backup_dir'] = ''; save_cfg(c)
            return self._send(200, {'ok': True})
        if u.path in ('/rv/data', '/rv/pdf', '/rv/open', '/rv/cur'):
            d = review_dir(q.get('f', [''])[0])
            if not d:
                return self._send(404, {'error': 'المراجعة مش موجودة'})
            with RV_LOCK:
                r = rv_load(d)
            if u.path == '/rv/data':
                try:
                    rank_cached(d, r)
                except Exception:
                    err(traceback.format_exc())
                return self._send(200, r)
            if u.path == '/rv/cur':                # the item's paragraph as it is now in the saved Word file
                it = next((x for x in r.get('items', []) if str(x.get('id')) == q.get('id', [''])[0]), None)
                src = os.path.join(d, os.path.basename(r.get('docx', '')))
                try:
                    from engine import live
                    t = live.current_text(src, it) if it and os.path.exists(src) else None
                except Exception:
                    err(traceback.format_exc()); t = None
                return self._send(200, {'ok': True, 'text': t})
            if u.path == '/rv/open':
                p = os.path.join(d, os.path.basename(r.get('docx', '')))
                if os.path.exists(p):
                    open_path(p)
                return self._send(200, {'ok': True})
            fn = os.path.basename(r.get('cr' if q.get('src', [''])[0] == 'cr' else 'pdf', ''))
            p = os.path.join(d, fn)
            if fn and os.path.exists(p):
                with open(p, 'rb') as fh:          # the browser keeps it: moving between items doesn't read it again (نسخة ٥١)
                    return self._send(200, fh.read(), 'application/pdf', 'private, max-age=3600')
            return self._send(404, {'error': 'not found'})
        if u.path.startswith('/pdf/'):
            parts = u.path.split('/')
            j = JOBS.get(parts[2] if len(parts) > 2 else '')
            src = 'cr' if len(parts) > 3 and parts[3] == 'cr' else 'pdf'
            p = j.pdfs.get(src) if j else None
            if p and os.path.exists(p):
                with open(p, 'rb') as fh:
                    return self._send(200, fh.read(), 'application/pdf')
            return self._send(404, {'error': 'not found'})
        if u.path == '/stop':
            j = JOBS.get(q.get('job', [''])[0])
            if j:
                j.stopped = True; j.say('جاري الإيقاف...')
            return self._send(200, {'ok': True})
        if u.path == '/open':
            what = q.get('what', [''])[0]
            if what == 'gloss':
                open_path(os.path.join(CONFIG_DIR, 'glossary.json'))
            elif what == 'out':
                os.makedirs(out_root(), exist_ok=True); open_path(out_root())
            else:
                j = JOBS.get(q.get('job', [''])[0]); fn = os.path.basename(q.get('f', [''])[0])
                if j and j.out and fn and os.path.exists(os.path.join(j.out, fn)):
                    open_path(os.path.join(j.out, fn))
            return self._send(200, {'ok': True})
        return self._send(404, {'error': 'not found'})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path in ('/dict', '/dict/add', '/dict/test'):
            from engine import dictionary
            q = self._json()
            try:
                if u.path == '/dict/test':
                    return self._send(200, {'out': dictionary.Matcher(dictionary.load()).apply(q.get('text', ''))})
                if u.path == '/dict/add':
                    w, r = ' '.join(str(q.get('wrong', '')).split()), ' '.join(str(q.get('right', '')).split())
                    if not w or not r or w == r:
                        return self._send(200, {'ok': False, 'error': 'اكتب الغلط والصح'})
                    ents = [e for e in dictionary.load() if e['wrong'] != w]
                    ents.insert(0, {'wrong': w, 'right': r, 'en': '', 'except': []})
                    return self._send(200, {'ok': True, 'count': len(dictionary.save(ents))})
                return self._send(200, {'ok': True, 'count': len(dictionary.save(q.get('entries') or []))})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/quit':
            if any(not j.done for j in JOBS.values()):
                return self._send(200, {'ok': False})
            self._send(200, {'ok': True})
            threading.Timer(0.5, lambda: os._exit(0)).start()
            return
        if u.path == '/rv/del':
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            if any(not j.done and j.out and os.path.abspath(j.out) == os.path.abspath(d) for j in JOBS.values()):
                return self._send(200, {'ok': False, 'error': 'التقرير ده لسه شغال.'})
            try:
                import housekeep
                how = housekeep.to_recycle_bin(d)
                return self._send(200, {'ok': True, 'how': how})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': 'ماقدرتش أمسحه، غالباً فيه ملف منه مفتوح في Word. اقفله وجرّب تاني. (%s)' % ex})
        if u.path == '/rv/tatimma':
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                src = os.path.join(d, os.path.basename(rv_load(d).get('docx', '')))
                if not os.path.exists(src):
                    return self._send(200, {'ok': False, 'error': 'ملف الورد مش موجود في الفولدر.'})
                from engine import tatimma
                msgs = []
                if q.get('mode') == 'hdr':
                    from engine import fixhdr
                    tatimma._check_closed(src); tatimma._backup(src)
                    nb, nf = fixhdr.fix(src, os.path.join(d, '.targama', 'original.docx'))
                    if nb or nf:
                        try:
                            tatimma._fields(src, msgs.append, None)
                        except Exception:
                            pass
                    return self._send(200, {'ok': True, 'n': nb, 'nf': nf, 'note': ' '.join(msgs[-2:])})
                fn = {'add': tatimma.add, 'del': tatimma.remove, 'pages': tatimma.pages}.get(q.get('mode'), tatimma.remove)
                n = fn(src, log=msgs.append)
                return self._send(200, {'ok': True, 'n': n, 'note': ' '.join(msgs[-2:])})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path in ('/restore', '/pack', '/packnew', '/lib/add'):
            q = parse_qs(u.query)
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > 200 * 1024 * 1024:
                return self._send(200, {'ok': False, 'error': 'الملف فاضي أو كبير جداً'})
            data = self.rfile.read(n)
            try:
                if u.path == '/restore':
                    from engine import backup
                    return self._send(200, dict(backup.restore(data), ok=True))
                if u.path == '/packnew':
                    from engine import backup
                    if any(not j.done for j in JOBS.values()):
                        return self._send(200, {'ok': False, 'error': 'فيه تقرير شغال. استنى لما يخلص.'})
                    return self._send(200, dict(backup.start_over(data), ok=True))
                if u.path == '/pack':
                    from engine import backup
                    if not backup.is_pack(data):
                        return self._send(200, {'ok': False, 'error': 'الملف ده مش «حزمة تعلّم» لبرنامج الترجمة.'})
                    return self._send(200, dict(backup.merge_pack(data), ok=True))
                from engine import library
                name = os.path.basename(q.get('name', [''])[0]) or 'تقرير.docx'
                err('مكتبة المعتمدات: بضيف ' + name)
                if not name.lower().endswith(('.doc', '.docx')):
                    return self._send(200, {'ok': False, 'error': 'ارفع ملف ورد (.doc أو .docx).'})
                fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(name)[1]); os.close(fd)
                try:
                    with open(tmp, 'wb') as fh:
                        fh.write(data)
                    return self._send(200, dict(library.add(tmp, name), ok=True))
                finally:
                    os.remove(tmp)
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/prefs':                                 # screen choices: saved on the laptop, not in the browser
            c = load_cfg(); ui = c.setdefault('ui', {})
            for k, v in self._json().items():
                if k in ('ord',) and isinstance(v, str) and len(v) < 20:
                    ui[k] = v
            save_cfg(c)
            return self._send(200, {'ok': True})
        if u.path in ('/phrases/add', '/phrases/edit'):
            from engine import phrases
            q = self._json()
            try:
                if u.path == '/phrases/add':
                    t = str(q.get('text', ''))[:200000]
                    added = phrases.add(t)
                    ok = any(phrases._norm(' '.join(t.split())) == k for _, k in phrases._prepared()) if ' '.join(t.split()) else False
                    return self._send(200, {'ok': ok or bool(added), 'added': added, 'n': phrases.count(),
                                            'error': '' if ok or added else 'الصياغة ما اتحفظتش في الملف'})
                return self._send(200, {'ok': True, 'n': phrases.edit(str(q.get('id', '')), str(q.get('text', ''))[:20000])})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/lib/del':
            from engine import library
            return self._send(200, {'ok': True, 'n': library.remove(str(self._json().get('id', '')))})
        if u.path in ('/rv/dictlive', '/rv/phraselive'):
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                from engine import live
                with RV_LOCK:
                    r = rv_load(d)
                    src = os.path.join(d, os.path.basename(r.get('docx', '')))
                    if not os.path.exists(src):
                        return self._send(200, {'ok': False, 'error': 'ملف الورد مش موجود في الفولدر.'})
                    if u.path == '/rv/dictlive':
                        w, rt = ' '.join(str(q.get('wrong', '')).split()), ' '.join(str(q.get('right', '')).split())
                        if q.get('apply'):              # نسخة ٥٢: Word open -> the screen changes now, Word when it is closed
                            try:
                                live._check_closed(src)
                            except RuntimeError as ex:
                                held = []
                                ni = live.items_apply(r, [{'wrong': w, 'right': rt, 'en': '', 'except': []}], live.en_facts(src, r), held)
                                nh = live.add_held(r, held)
                                rv_save(d, r)
                                return self._send(200, {'ok': True, 'locked': True, 'error': str(ex), 'count': 0, 'items': ni, 'held': nh,
                                                        'items_html': {str(it.get('id')): it['html'] for it in r.get('items', [])}})
                        held = []
                        res = live.dict_apply(src, w, rt, r.get('items', []), bool(q.get('apply')), live.en_facts(src, r), held)
                        res['held'] = live.add_held(r, held) if q.get('apply') else len(held)
                        if q.get('apply'):
                            r['dict_applied'] = sorted(set(r.get('dict_applied') or []) | {w + '\u2192' + rt})
                            rv_save(d, r)
                        return self._send(200, dict(res, ok=True, items_html={str(it.get('id')): it['html'] for it in r.get('items', [])} if q.get('apply') else {}))
                    it = next((x for x in r.get('items', []) if str(x.get('id')) == str(q.get('id'))), None)
                    if it is None:
                        return self._send(200, {'ok': False, 'error': 'البند مش موجود'})
                    before = live._plain(it)
                    it['html'] = live.phrase_apply(src, it, str(q.get('text', '')), bool(q.get('nums')))
                    it['ph_old'] = before                   # نسخة ٥٥: «رجّع النص زي ما كان»
                    it.pop('phr', None)
                    rv_save(d, r)
                    return self._send(200, {'ok': True, 'html': it['html']})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/rv/autofix':                 # نسخة ٥١: dictionary + approved wording put in by themselves
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                from engine import live
                with RV_LOCK:
                    r = rv_load(d)
                    src = os.path.join(d, os.path.basename(r.get('docx', '')))
                    if not os.path.exists(src):
                        return self._send(200, {'ok': False, 'error': 'ملف الورد مش موجود في الفولدر.'})
                    had_en = 'en' in r
                    pend = live.auto_pending(src, r)
                    if not pend['dict'] and not pend['phrases']:
                        nh = live.add_held(r, pend['held'])
                        if r.get('dict_applied') != pend['all'] or nh or not had_en:
                            r['dict_applied'] = pend['all']; rv_save(d, r)
                        return self._send(200, {'ok': True, 'dict': 0, 'phrases': 0, 'held': nh})
                    try:
                        live._check_closed(src)
                    except RuntimeError:              # نسخة ٥٢: the screen shows the dictionary words changed anyway
                        if pend['dict']:
                            live.items_apply(r, pend['rules'], pend['en'], pend['held'])
                        nh = live.add_held(r, pend['held'])
                        rv_save(d, r)
                        return self._send(200, {'ok': True, 'locked': True, 'dict': pend['dict'], 'phrases': len(pend['phrases']), 'held': nh,
                                                'items': {str(it.get('id')): {'html': it['html'], 'auto_ph': bool(it.get('auto_ph'))}
                                                          for it in r.get('items', [])}})
                    nh0 = len(r.get('items', []))
                    res = live.auto_apply(src, r, pend)
                    res['held'] = len(r.get('items', [])) - nh0
                    rv_save(d, r)
                    return self._send(200, dict(res, ok=True, items={str(it.get('id')): {'html': it['html'], 'auto_ph': bool(it.get('auto_ph'))}
                                                                    for it in r.get('items', [])}))
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/rv/wordfix':                 # نسخة ٥٤: click a highlighted word on the screen and correct it there
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                from engine import live
                with RV_LOCK:
                    r = rv_load(d)
                    it = next((x for x in r.get('items', []) if str(x.get('id')) == str(q.get('id'))), None)
                    if it is None:
                        return self._send(200, {'ok': False, 'error': 'البند مش موجود'})
                    src = os.path.join(d, os.path.basename(r.get('docx', '')))
                    it['html'] = live.word_fix(src, it, int(q.get('li') or 0), str(q.get('line', '')), int(q.get('k') or 0),
                                               str(q.get('old', '')), str(q.get('new', '')))
                    rv_save(d, r)
                    return self._send(200, {'ok': True, 'html': it['html']})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/rv/undoph':                  # نسخة ٥٥: undo an approved wording put in place of a paragraph
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                from engine import live
                with RV_LOCK:
                    r = rv_load(d)
                    it = next((x for x in r.get('items', []) if str(x.get('id')) == str(q.get('id'))), None)
                    if it is None:
                        return self._send(200, {'ok': False, 'error': 'البند مش موجود'})
                    src = os.path.join(d, os.path.basename(r.get('docx', '')))
                    it['html'] = live._keep_labels(it.get('html', ''), live.undo_phrase(src, it))
                    it.pop('ph_old', None); it.pop('auto_ph', None)
                    rv_save(d, r)
                    return self._send(200, {'ok': True, 'html': it['html']})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/rv/held':                    # نسخة ٥٢: a change held back (not like the English) — he decides
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                from engine import live
                with RV_LOCK:
                    r = rv_load(d)
                    it = next((x for x in r.get('items', []) if str(x.get('id')) == str(q.get('id')) and x.get('held')), None)
                    if it is None:
                        return self._send(200, {'ok': False, 'error': 'البند مش موجود'})
                    if q.get('apply'):
                        src = os.path.join(d, os.path.basename(r.get('docx', '')))
                        it['html'] = live.held_apply(src, it)
                        it['held']['done'] = 'applied'
                    else:
                        it['held']['done'] = 'kept'
                    r.setdefault('done', {})[str(it['id'])] = True
                    rv_save(d, r)
                    return self._send(200, {'ok': True, 'html': it['html'], 'done': it['held']['done']})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/rv/check':
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            try:
                src = os.path.join(d, os.path.basename(rv_load(d).get('docx', '')))
                if not os.path.exists(src):
                    return self._send(200, {'ok': False, 'error': 'ملف الورد مش موجود في الفولدر.'})
                from engine import check, meaning
                items = check.check(src, os.path.join(d, '.targama', 'original.docx'))
                try:
                    items = sorted(meaning.check(d, src) + items, key=lambda x: x['lvl'] != 'err')
                except Exception as ex:
                    err(traceback.format_exc())
                    items.append({'lvl': 'warn', 'what': 'المعنى', 'text': 'فحص المعنى ما اشتغلش (%s).' % ex, 'where': ''})
                return self._send(200, {'ok': True, 'items': items})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': 'الفحص ما اشتغلش: %s (لو الملف مفتوح في Word احفظه الأول)' % ex})
        if u.path == '/rv/learnfinal':
            q = parse_qs(u.query); d = review_dir(q.get('f', [''])[0])
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > 80 * 1024 * 1024:
                return self._send(200, {'ok': False, 'error': 'الملف فاضي أو كبير جداً'})
            data = self.rfile.read(n)
            return self._send(200, learn_final(d, data, q.get('name', [''])[0]))
        if u.path == '/rv/final':
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False, 'error': 'المراجعة مش موجودة'})
            return self._send(200, make_final(d))
        if u.path == '/rv/mark':
            q = self._json(); d = review_dir(q.get('f'))
            if not d:
                return self._send(404, {'ok': False})
            with RV_LOCK:
                r = rv_load(d); r.setdefault('done', {})[str(q.get('id'))] = bool(q.get('done'))
                json.dump(r, open(os.path.join(d, 'مراجعة.json'), 'w', encoding='utf-8'), ensure_ascii=False)
            return self._send(200, {'ok': True})
        if u.path == '/test':
            q = self._json()
            try:
                from engine.llm import make
                make(q.get('provider', 'claude'), q.get('key', ''), q.get('model', '')).test()
                remember(q.get('provider', 'claude'), q.get('key', ''), q.get('model', ''))
                return self._send(200, {'ok': True})
            except Exception as ex:
                return self._send(200, {'ok': False, 'error': str(ex)})
        if u.path == '/update/apply':
            if any(not j.done for j in JOBS.values()):
                return self._send(200, {'ok': False, 'error': 'فيه تحديث تقرير شغال. استنى لما يخلص وبعدين حدّث.'})
            try:
                import updater
                updater.apply()
                updater.restart()
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': 'التحديث فشل والنسخة الحالية زي ما هي: %s' % ex})
            threading.Timer(1.5, lambda: os._exit(0)).start()
            return self._send(200, {'ok': True})
        if u.path == '/tm/clear':
            from engine import tm
            tm.clear()
            return self._send(200, {'ok': True})
        if u.path == '/mem/del':
            from engine import memory
            q2 = self._json()
            memory.forget_wording(None if q2.get('all') else q2.get('key', ''))
            return self._send(200, {'ok': True})
        if u.path == '/tpl/match':
            try:
                fields, files = parse_multipart(self)
                if 'cr' not in files and 'pdf' not in files:
                    return self._send(200, {'match': None})
                from engine import memory, library, register
                tmps = {}
                for k in ('cr', 'pdf'):
                    if k in files:
                        fd, tmps[k] = tempfile.mkstemp(suffix='.pdf'); os.close(fd)
                        with open(tmps[k], 'wb') as fh:
                            fh.write(files[k][1])
                try:
                    reg = register.read(tmps['cr']) if 'cr' in tmps else {}
                    comp = {'name_ar': reg.get('name_ar') or '', 'cr': reg.get('cr_number') or ''}
                    p, info = memory.find_template(comp) if 'cr' in tmps else (None, None)
                    if info:                                   # the company's own approved report
                        return self._send(200, {'match': dict(info, key='T:' + info['key']), 'company': comp})
                    near = library.closest(tmps.get('pdf'), reg, os.path.join(CONFIG_DIR, 'template.docx'))
                finally:
                    for t in tmps.values():
                        try:
                            os.remove(t)
                        except OSError:
                            pass
                if not near or near['id'] == 'B:':
                    return self._send(200, {'match': None, 'company': comp, 'near': near})
                return self._send(200, {'match': {'key': near['id'], 'name_ar': near['name'], 'year': near['year'], 'near': True,
                                                  'score': near['score'], 'same': near['same'], 'miss': near['miss']}, 'company': comp})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'match': None, 'error': str(ex)})
        if u.path == '/paste':
            q2 = self._json()
            j = JOBS.get(q2.get('job', ''))
            if not j or not j.paste:
                return self._send(200, {'ok': False, 'msg': 'مفيش رسالة مستنية رد دلوقتي.'})
            pid = q2.get('id', '')
            part = next((x for x in j.paste['parts'] if x['id'] == pid), None)
            if not part:
                return self._send(200, {'ok': False, 'msg': 'رسالة مش معروفة.'})
            ok, msg = accept_reply(j, part, q2.get('text', ''))
            return self._send(200, {'ok': ok, 'msg': msg})
        if u.path == '/rerun':
            # same files as an earlier report (the copies kept in its folder): saved Claude replies are reused
            try:
                d = review_dir(self._json().get('f', ''))
                if not d:
                    return self._send(200, {'ok': False, 'error': 'الفولدر مش موجود.'})
                r = rv_load(d)
                files = {}
                for k in ('pdf', 'cr'):
                    p = os.path.join(d, os.path.basename(r.get(k) or ''))
                    if not r.get(k) or not os.path.isfile(p):
                        return self._send(200, {'ok': False, 'error': 'نسخة %s مش موجودة في فولدر التقرير.' % ('الـPDF' if k == 'pdf' else 'السجل')})
                    files[k] = (r[k], open(p, 'rb').read())
                xls = [f for f in os.listdir(d) if f.lower().endswith(('.xlsx', '.xlsm', '.xls')) and not f.startswith('~$')]
                if not xls:
                    return self._send(200, {'ok': False, 'error': 'نسخة الإكسيل مش موجودة في فولدر التقرير.'})
                files['xl'] = (xls[0], open(os.path.join(d, xls[0]), 'rb').read())
                c = load_cfg()
                prov = c.get('provider') or 'manual'
                fields = {'provider': prov, 'key': (c.get('keys') or {}).get(prov, ''), 'model': (c.get('models') or {}).get(prov, ''),
                          'batch': '1' if c.get('batch') else '', 'effort': c.get('effort', 'low')}
                try:
                    fields.update(json.load(open(os.path.join(d, '.targama', 'lib.json'), encoding='utf-8')))
                except (OSError, ValueError):
                    pass
                if prov != 'manual' and not fields['key']:
                    return self._send(200, {'ok': False, 'error': 'اكتب مفتاح API الأول.'})
                jid = time.strftime('job%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:6]
                job = Job(jid); JOBS[jid] = job
                job.say('إعادة تشغيل نفس الملفات (ردود Claude المحفوظة بتتستخدم من غير رسايل جديدة).')
                threading.Thread(target=worker, args=(job, fields, files), daemon=True).start()
                return self._send(200, {'ok': True, 'job': jid})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': 'تعذّر إعادة التشغيل: %s' % ex})
        if u.path == '/run':
            try:
                fields, files = parse_multipart(self)
                for k, nm in (('pdf', 'PDF التقرير'), ('cr', 'السجل التجاري'), ('xl', 'الإكسيل')):
                    if k not in files:
                        return self._send(200, {'ok': False, 'error': 'اختار ملف ' + nm})
                manual = fields.get('provider') == 'manual'
                if not manual and not fields.get('key', '').strip():
                    return self._send(200, {'ok': False, 'error': 'اكتب مفتاح API'})
                remember(fields.get('provider', 'claude'), fields.get('key', ''), fields.get('model', ''),
                         batch=bool(fields.get('batch')), effort=fields.get('effort', 'low'))
                jid = time.strftime('job%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:6]
                job = Job(jid); JOBS[jid] = job
                job.say('بدأ التحديث.' + ('' if manual else ' الخطوة الأطول هي الترجمة (حوالي 10 إلى 30 دقيقة حسب حجم التقرير).'))
                threading.Thread(target=worker, args=(job, fields, files), daemon=True).start()
                return self._send(200, {'ok': True, 'job': jid})
            except Exception as ex:
                err(traceback.format_exc())
                return self._send(200, {'ok': False, 'error': 'تعذّر بدء التحديث: %s' % ex})
        return self._send(404, {'error': 'not found'})


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def answers(port):
    try:
        socket.create_connection(('127.0.0.1', port), .4).close(); return True
    except OSError:
        return False


def same_port():
    """نسخة ٦٠: close the idle old copy, then take its address, so pages already open keep working after the program is
    closed and opened again -> (port or None, result of close_old_instances)"""
    try:
        import housekeep
        last = [int(x.get('port') or 0) for x in housekeep._load()]
        closed = housekeep.close_old_instances(err)
        busy = {int(x.get('port') or 0) for x in closed[1]}
        for p in reversed(last):
            if p and p not in busy:
                for _ in range(12):
                    if not answers(p):
                        return p, closed
                    time.sleep(.25)
        return None, closed
    except Exception:
        err(traceback.format_exc()); return None, (False, [])


def housekeeping(port, closed=None):
    try:
        import housekeep
        busy, keep = closed or housekeep.close_old_instances(err)
        if not busy:
            housekeep.close_background_word(err)
            housekeep.delete_tmp(out_root(), err)
        housekeep.clean_work(WORK)
        threading.Thread(target=backup_daily, daemon=True).start()
        housekeep.register(port, keep)
    except Exception:
        err(traceback.format_exc())


def serve(port=None, open_browser=True):
    closed = None
    if not port:
        port, closed = same_port()
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', port or free_port()), Handler)
    except OSError:
        srv = ThreadingHTTPServer(('127.0.0.1', free_port()), Handler)
    port = srv.server_address[1]
    threading.Thread(target=housekeeping, args=(port, closed), daemon=True).start()
    url = 'http://127.0.0.1:%d/' % port
    if open_browser:
        threading.Thread(target=lambda: (time.sleep(0.8), webbrowser.open(url)), daemon=True).start()
    print('برنامج الترجمة يعمل على', url)
    srv.serve_forever()


if __name__ == '__main__':
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else None, open_browser=False)
