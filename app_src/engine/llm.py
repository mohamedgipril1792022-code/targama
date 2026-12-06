# -*- coding: utf-8 -*-
"""Claude API client using only the standard library (streaming, retries). No extra packages needed."""
import json, re, ssl, time, urllib.request, urllib.error

URL = 'https://api.anthropic.com/v1/messages'
BATCH_URL = 'https://api.anthropic.com/v1/messages/batches'
OPENAI = 'https://api.openai.com/v1'
EFFORTS = ('low', 'medium', 'high')
STOPPED = 'اتوقف بطلبك.'


def _sleep(sec, stop):
    for _ in range(int(sec)):
        if stop():
            raise ApiError(STOPPED, fatal=True)
        time.sleep(1)


class ApiError(Exception):
    def __init__(self, msg, status=None, fatal=False):
        super().__init__(msg); self.status = status; self.fatal = fatal


def parse_json(txt):
    txt = (txt or '').strip()
    m = re.search(r'```(?:json)?\s*(.*?)```', txt, flags=re.S)
    if m:
        txt = m.group(1).strip()
    a, b = txt.find('{'), txt.rfind('}')
    if a < 0 or b < a:
        raise json.JSONDecodeError('no json', txt, 0)
    return json.loads(txt[a:b + 1])


def _ctx():
    try:
        import netctx                                # Windows store + bundled root certificates
        return netctx.ctx()
    except Exception:
        try:
            return ssl.create_default_context()
        except Exception:
            return None


ERR_AR = {
    401: 'مفتاح API غير صحيح. انسخه تاني من platform.claude.com/settings/keys.',
    403: 'المفتاح مالوش صلاحية على النموذج ده.',
    404: 'اسم النموذج غير موجود. اختار نموذج تاني من القائمة.',
    400: 'الطلب مرفوض. غالباً الرصيد خلص أو الملف كبير جداً.',
    413: 'الملف كبير جداً على النموذج.',
    429: 'وصلت لحد الاستخدام مؤقتاً.',
    529: 'خوادم Claude مشغولة.',
}


