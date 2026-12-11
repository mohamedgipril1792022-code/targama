"""No-key mode: the user carries the questions to Claude's normal chat and pastes the answers back.

Round 1 = one message with the rules, the English report, the register and the outline question.
Round 2 = the section questions, split into a few messages sent in the SAME chat.
Answers are kept in the batch-state file, so each run picks up where the last paste left off."""
import json

from .llm import parse_json

PART_CHARS = 45000      # question text per round-2 message
PART_MAX = 8            # sections per round-2 message (keeps each reply short enough for the chat)


class NeedPaste(Exception):
    def __init__(self, parts, rnd):
        super().__init__('محتاج ردود Claude')
        self.parts, self.round = parts, rnd      # parts: [{'id','title','text','upload','expect'}]
        self.state_path = None


def _txt(blocks):
    out, upload = [], False
    for b in blocks:
        if b.get('type') == 'text':
            out.append(b['text'])
        elif b.get('type') == 'document':
            upload = True
            out.append('=== التقرير المدقق الإنجليزي: مرفوع كملف PDF مع الرسالة دي (اقرأه منه) ===')
    return '\n\n'.join(out), upload


HEAD1 = ('أنت هتساعدني في تحديث تقرير مدقق عربي على مراحل. الرسالة دي فيها القواعد والتقرير الإنجليزي والسجل التجاري وأول سؤال.'
         ' هبعتلك بعدها أسئلة تانية في نفس المحادثة. في كل رد: أخرج JSON فقط داخل ```json ... ``` من غير أي شرح.\n\n')
TAIL = '\n\nأخرج JSON فقط داخل ```json ... ```.'


class ManualLLM:
    supports_batch = True

    def __init__(self, log=print):
        self.log = log
        self.state = None
        self.usage = {}

    def _ans(self):
        return self.state.setdefault('answers', {})

    # round 1 (outline). Other one-off questions are skipped in this mode.
    def ask(self, system, content, max_tokens=0):
        q = content[-1].get('text', '')
        if 'قائمة أقسام القالب' not in q:
            return {'ops': [], 'flags': [], 'edits': {}}
        a = self._ans().get('outline')
        if a is not None:
            return parse_json(a)
        body, up = _txt(system + content)
        raise self._need([{'id': 'outline', 'title': 'الرسالة ١ — القواعد والتقرير ومطابقة الأقسام',
                          'text': HEAD1 + body + TAIL, 'upload': up}], 1)

    def _need(self, parts, rnd):
        ex = NeedPaste(parts, rnd)
        ex.state_path = (self.state or {}).get('path')
        return ex

    def parts(self, reqs):
        """fewer, bigger messages: a section whose paragraphs all come from the translation memory has a tiny
        reply, so it counts as a quarter of a section (نسخة ٤٢)"""
        groups, cur, size, w = [], [], 0, 0.0
        for r in reqs:
            q = r[2][-1].get('text', '')
            n = len(q)
            k = 0.25 if ('"known"' in q and '"text"' not in q and '"table"' not in q) else 1.0
            if cur and (size + n > PART_CHARS or w + k > PART_MAX):
                groups.append(cur); cur, size, w = [], 0, 0.0
            cur.append(r); size += n; w += k
        if cur:
            groups.append(cur)
        return groups

    def batch(self, reqs, state, progress=None):
        self.state = state
        groups = self.parts(reqs)
        ans, out, missing = self._ans(), {}, []
        for gi, g in enumerate(groups):
            pid = 'p%d' % (gi + 1)
            if pid in ans:
                try:
                    j = parse_json(ans[pid])
                except ValueError:
                    j = {}
                for cid, *_ in g:
                    v = j.get(cid)
                    if isinstance(v, dict):
                        out[cid] = v
                    elif v is not None:
                        self.log('  رد %s في %s مش بالصيغة المطلوبة؛ اتسجل كملاحظة.' % (cid, pid))
                continue
            n = len(groups)
            qs = '\n\n'.join('### الطلب %s\n%s' % (cid, co[-1]['text']) for cid, sy, co, mt in g)
            keys = ', '.join('"%s":{...}' % cid for cid, *_ in g)
            missing.append({'id': pid, 'title': 'الرسالة %d — الجزء %d من %d' % (gi + 2, gi + 1, n),
                            'text': ('كمّل في نفس المحادثة (القواعد والتقرير في الرسالة الأولى). الجزء %d من %d.\n'
                                     'جاوب على كل طلب تحت بنفس صيغة JSON المطلوبة فيه، وحط الإجابات كلها في كائن واحد مفاتيحه أرقام الطلبات:\n{%s}\n\n%s%s')
                                    % (gi + 1, n, keys, qs, TAIL), 'upload': False, 'expect': [r[0] for r in g]})
        if missing:
            raise self._need(missing, 2)
        if progress:
            progress(1.0)
        return out


def check_reply(text, part_id, expect=None):
    """-> (ok, message in Arabic). expect: list of custom_ids for round-2 parts."""
    try:
        j = parse_json(text)
    except ValueError:
        return False, 'الرد مش فيه JSON مفهوم. انسخ رد Claude كله (أو اطلب منه يعيده JSON بس).'
    if part_id == 'outline':
        if not isinstance(j.get('sections'), list):
            return False, 'الرد ناقص: مافيهوش "sections". اطلب من Claude يعيد الرد كامل.'
        return True, 'تمام (%d قسم).' % len(j['sections'])
    if expect:
        got = [k for k in expect if isinstance(j.get(k), dict)]
        miss = [k for k in expect if k not in got]
        if not got:
            return False, 'الرد مافيهوش إجابات الطلبات (%s). اتأكد إنك نسخت رد الرسالة دي.' % '، '.join(expect[:4])
        if miss:
            return True, 'اتقبل، بس ناقص: %s — هيتعلّموا ملاحظات تراجعها. أو اطلب من Claude يكمّلهم والصق الرد تاني.' % '، '.join(miss)
    return True, 'تمام.'
