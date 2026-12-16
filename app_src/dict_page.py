# -*- coding: utf-8 -*-
DICT = r"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>القاموس — برنامج الترجمة</title>
<style>
:root{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a63;--card:#fff;--bd:#dcd9cf;--ac:#2f5d50;--acf:#fff;--y:#fff2a8;--er:#a33}
@media (prefers-color-scheme:dark){:root{--bg:#17181a;--fg:#ecebe6;--mut:#a09f97;--card:#222427;--bd:#3a3d41;--ac:#7fc0aa;--acf:#10201a;--y:#5a4d10;--er:#f08a8a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 "Segoe UI",Tahoma,sans-serif}
main{max-width:1100px;margin:0 auto;padding:20px 16px 60px}h1{font-size:1.4rem;margin:0 0 4px}.s{color:var(--mut);margin:.2em 0 1em}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px 14px;margin:10px 0}
input{font:inherit;width:100%;padding:6px 8px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--fg)}
input.en{direction:ltr;text-align:left}
table{width:100%;border-collapse:collapse}th{font-size:.85rem;color:var(--mut);text-align:right;padding:4px}td{padding:3px 4px;vertical-align:top}
td.x{width:44px}button{font:inherit;font-weight:600;border-radius:9px;padding:8px 14px;cursor:pointer;border:1px solid var(--ac);background:transparent;color:var(--ac)}
button.main{background:var(--ac);color:var(--acf)}button.del{border-color:var(--er);color:var(--er);padding:5px 9px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}#st{color:var(--ac);font-size:.9rem}
mark{background:var(--y);color:inherit}#tout{margin-top:8px;font-size:1.05rem}
</style></head><body><main>
<h1>القاموس</h1>
<p class="s">كل كلمة هنا بتتصلح أوتوماتيك في كل تقرير بعد الترجمة، وبتتظلل أصفر. ولو ضفت كلمة بعد ما التقرير اتعمل، بتتصلح فيه لوحدها أول ما تفتح مراجعته (وملف الورد مقفول). ى وي زي بعض هنا. اكتب الكلمة من غير «ال» والبرنامج يظبط الأصول وبالأصول وللأصول ووأصول لوحده.
عمود الإنجليزي بيتبعت للنموذج عشان يترجم بالكلمة الصح من الأول. الاستثناءات: عبارات الكلمة ماتتغيرش فيها، افصل بينها بفاصلة.</p>
<div class="card"><div class="row"><input id="q" placeholder="بحث..." style="flex:1;min-width:200px"><button class="main" id="add">+ إضافة كلمة</button><span id="st"></span></div></div>
<div class="card"><table><thead><tr><th>الغلط</th><th>الصح</th><th>الإنجليزي (اختياري)</th><th>استثناءات (اختياري)</th><th></th></tr></thead><tbody id="tb"></tbody></table></div>
<div class="card"><label><b>جرّب القاموس على جملة</b></label><div class="row" style="margin-top:6px"><input id="tin" placeholder="مثلاً: إجمالي الأصول والالتزامات المتداولة" style="flex:1;min-width:240px"><button id="tbtn">جرّب</button></div><div id="tout"></div></div>
<div class="card"><label><b>صياغاتك المحفوظة</b> <span id="mcount" class="s"></span></label>
<p class="s" style="margin:.3em 0">فقرات عدّلتها قبل التسليم النهائي. لما البرنامج يكتب نفس الفقرة تاني، بيحط صياغتك (بالأرقام الجديدة) ويعلّمها أصفر.</p>
<div id="mlist"></div><div class="row" style="margin-top:6px"><button class="del" id="mall" hidden>مسح كل الصياغات</button></div></div>
<div class="card"><label><b>ذاكرة الترجمة</b> <span id="tmcount" class="s"></span></label>
<p class="s" style="margin:.3em 0">فقرات إنجليزي اتترجمت واتسلّمت قبل كده. لو نفس الفقرة رجعت <b>حرفياً</b> في تقرير جديد، ترجمتها بتتاخد من هنا ومش بتتبعت لـClaude. أي اختلاف ولو كلمة أو رقم، الفقرة بتتبعت عادي.
بتتملا لوحدها لما تدوس «تسليم نهائي» أو «علّمه من المعتمدة».</p>
<div class="row" style="margin-top:6px"><button class="del" id="tmclr" hidden>مسح ذاكرة الترجمة</button></div></div>
</main><script>
const $=id=>document.getElementById(id);let E=[],T=null;
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){E=(await (await fetch('/dict')).json()).entries;draw()}
function draw(){const q=$('q').value.trim();$('tb').innerHTML='';
  E.forEach((e,i)=>{if(q&&![e.wrong,e.right,e.en,(e.except||[]).join('،')].join(' ').includes(q))return;
    const tr=document.createElement('tr');
    tr.innerHTML='<td><input data-k="wrong" value="'+esc(e.wrong)+'"></td><td><input data-k="right" value="'+esc(e.right)+'"></td><td><input class="en" data-k="en" value="'+esc(e.en)+'"></td><td><input data-k="except" value="'+esc((e.except||[]).join('، '))+'"></td><td class="x"><button class="del" title="حذف">✕</button></td>';
    tr.querySelectorAll('input').forEach(inp=>inp.oninput=()=>{const k=inp.dataset.k;e[k]=k==='except'?inp.value.split(/[،,]/).map(x=>x.trim()).filter(Boolean):inp.value;later()});
    tr.querySelector('.del').onclick=()=>{if(confirm('أحذف «'+(e.wrong||e.en)+' ← '+e.right+'»؟')){E.splice(i,1);draw();save()}};
    $('tb').appendChild(tr)})}
