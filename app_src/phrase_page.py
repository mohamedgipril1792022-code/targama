# -*- coding: utf-8 -*-
# نسخة ٥٥: صفحة «صياغاتي المعتمدة» زي صفحة القاموس: تشوف كل صياغة وتعدّلها أو تمسحها
PHRASES = r"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>صياغاتي المعتمدة — برنامج الترجمة</title>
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
</style>
<style>.ph{border-top:1px solid var(--bd);padding:.6em 0}.ph:first-child{border-top:0}.tx{white-space:pre-wrap;font:20px/1.7 "Sakkal Majalla","Traditional Arabic",serif}
textarea{font:20px/1.7 "Sakkal Majalla","Traditional Arabic",serif;width:100%;padding:6px 8px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--fg);direction:rtl}
.acts{display:flex;gap:8px;align-items:center;margin-top:.3em}.acts button{padding:4px 12px}</style>
</head><body><main>
<h1>صياغاتي المعتمدة <span id="n" class="s"></span></h1>
<p class="s">لما فقرة في التقرير تكون نفس صياغة من دول تقريباً حرف بحرف، الصياغة بتتحط مكانها لوحدها والأرقام والتواريخ بتفضل بتاعة التقرير. ولو قريبة بس، بتطلعلك في المراجعة تختار تحطها ولا لأ.
لو صياغة مش مناسبة (مثلاً فيها «عن الفترة» وانت عايز «عن السنة»)، عدّلها أو امسحها من هنا.</p>
<div class="card"><div class="row"><input id="q" placeholder="دوّر في صياغاتك..." style="flex:1;min-width:200px"><span id="st"></span></div></div>
<div class="card" id="list"></div>
<div class="card"><label><b>ضيف صياغة</b></label>
<textarea id="add" rows="4" placeholder="الصق الصياغة هنا. لو أكتر من واحدة، سيب سطر فاضي بينهم." style="margin-top:6px"></textarea>
<div class="row" style="margin-top:6px"><button class="main" id="addb">حفظ</button></div></div>
</main><script>
const $=id=>document.getElementById(id);let P=[];
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const st=(t,ms)=>{$('st').textContent=t;if(ms)setTimeout(()=>{if($('st').textContent===t)$('st').textContent=''},ms)};
async function load(){try{P=(await (await fetch('/phrases')).json()).items}catch(e){P=[];st('✗ الاتصال بالبرنامج اتقطع')}draw()}
function draw(){const q=$('q').value.trim();$('n').textContent='('+P.length+')';
  const L=P.filter(x=>!q||x.ar.includes(q)).slice().reverse();
  $('list').innerHTML=L.length?L.map(x=>'<div class="ph" data-id="'+esc(x.id)+'"><div class="tx">'+esc(x.ar)+'</div><div class="acts"><button data-a="e">تعديل</button><button class="del" data-a="d">✕ مسح</button><small class="s" style="margin:0">'+esc(x.date||'')+'</small></div></div>').join(''):'<p class="s">'+(q?'مفيش صياغة فيها «'+esc(q)+'».':'لسه مفيش صياغات.')+'</p>';
  $('list').querySelectorAll('[data-a]').forEach(b=>b.onclick=async()=>{const box=b.closest('[data-id]'),id=box.dataset.id,x=P.find(y=>y.id===id);
    if(b.dataset.a==='d'){if(!confirm('أمسح الصياغة دي؟\n\n'+x.ar))return;await send(id,'');return}
    if(b.textContent==='حفظ'){await send(id,box.querySelector('textarea').value);return}
    box.querySelector('.tx').outerHTML='<textarea rows="4">'+esc(x.ar)+'</textarea>';b.textContent='حفظ';
    const c=document.createElement('button');c.textContent='إلغاء';c.onclick=draw;b.after(c);box.querySelector('textarea').focus()})}
async function send(id,text){let r;try{r=await (await fetch('/phrases/edit',{method:'POST',body:JSON.stringify({id,text})})).json()}catch(e){r={ok:false}}
  st(r.ok?(text.trim()?'✓ اتعدّلت':'✓ اتمسحت'):'✗ ما اتحفظش، جرّب تاني',4000);await load()}
$('q').oninput=draw;
$('addb').onclick=async()=>{const t=$('add').value;if(!t.trim())return;let r;try{r=await (await fetch('/phrases/add',{method:'POST',body:JSON.stringify({text:t})})).json()}catch(e){r={ok:false}}
  if(r.ok){$('add').value='';st('✓ اتحفظ '+r.added+' صياغة'+(r.added?'':' (كانت محفوظة قبل كده أو أقصر من ٣ كلمات)'),6000)}else st('✗ ما اتحفظش، جرّب تاني',6000);load()};
const q0=new URLSearchParams(location.search).get('q');if(q0)$('q').value=q0;
load();
window.addEventListener('focus',load);
</script></body></html>"""