class LLM:
    supports_batch = True

    def __init__(self, key, model, log=print, stop=None, effort=None):
        self.key, self.model, self.log = key.strip(), model.strip(), log
        self.stop = stop or (lambda: False)
        self.effort = effort if effort in EFFORTS else None
        self.usage = {'in': 0, 'out': 0, 'cache_read': 0, 'cache_write': 0, 'batch_in': 0, 'batch_out': 0}

    def _hdr(self):
        return {'x-api-key': self.key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'}

    def _http(self, method, url, body=None, raw=False):
        """plain (non-streaming) request; returns parsed JSON (or bytes when raw)"""
        data = json.dumps(body).encode('utf-8') if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=self._hdr())
        try:
            with urllib.request.urlopen(req, timeout=600, context=_ctx()) as r:
                b = r.read()
        except urllib.error.HTTPError as e:
            raise self._err(e)
        except urllib.error.URLError as e:
            raise ApiError('مفيش اتصال بالإنترنت أو الاتصال اتقطع (%s).' % getattr(e, 'reason', e))
        return b if raw else json.loads(b.decode('utf-8'))

    def _err(self, e):
        try:
            detail = json.loads(e.read().decode('utf-8', 'replace')).get('error', {}).get('message', '')
        except Exception:
            detail = ''
        if e.code == 400 and 'credit' in detail.lower():
            return ApiError('الرصيد خلص. اشحن من platform.claude.com/settings/billing.', 400, True)
        msg = ERR_AR.get(e.code, 'خطأ من الخادم %s' % e.code)
        ex = ApiError(msg + (' (%s)' % detail[:160] if detail else ''), e.code, e.code in (400, 401, 403, 404, 413))
        ex.detail = detail
        return ex

    def _params(self, system, content, max_tokens):
        b = {'model': self.model, 'max_tokens': max_tokens, 'system': system,
             'messages': [{'role': 'user', 'content': content}]}
        if self.effort:
            b['output_config'] = {'effort': self.effort}
        return b

    def _effort_rejected(self, ex, body):
        """model doesn't accept the effort setting -> drop it once and go on"""
        d = (getattr(ex, 'detail', '') or str(ex)).lower()
        if ex.status == 400 and self.effort and ('effort' in d or 'output_config' in d or 'reasoning' in d):
            self.log('  النموذج ده مش بيقبل ضبط مستوى التفكير؛ هكمل من غيره.')
            self.effort = None
            body.pop('output_config', None); body.pop('reasoning_effort', None); body.pop('reasoning', None)
            return True
        return False

    def _stream(self, body):
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(URL, data=data, method='POST', headers=self._hdr())
        try:
            resp = urllib.request.urlopen(req, timeout=600, context=_ctx())
        except urllib.error.HTTPError as e:
            raise self._err(e)
        except urllib.error.URLError as e:
            raise ApiError('مفيش اتصال بالإنترنت أو الاتصال اتقطع (%s).' % getattr(e, 'reason', e))
        text, stop_reason = [], None
        with resp:
            for raw in resp:
                if self.stop():
                    raise ApiError('اتوقف بطلبك.', fatal=True)
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'):
                    continue
                try:
                    ev = json.loads(line[5:].strip())
                except ValueError:
                    continue
                t = ev.get('type')
                if t == 'content_block_delta' and ev.get('delta', {}).get('type') == 'text_delta':
                    text.append(ev['delta'].get('text', ''))
                elif t == 'message_start':
                    u = ev.get('message', {}).get('usage', {}) or {}
                    self.usage['in'] += u.get('input_tokens', 0) or 0
                    self.usage['cache_read'] += u.get('cache_read_input_tokens', 0) or 0
                    self.usage['cache_write'] += u.get('cache_creation_input_tokens', 0) or 0
                elif t == 'message_delta':
                    self.usage['out'] += (ev.get('usage') or {}).get('output_tokens', 0) or 0
                    stop_reason = (ev.get('delta') or {}).get('stop_reason') or stop_reason
                elif t == 'error':
                    er = ev.get('error', {})
                    raise ApiError('خطأ من الخادم: %s' % er.get('message', ''), 529 if er.get('type') == 'overloaded_error' else None)
        return ''.join(text), stop_reason

    def ask(self, system, content, max_tokens=24000):
        body = self._params(system, content, max_tokens)
        body['stream'] = True
        last = None
        for attempt in range(5):
            if self.stop():
                raise ApiError('اتوقف بطلبك.', fatal=True)
            try:
                txt, why = self._stream(body)
                if why == 'max_tokens':
                    self.log('  الرد طويل واتقطع، هطلب تاني بحد أكبر...')
                    body['max_tokens'] = min(64000, body['max_tokens'] * 2)
                    continue
                return parse_json(txt)
            except json.JSONDecodeError as ex:
                last = ex; self.log('  رد غير صالح، إعادة المحاولة...')
            except ApiError as ex:
                if self._effort_rejected(ex, body):
                    continue
                if ex.fatal:
                    raise
                last = ex
                wait = 20 * (attempt + 1) if ex.status in (429, 529) else 5 * (attempt + 1)
                self.log('  %s إعادة المحاولة بعد %d ثانية...' % (ex, wait))
                for _ in range(wait):
                    if self.stop():
                        raise ApiError('اتوقف بطلبك.', fatal=True)
                    time.sleep(1)
        raise ApiError('فشل الاتصال بالنموذج بعد عدة محاولات: %s' % last)

    # ---------- batch mode (50% cheaper, results come later) ----------
    def _batch_submit(self, reqs):
        r = self._http('POST', BATCH_URL, {'requests': [
            {'custom_id': cid, 'params': self._params(sy, co, mt)} for cid, sy, co, mt in reqs]})
        return r['id']

    def _batch_poll(self, bid):
        """-> (finished?, done_count, total, results_url)"""
        r = self._http('GET', BATCH_URL + '/' + bid)
        c = r.get('request_counts') or {}
        tot = sum(c.get(k, 0) or 0 for k in ('processing', 'succeeded', 'errored', 'canceled', 'expired'))
        return r.get('processing_status') == 'ended', tot - (c.get('processing', 0) or 0), tot, r.get('results_url')

    def _batch_results(self, bid, url):
        out = {}
        raw = self._http('GET', url or (BATCH_URL + '/' + bid + '/results'), raw=True)
        for line in raw.decode('utf-8', 'replace').splitlines():
            if not line.strip():
                continue
            try:
                j = json.loads(line)
            except ValueError:
                continue
            res = j.get('result') or {}
            if res.get('type') != 'succeeded':
                out[j.get('custom_id')] = None
                continue
            m = res.get('message') or {}
            u = m.get('usage') or {}
            self.usage['batch_in'] += (u.get('input_tokens') or 0)
            self.usage['batch_out'] += (u.get('output_tokens') or 0)
            self.usage['cache_read'] += (u.get('cache_read_input_tokens') or 0)
            self.usage['cache_write'] += (u.get('cache_creation_input_tokens') or 0)
            txt = ''.join(b.get('text', '') for b in m.get('content') or [] if b.get('type') == 'text')
            out[j.get('custom_id')] = None if m.get('stop_reason') == 'max_tokens' else txt
        return out

    def _batch_cancel(self, bid):
        try:
            self._http('POST', BATCH_URL + '/' + bid + '/cancel', {})
        except Exception:
            pass

    def batch(self, reqs, state=None, progress=None, poll_every=30):
        """reqs: [(custom_id, system, content, max_tokens)] -> {custom_id: parsed json}.
        state: dict with optional 'batch_id' + save() callable, so a restart can pick up the same batch.
        Anything that failed in the batch is redone one by one at the normal price."""
        state = state if state is not None else {}
        save = state.get('save') or (lambda: None)
        bid = state.get('batch_id')
        if bid:
            self.log('لقيت دفعة سابقة لنفس الملفات (%s)، هكمل منها...' % bid)
        else:
            self.log('إرسال %d طلب كدفعة واحدة (أرخص 50%%)...' % len(reqs))
            for attempt in range(4):
                try:
                    bid = self._batch_submit(reqs); break
                except ApiError as ex:
                    if ex.status == 400 and self.effort and self._effort_rejected(ex, {}):
                        continue
                    if ex.fatal or attempt == 3:
                        raise
                    self.log('  %s إعادة المحاولة...' % ex); _sleep(10 * (attempt + 1), self.stop)
            state['batch_id'] = bid; save()
            self.log('الدفعة اتبعتت (%s). النتيجة بتاخد من دقايق لحد ساعة غالباً (أقصى حد ٢٤ ساعة). '
                     'لو قفلت البرنامج، شغّل نفس الملفات تاني وهيكمل من نفس الدفعة من غير ما يدفع تاني.' % bid)
        t0, last_msg, errs = time.time(), 0, 0
        while True:
            try:
                ended, done, tot, url = self._batch_poll(bid); errs = 0
            except ApiError as ex:
                if ex.status == 404:
                    state.pop('batch_id', None); save()
                    raise ApiError('الدفعة مش موجودة عند المزوّد (يمكن انتهت صلاحيتها). شغّل تاني.', 404, True)
                if ex.fatal:
                    raise
                errs += 1
                if errs > 20:
                    raise
                self.log('  تعذّر متابعة الدفعة (%s)، هحاول تاني...' % ex); done, tot, ended = 0, 0, False
            if progress and tot:
                progress(done / tot)
            if ended:
                break
            if time.time() - last_msg > 120:
                last_msg = time.time()
                self.log('  في انتظار الدفعة... %d من %d خلصوا (%d دقيقة)' % (done, tot, (time.time() - t0) // 60))
            try:
                _sleep(poll_every, self.stop)
            except ApiError:
                self.log('إلغاء الدفعة عند المزوّد...')
                self._batch_cancel(bid); state.pop('batch_id', None); save()
                raise
        texts = self._batch_results(bid, url)
        out, redo = {}, []
        for cid, sy, co, mt in reqs:
            t = texts.get(cid)
            try:
                if t is None:
                    raise ValueError
                out[cid] = parse_json(t)
            except Exception:
                redo.append((cid, sy, co, mt))
        if redo:
            self.log('  %d طلب ما نجحش في الدفعة، هعيدهم عادي...' % len(redo))
            for cid, sy, co, mt in redo:
                out[cid] = self.ask(sy, co, mt)
        return out

    def test(self):
        """cheap call to check the key and model"""
        body = {'model': self.model, 'max_tokens': 5, 'stream': True, 'messages': [{'role': 'user', 'content': 'قل: تمام'}]}
        self._stream(body)
        return True


# ---------------- other providers (OpenAI-style chat API) ----------------
PROVIDERS = {
    'claude': {'name': 'Claude (Anthropic)', 'keys_url': 'platform.claude.com/settings/keys',
               'models': ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5']},
    'gemini': {'name': 'Gemini (Google)', 'keys_url': 'aistudio.google.com/apikey',
               'url': 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',
               'models': ['gemini-4-argon', 'gemini-4-hydrogen', 'gemini-3.8-flash'], 'json': True, 'max_key': 'max_tokens'},
    'openai': {'name': 'OpenAI (GPT)', 'keys_url': 'platform.openai.com/api-keys',
               'url': 'https://api.openai.com/v1/chat/completions',
               'models': ['gpt-6.2-astra', 'gpt-6.2-sol', 'gpt-6.1-terra'], 'json': True, 'max_key': 'max_completion_tokens'},
    'openrouter': {'name': 'OpenRouter (موديلات كتير بمفتاح واحد)', 'keys_url': 'openrouter.ai/keys',
                   'url': 'https://openrouter.ai/api/v1/chat/completions',
                   'models': [], 'json': False, 'max_key': 'max_tokens'},
}

ERR_GEN = {
    401: 'المفتاح غير صحيح.', 403: 'المفتاح مالوش صلاحية على النموذج ده، أو الحساب محتاج تفعيل الدفع.',
    404: 'اسم النموذج غير موجود عند المزوّد ده.', 400: 'الطلب مرفوض (غالباً اسم النموذج أو الرصيد).',
    402: 'الرصيد خلص.', 413: 'الملف كبير جداً على النموذج.', 429: 'وصلت لحد الاستخدام مؤقتاً (أو الحد المجاني خلص).',
    500: 'خطأ عند المزوّد.', 503: 'المزوّد مشغول.',
}


def _flatten(blocks):
    if isinstance(blocks, str):
        return blocks
    parts = []
    for b in blocks:
        if b.get('type') == 'text':
            parts.append(b['text'])
        else:
            raise ApiError('التقرير أو السجل PDF متصوَّر (صور). النوع ده محتاج اختيار Claude كمزوّد.', fatal=True)
    return '\n\n'.join(parts)


class ChatLLM(LLM):
    def __init__(self, provider, key, model, log=print, stop=None, effort=None):
        super().__init__(key, model, log, stop, effort)
        self.prov = provider
        self.p = PROVIDERS[provider]
        self.supports_batch = provider == 'openai'

    def _hdr(self):
        return {'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json'}

    def _err(self, e):
        try:
            j = json.loads(e.read().decode('utf-8', 'replace'))
            j = j[0] if isinstance(j, list) and j else j
            detail = (j.get('error') or {}).get('message', '') if isinstance(j, dict) else ''
        except Exception:
            detail = ''
        ex = ApiError(ERR_GEN.get(e.code, 'خطأ من المزوّد %s' % e.code) + (' (%s)' % detail[:160] if detail else ''),
                      e.code, e.code in (400, 401, 402, 403, 404, 413))
        ex.detail = detail
        return ex

    def _post(self, body):
        data = json.dumps(body).encode('utf-8')
        hdr = {'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json'}
        if 'openrouter' in self.p['url']:
            hdr['X-Title'] = 'Targama'
        req = urllib.request.Request(self.p['url'], data=data, method='POST', headers=hdr)
        try:
            return urllib.request.urlopen(req, timeout=600, context=_ctx())
        except urllib.error.HTTPError as e:
            raise self._err(e)
        except urllib.error.URLError as e:
            raise ApiError('مفيش اتصال بالإنترنت أو الاتصال اتقطع (%s).' % getattr(e, 'reason', e))

    def _stream_chat(self, body):
        resp = self._post(body)
        text, why = [], None
        with resp:
            for raw in resp:
                if self.stop():
                    raise ApiError('اتوقف بطلبك.', fatal=True)
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'):
                    continue
                payload = line[5:].strip()
                if payload == '[DONE]':
                    break
                try:
                    ev = json.loads(payload)
                except ValueError:
                    continue
                if ev.get('error'):
                    raise ApiError('خطأ من المزوّد: %s' % (ev['error'].get('message', '') if isinstance(ev['error'], dict) else ev['error']))
                for ch in ev.get('choices') or []:
                    c = (ch.get('delta') or {}).get('content')
                    if c:
                        text.append(c)
                    why = ch.get('finish_reason') or why
                u = ev.get('usage') or {}
                if u:
                    self.usage['in'] = self.usage.get('in', 0) + (u.get('prompt_tokens') or 0)
                    self.usage['out'] = self.usage.get('out', 0) + (u.get('completion_tokens') or 0)
                    det = u.get('prompt_tokens_details') or {}
                    self.usage['cache_read'] = self.usage.get('cache_read', 0) + (det.get('cached_tokens') or 0)
        return ''.join(text), why

    def _body(self, system, content, max_tokens, stream=True):
        sys_txt = _flatten(system)
        body = {'model': self.model,
                'messages': [{'role': 'system', 'content': sys_txt + '\n\nأخرج JSON فقط.'},
                             {'role': 'user', 'content': _flatten(content)}]}
        if stream:
            body.update({'stream': True, 'stream_options': {'include_usage': True}})
        body[self.p['max_key']] = max_tokens
        if self.p.get('json'):
            body['response_format'] = {'type': 'json_object'}
        if self.effort:
            if self.prov == 'openrouter':
                body['reasoning'] = {'effort': self.effort}
            else:
                body['reasoning_effort'] = self.effort
        return body

    # ---------- OpenAI batch: upload a JSONL file, then /v1/batches ----------
    def _batch_submit(self, reqs):
        lines = '\n'.join(json.dumps({'custom_id': cid, 'method': 'POST', 'url': '/v1/chat/completions',
                                      'body': self._body(sy, co, mt, stream=False)}, ensure_ascii=False)
                          for cid, sy, co, mt in reqs).encode('utf-8')
        bd = 'targama%d' % int(time.time() * 1000)
        data = (('--%s\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
                 '--%s\r\nContent-Disposition: form-data; name="file"; filename="batch.jsonl"\r\n'
                 'Content-Type: application/jsonl\r\n\r\n') % (bd, bd)).encode() + lines + ('\r\n--%s--\r\n' % bd).encode()
        req = urllib.request.Request(OPENAI + '/files', data=data, method='POST', headers={
            'Authorization': 'Bearer ' + self.key, 'Content-Type': 'multipart/form-data; boundary=' + bd})
        try:
            with urllib.request.urlopen(req, timeout=600, context=_ctx()) as r:
                fid = json.loads(r.read().decode('utf-8'))['id']
        except urllib.error.HTTPError as e:
            raise self._err(e)
        except urllib.error.URLError as e:
            raise ApiError('مفيش اتصال بالإنترنت أو الاتصال اتقطع (%s).' % getattr(e, 'reason', e))
        r = self._http('POST', OPENAI + '/batches',
                       {'input_file_id': fid, 'endpoint': '/v1/chat/completions', 'completion_window': '24h'})
        return r['id']

    def _batch_poll(self, bid):
        r = self._http('GET', OPENAI + '/batches/' + bid)
        c = r.get('request_counts') or {}
        st = r.get('status')
        if st == 'failed':
            er = ((r.get('errors') or {}).get('data') or [{}])[0].get('message', '')
            raise ApiError('الدفعة اترفضت عند OpenAI: %s' % er, 400, True)
        ended = st in ('completed', 'expired', 'cancelled')
        self._out_files = (r.get('output_file_id'), r.get('error_file_id'))
        return ended, (c.get('completed', 0) or 0) + (c.get('failed', 0) or 0), c.get('total', 0) or 0, None

    def _batch_results(self, bid, url):
        out = {}
        fid = (getattr(self, '_out_files', None) or (None,))[0]
        if not fid:
            return out
        raw = self._http('GET', OPENAI + '/files/%s/content' % fid, raw=True)
        for line in raw.decode('utf-8', 'replace').splitlines():
            try:
                j = json.loads(line)
            except ValueError:
                continue
            resp = j.get('response') or {}
            body = resp.get('body') or {}
            if resp.get('status_code') != 200 or not body.get('choices'):
                out[j.get('custom_id')] = None
                continue
            u = body.get('usage') or {}
            self.usage['batch_in'] += u.get('prompt_tokens') or 0
            self.usage['batch_out'] += u.get('completion_tokens') or 0
            self.usage['cache_read'] += (u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0
            ch = body['choices'][0]
            out[j.get('custom_id')] = None if ch.get('finish_reason') == 'length' else (ch.get('message') or {}).get('content')
        return out

    def _batch_cancel(self, bid):
        try:
            self._http('POST', OPENAI + '/batches/%s/cancel' % bid, {})
        except Exception:
            pass

    def ask(self, system, content, max_tokens=24000):
        body = self._body(system, content, max_tokens)
        last = None
        for attempt in range(5):
            if self.stop():
                raise ApiError('اتوقف بطلبك.', fatal=True)
            try:
                txt, why = self._stream_chat(body)
                if why == 'length':
                    self.log('  الرد طويل واتقطع، هطلب تاني بحد أكبر...')
                    body[self.p['max_key']] = min(64000, body[self.p['max_key']] * 2)
                    continue
                return parse_json(txt)
            except json.JSONDecodeError as ex:
                last = ex; self.log('  رد غير صالح، إعادة المحاولة...')
            except ApiError as ex:
                if self._effort_rejected(ex, body):
                    continue
                if ex.fatal:
                    raise
                last = ex
                wait = 20 * (attempt + 1) if ex.status in (429, 503) else 5 * (attempt + 1)
                self.log('  %s إعادة المحاولة بعد %d ثانية...' % (ex, wait))
                for _ in range(wait):
                    if self.stop():
                        raise ApiError('اتوقف بطلبك.', fatal=True)
                    time.sleep(1)
        raise ApiError('فشل الاتصال بالنموذج بعد عدة محاولات: %s' % last)

    def test(self):
        body = {'model': self.model, 'stream': True, 'messages': [{'role': 'user', 'content': 'قل: تمام'}]}
        body[self.p['max_key']] = 20
        self._stream_chat(body)
        return True


def make(provider, key, model, log=print, stop=None, effort=None):
    provider = provider if provider in PROVIDERS else 'claude'
    if not (model or '').strip():
        ms = PROVIDERS[provider]['models']
        if not ms:
            raise ApiError('اكتب اسم النموذج (مثلاً من صفحة الموديلات في OpenRouter).', fatal=True)
        model = ms[0]
    if not (key or '').strip():
        raise ApiError('اكتب مفتاح API.', fatal=True)
    if provider == 'claude':
        return LLM(key, model, log, stop, effort)
    return ChatLLM(provider, key, model, log, stop, effort)