function later(){$('st').textContent='...';clearTimeout(T);T=setTimeout(save,700)}
async function save(again){let r;try{r=await (await fetch('/dict',{method:'POST',body:JSON.stringify({entries:E})})).json()}catch(e){r={ok:false,error:'الاتصال بالبرنامج اتقطع'}}
  if(!r.ok&&!again){$('st').textContent='... بحاول أحفظ تاني';setTimeout(()=>save(true),1200);return}
  $('st').textContent=r.ok?'✓ اتحفظ ('+r.count+' كلمة)':'✗ ما اتحفظش: '+r.error}
$('add').onclick=()=>{E.unshift({wrong:'',right:'',en:'',except:[]});$('q').value='';draw();$('tb').querySelector('input').focus()};
$('q').oninput=draw;
$('tbtn').onclick=async()=>{const r=await (await fetch('/dict/test',{method:'POST',body:JSON.stringify({text:$('tin').value})})).json();
  $('tout').innerHTML=r.out===$('tin').value?'مفيش تغيير.':diff($('tin').value,r.out)};
function diff(a,b){const A=a.split(' '),B=b.split(' ');if(A.length!==B.length)return esc(b);return B.map((w,i)=>w!==A[i]?'<mark>'+esc(w)+'</mark>':esc(w)).join(' ')}
load();
async function mload(){const m=await (await fetch('/mem')).json();$('mcount').textContent='('+m.items.length+')';$('mall').hidden=!m.items.length;
  $('mlist').innerHTML=m.items.length?m.items.map((x,i)=>'<div style="border-top:1px solid var(--bd);padding:8px 0"><div class="s">كان: '+esc(x.before)+'</div><div>بقى: <b>'+esc(x.after)+'</b></div><div class="row" style="margin-top:4px"><small class="s">'+x.date+'</small><button class="del" data-k="'+i+'">مسح</button></div></div>').join(''):'<p class="s">لسه مفيش. هتتحفظ لوحدها لما تعدّل في الورد وتدوس «تسليم نهائي».</p>';
  $('mlist').querySelectorAll('[data-k]').forEach(b=>b.onclick=async()=>{await fetch('/mem/del',{method:'POST',body:JSON.stringify({key:m.items[+b.dataset.k].key})});mload()});}
$('mall').onclick=async()=>{if(!confirm('مسح كل الصياغات المحفوظة؟'))return;await fetch('/mem/del',{method:'POST',body:JSON.stringify({all:true})});mload()};
mload();
async function tmload(){const m=await (await fetch('/tm')).json();$('tmcount').textContent='('+m.count+' فقرة)';$('tmclr').hidden=!m.count}
$('tmclr').onclick=async()=>{if(!confirm('مسح كل ذاكرة الترجمة؟ الفقرات هتتبعت لـClaude تاني لحد ما تتملا من جديد.'))return;await fetch('/tm/clear',{method:'POST',body:'{}'});tmload()};
tmload();
</script></body></html>"""
