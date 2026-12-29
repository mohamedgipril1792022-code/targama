# -*- coding: utf-8 -*-
"""Review screen: the changed Arabic item on one side, the matching English PDF page on the other."""
REVIEW = r"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>مراجعة — برنامج الترجمة</title>
<style>
:root{--bg:#f4f2ec;--fg:#1d1d1b;--mut:#6b6a63;--card:#fff;--bd:#dcd9cf;--ac:#2f5d50;--acf:#fff;--y:#fff2a8;--g:#bfe8c2;--r:#f6d5d5}
@media (prefers-color-scheme:dark){:root{--bg:#141517;--fg:#ecebe6;--mut:#a09f97;--card:#222427;--bd:#3a3d41;--ac:#7fc0aa;--acf:#10201a;--y:#5a4d10;--g:#1f4a2a;--r:#4a2222}}
*{box-sizing:border-box}html,body{height:100%;margin:0}body{background:var(--bg);color:var(--fg);font:15px/1.6 "Segoe UI",Tahoma,sans-serif;display:flex;flex-direction:column}
header{display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:8px 14px;border-bottom:1px solid var(--bd);background:var(--card)}
header h1{font-size:1.05rem;margin:0;flex:1;min-width:200px}.cnt{color:var(--mut);font-size:.9rem}
select,button{font:inherit}select{padding:5px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--fg)}
.bar{height:4px;background:var(--bd)}.bar i{display:block;height:100%;background:var(--ac);width:0;transition:width .3s}
main{flex:1;display:grid;grid-template-columns:minmax(340px,44%) 1fr;min-height:0}
#side{display:flex;flex-direction:column;min-height:0;border-left:1px solid var(--bd)}
#card{flex:1;overflow:auto;padding:16px 18px}
.meta{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
.badge{font-size:.8rem;padding:1px 9px;border-radius:20px;border:1px solid var(--bd)}
.b-new,.b-newtable{background:var(--g)}.b-edit,.b-table,.b-conflict{background:var(--y)}.b-flag{background:var(--card)}.b-deleted{background:var(--r)}
.sec{color:var(--mut);font-size:.9rem}
.ar{font-family:"Sakkal Majalla","Traditional Arabic","Segoe UI",sans-serif;font-size:21px;line-height:1.8;background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px 14px}
.ar table{border-collapse:collapse;width:100%;font-size:18px}.ar td{border:1px solid var(--bd);padding:2px 6px;vertical-align:top}
mark.y{background:var(--y);color:inherit}mark.g{background:var(--g);color:inherit}
details{margin-top:10px;color:var(--mut)}details .ar{color:var(--fg);font-size:18px}
.done-tag{color:var(--ac);font-weight:600}
#nav{display:flex;gap:8px;padding:10px 14px;border-top:1px solid var(--bd);background:var(--card);flex-wrap:wrap}
#nav button{flex:1;min-width:110px;padding:10px;border-radius:10px;border:1px solid var(--ac);background:transparent;color:var(--ac);font-weight:600;cursor:pointer}
#nav button.main{background:var(--ac);color:var(--acf)}
#pdfwrap{position:relative;min-height:0}#pdf{width:100%;height:100%;border:0;background:#888}
#nopage{position:absolute;inset:0;display:none;align-items:center;justify-content:center;text-align:center;padding:30px;color:var(--mut);background:var(--bg)}
.hint{font-size:.8rem;color:var(--mut);padding:0 14px 8px;background:var(--card)}
#copied{color:var(--ac);font-size:.85rem}
@media (max-width:900px){main{grid-template-columns:1fr;grid-template-rows:auto 60vh}}
</style></head><body>
<header><a href="/" style="text-decoration:none;color:inherit;font-size:1.4em;padding:0 6px" title="رجوع للصفحة الرئيسية">→</a><h1 id="ttl">مراجعة</h1><span class="cnt" id="cnt"></span>
<select id="flt"><option value="todo">اللي لسه ما اتراجعش</option><option value="all">كل البنود</option><option value="new">الجديد (أخضر)</option><option value="edit">المعدّل (أصفر)</option><option value="note">الملاحظات والفروق</option><option value="deleted">المحذوف</option><option value="auto">اللي اتغيّر تلقائي بس (قاموس وصياغات)</option></select>
<select id="ord" title="ترتيب البنود"><option value="doc">مراجعة الكل بترتيب التقرير</option><option value="imp">ترتيب حسب الأهم (اللي ما اتغيرش في الآخر)</option></select>
<a href="/phrasebook" target="_blank" style="padding:5px 10px;border:1px solid var(--bd);border-radius:8px;color:var(--fg);text-decoration:none" title="تشوف كل صياغاتك المعتمدة وتعدّل أو تمسح أي واحدة">صياغاتي المعتمدة</a>
<button id="chk" style="padding:5px 12px;border:1px solid var(--ac);border-radius:8px;background:transparent;color:var(--ac);font-weight:600;cursor:pointer" title="يدوّر على المشاكل في ملف الورد قبل التسليم، من غير ما يغيّر حاجة">افحص التقرير</button>
<button id="fin" style="padding:5px 12px;border:0;border-radius:8px;background:var(--ac);color:var(--acf);font-weight:600;cursor:pointer">تسليم نهائي</button>
<button id="openw" style="padding:5px 10px;border:1px solid var(--bd);border-radius:8px;background:transparent;color:var(--fg);cursor:pointer">فتح ملف الورد</button>
<button id="tadd" style="padding:5px 10px;border:1px solid var(--bd);border-radius:8px;background:transparent;color:var(--fg);cursor:pointer" title="يحط عناوين (تتمة) أول كل صفحة بيكمل فيها موضوع، زي ما البرنامج بيعمل">إضافة التتمة</button>
<button id="tdel" style="padding:5px 10px;border:1px solid var(--bd);border-radius:8px;background:transparent;color:var(--fg);cursor:pointer" title="يشيل كل عناوين (تتمة) من كل الصفحات">حذف التتمة</button>
<button id="tpg" style="padding:5px 10px;border:1px solid var(--bd);border-radius:8px;background:transparent;color:var(--fg);cursor:pointer" title="يحدّث أرقام الصفحات في الفهرس وفي سطر «الإيضاحات ... في الصفحات» تحت كل قائمة، بعد تعديلاتك">تحديث أرقام الصفحات</button>
<button id="thdr" style="padding:5px 10px;border:1px solid var(--bd);border-radius:8px;background:transparent;color:var(--fg);cursor:pointer" title="لو قائمتين أو أكتر بقوا بنفس الهيدر (فاصل سكشن اتمسح وانت بتعدّل): بيرجّع لكل قائمة هيدرها، ويرجّع حقول أرقام الصفحات اللي اتكتبت بإيدك">صلّح الهيدرز</button></header>
<div class="bar"><i id="pb"></i></div>
<main><section id="side"><div id="card"></div>
<div id="nav"><button id="prev">→ السابق</button><button id="ok" class="main">✓ تمام والتالي</button><button id="next">التالي ←</button><button id="copy">نسخ النص للبحث في Word</button><button id="adddict">أضف كلمة للقاموس</button><button id="addph" title="يحفظ البند (أو الجزء اللي حددته) كصياغة معتمدة بعد ما تعدّلها">احفظ كصياغة معتمدة</button></div>
<div class="hint">اختصارات: Enter = تمام والتالي · السهم الشمال = التالي · السهم اليمين = السابق · <span id="copied"></span></div></section>
<section id="pdfwrap"><iframe id="pdf" title="PDF"></iframe><div id="nopage">البند ده مالوش صفحة مقابلة في الـPDF.</div></section></main>
<script>
const $=id=>document.getElementById(id);const F=new URLSearchParams(location.search).get('f');
let D=null,LIST=[],POS=0,CUR_SRC=null,CUR_PAGE=null;
const KIND={new:'جديد',newtable:'جدول جديد',edit:'معدّل',table:'جدول معدّل',conflict:'فرق أرقام',flag:'ملاحظة',deleted:'محذوف'};
const RANK={conflict:0,flag:1,new:2,newtable:2,edit:3,deleted:4,table:5};
const rank=it=>it.chg==='num'?9:it.chg==='std'?8:(RANK[it.kind]??6);
fetch('/prefs').then(r=>r.json()).then(p=>{if(p.ord&&p.ord!==document.getElementById('ord').value){document.getElementById('ord').value=p.ord;if(typeof build==='function'&&LIST.length){POS=0;LIST=[];build()}}}).catch(()=>{});
// نسخة ٥٥: items the program changed by itself (dictionary / approved wording), for the filter «اللي اتغيّر تلقائي بس»
const isAuto=it=>/<mark[^>]* title="(قاموس|صياغتك)/.test(it.html||'')||!!it.auto_ph||!!it.ph_old||!!it.held;
// نسخة ٥٦: the review item that holds all these words (for «روح للقائمة» / «روح للإيضاح» in «افحص التقرير»)
const plainOf=it=>{const t=document.createElement('div');t.innerHTML=(it.html||'').replace(/<\/td>|<br>/g,' ');return t.textContent.replace(/\s+/g,' ')};
const itemOf=parts=>D.items.find(it=>{const t=plainOf(it);return parts.every(p=>t.includes(String(p).replace(/\s+/g,' ')))});
const grp=k=>({new:'new',newtable:'new',edit:'edit',table:'edit',conflict:'note',flag:'note',deleted:'deleted'}[k]);
// نسخة ٥٢: a word added in the dictionary page (another tab) shows here as soon as you come back to this tab
let afT=0;const afBack=()=>{if(document.visibilityState==='visible'&&D&&Date.now()-afT>2500){afT=Date.now();autofix()}};
window.addEventListener('focus',afBack);document.addEventListener('visibilitychange',afBack);
// نسخة ٥٢: changes held back because they are not like the English show as items «مستنية موافقتك»
async function heldReload(n){const keep=LIST[POS];D=await (await fetch('/rv/data?f='+encodeURIComponent(F))).json();build();
  if(keep){const i=LIST.findIndex(x=>x.id===keep.id);if(i>=0){POS=i;show()}}
  msg('فيه '+n+' تغيير من القاموس أو صياغاتك ما اتعملش لوحده لأنه مش زي التقرير الإنجليزي. هتلاقيه في البنود «مستنية موافقتك».',12000)}
// نسخة ٦٠: the program was closed (or the laptop slept): say so here instead of the browser's error page, and carry on by itself
let OFF=false,LATE={};
function offBox(on){let b=document.getElementById('offbox');if(!on){if(b)b.remove();return}if(b)return;
  b=document.createElement('div');b.id='offbox';b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:20;padding:12px 18px;background:#b00020;color:#fff;font-size:1.05rem;direction:rtl;text-align:center';
  b.textContent='برنامج الترجمة مقفول، فالـPDF والحفظ واقفين. مالهاش علاقة بالنت. افتح البرنامج من أيقونته، والصفحة دي هترجع تشتغل لوحدها.';document.body.appendChild(b)}
async function mark(id,done){try{const r=await fetch('/rv/mark',{method:'POST',body:JSON.stringify({f:F,id,done})});if(!r.ok)throw 0;delete LATE[id]}catch(e){LATE[id]=done;beat()}}
async function beat(){let up=false;try{up=(await fetch('/busy',{cache:'no-store'})).ok}catch(e){}
  if(!up){OFF=true;offBox(true);return}
  if(OFF){OFF=false;offBox(false);CUR_PAGE=null;for(const k of Object.keys(LATE))await mark(isNaN(k)?k:+k,LATE[k]);if(D)show();msg('✓ البرنامج رجع اشتغل'+'.',5000)}}
setInterval(beat,4000);window.addEventListener('focus',beat);
async function load(){D=await (await fetch('/rv/data?f='+encodeURIComponent(F))).json();$('ttl').textContent='مراجعة — '+D.title;build(true);autofix()}
async function autofix(){let a;try{a=await (await fetch('/rv/autofix',{method:'POST',body:JSON.stringify({f:F})})).json()}catch(e){return}
  if(a.ok&&a.held)await heldReload(a.held);
  const old=document.getElementById('afbox');if(old)old.remove();
  if(!a.ok||(!a.dict&&!a.phrases))return;
  const what=[a.dict?a.dict+' كلمة من القاموس':'',a.phrases?a.phrases+' فقرة بصياغتك المعتمدة':''].filter(Boolean).join(' و');
  if(a.locked){D.items.forEach(x=>{const h=(a.items||{})[String(x.id)];if(h)x.html=h.html});show();const b=document.createElement('div');b.id='afbox';
    b.style.cssText='padding:8px 14px;background:var(--y);border-bottom:1px solid var(--bd);display:flex;gap:10px;align-items:center;flex-wrap:wrap';
    b.innerHTML='<span>'+(a.dict?'كلمات القاموس اتغيرت قدامك هنا. ':'')+'فيه '+what+' لسه ما اتحطتش في ملف الورد، لأنه مفتوح في Word. احفظه واقفله، ودوس:</span><button type="button" style="padding:4px 14px;border:0;border-radius:8px;background:var(--ac);color:var(--acf);font-weight:600;cursor:pointer">حطّهم دلوقتي</button>';
    document.querySelector('.bar').after(b);b.querySelector('button').onclick=autofix;return}
  D.items.forEach(x=>{const h=(a.items||{})[String(x.id)];if(h){x.html=h.html;if(h.auto_ph){x.auto_ph=true;delete x.phr}}});show();
  msg('✓ اتحط في ملف الورد لوحده: '+what+' (متعلّمين بالأصفر).',9000)}
function build(first){const f=$('flt').value,cur=LIST[POS];
  LIST=D.items.filter(it=>f==='all'||(f==='todo'?!D.done[it.id]:f==='auto'?isAuto(it):grp(it.kind)===f));
  if($('ord').value==='imp'){const ix=new Map(D.items.map((x,i)=>[x.id,i]));LIST.sort((a,b)=>rank(a)-rank(b)||ix.get(a.id)-ix.get(b.id))}
  POS=Math.max(0,cur?LIST.findIndex(x=>x.id===cur.id):0);if(POS<0)POS=0;show()}
function stats(){const n=D.items.length,d=Object.keys(D.done).filter(k=>D.done[k]).length;
  $('cnt').textContent=(LIST.length?('بند '+(POS+1)+' من '+LIST.length+' · '):'')+'اتراجع '+d+' من '+n;$('pb').style.width=(n?d/n*100:0)+'%'}
function show(){stats();const it=LIST[POS];
  if(!it){$('card').innerHTML='<p style="font-size:1.1rem">'+(D.items.length&&Object.keys(D.done).length>=D.items.length?'✓ خلصت مراجعة كل البنود.':'مفيش بنود هنا.')+'</p>';return}
  let h='<div class="meta"><span class="badge b-'+it.kind+'">'+KIND[it.kind]+'</span>'+(it.chg==='num'?'<span class="badge" title="الكلام زي القالب، الأرقام بس اللي اتغيرت">أرقام بس</span>':it.chg==='std'?'<span class="badge" title="النص ده موجود في تقرير معتمد قبل كده">صياغة معتمدة</span>':'')+(it.auto_ph?'<span class="badge" style="background:var(--g)" title="البند كان نفس صياغتك المعتمدة تقريباً حرفياً، فاتحطت لوحدها والأرقام بتاعة التقرير ده">صياغتك المعتمدة اتحطت لوحدها</span>':'')+(it.title?'<span class="sec">'+esc(it.title)+'</span>':'')+(it.page?'<span class="sec">· '+(it.src==='cr'?'السجل':'التقرير')+' ص '+it.page+'</span>':'')+(D.done[it.id]?'<span class="done-tag">✓ اتراجع</span>':'')+'</div>';
  h+='<div class="ar">'+it.html+'</div>';
  if(it.held&&!it.held.done)h+='<div style="margin:.5em 0;padding:.5em .7em;border:1px dashed var(--ac);border-radius:8px"><div><b>الفقرة دلوقتي:</b></div><div class="ar" style="font-size:18px">'+esc(it.held.old)+'</div><div style="margin-top:.4em"><b>كانت هتبقى:</b></div><div class="ar" style="font-size:18px">'+esc(it.held.new)+'</div><div style="margin-top:.5em"><button type="button" id="hldy" style="padding:3px 12px;border:0;border-radius:6px;background:var(--ac);color:#fff;font-weight:600;cursor:pointer">غيّرها برضه</button> <button type="button" id="hldn" style="padding:3px 12px;border:1px solid var(--bd);border-radius:6px;background:transparent;color:var(--fg);cursor:pointer">سيبها زي ما هي</button></div></div>';
  else if(it.held)h+='<p style="color:var(--ac)">'+(it.held.done==='applied'?'✓ اتغيّرت في ملف الورد بموافقتك.':'✓ اتسابت زي ما هي.')+'</p>';
  if(it.phr)h+='<div style="margin:.5em 0;padding:.5em .7em;border:1px dashed var(--ac);border-radius:8px"><b>صياغتك المعتمدة الأقرب ('+it.phr_sim+'٪):</b><div style="margin:.3em 0">'+esc(it.phr)+'</div><button type="button" id="phput" style="padding:3px 12px;border:0;border-radius:6px;background:var(--ac);color:#fff;font-weight:600;cursor:pointer">حط صياغتي مكان البند</button> <button type="button" id="phcp" style="padding:2px 10px;border:1px solid var(--ac);border-radius:6px;background:transparent;color:var(--ac);cursor:pointer">نسخ بس</button> <small>(بتتحط في ملف الورد وقدامك هنا، والأرقام والتواريخ بتفضل بتاعة التقرير ده)</small> <a href="/phrasebook?q='+encodeURIComponent(it.phr.split(' ').slice(0,4).join(' '))+'" target="_blank" style="color:var(--ac)">عدّلها أو امسحها</a></div>';
  if(it.ph_old)h+='<div style="margin:.5em 0;display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span>صياغتك المعتمدة اتحطت مكان البند ده.</span><button type="button" id="phundo" style="padding:3px 12px;border:1px solid var(--ac);border-radius:6px;background:transparent;color:var(--ac);font-weight:600;cursor:pointer">رجّع النص زي ما كان</button><a href="/phrasebook" target="_blank" style="color:var(--ac)">صياغاتي المعتمدة</a></div>';
  if(it.before)h+='<details><summary>النص في القالب قبل التعديل</summary><div class="ar">'+esc(it.before)+'</div></details>';
  $('card').innerHTML=h;$('card').scrollTop=0;wordFix(it);
  const pp=document.getElementById('phput');if(pp)pp.onclick=async()=>{pp.disabled=true;pp.textContent='جاري...';
    let a;try{a=await (await fetch('/rv/phraselive',{method:'POST',body:JSON.stringify({f:F,id:it.id,text:it.phr,nums:true})})).json()}catch(e){a={ok:false,error:'الاتصال اتقطع'}}
    if(!a.ok){pp.disabled=false;pp.textContent='حط صياغتي مكان البند';msg('✗ '+a.error,9000);return}
    it.html=a.html;delete it.phr;show();msg('✓ صياغتك اتحطت مكان البند في ملف الورد (التغيير متعلّم بالأصفر).',7000)};
  const pu=document.getElementById('phundo');if(pu)pu.onclick=async()=>{pu.disabled=true;pu.textContent='جاري...';
    let a;try{a=await (await fetch('/rv/undoph',{method:'POST',body:JSON.stringify({f:F,id:it.id})})).json()}catch(e){a={ok:false,error:'الاتصال اتقطع'}}
    if(!a.ok){pu.disabled=false;pu.textContent='رجّع النص زي ما كان';msg('✗ '+a.error,9000);return}
    it.html=a.html;delete it.ph_old;delete it.auto_ph;show();msg('✓ البند رجع زي ما البرنامج كتبه قبل الصياغة، في ملف الورد وقدامك هنا.',7000)};
  const hy=document.getElementById('hldy'),hn=document.getElementById('hldn');
  const hd=async ap=>{hy.disabled=hn.disabled=true;let a;try{a=await (await fetch('/rv/held',{method:'POST',body:JSON.stringify({f:F,id:it.id,apply:ap})})).json()}catch(e){a={ok:false,error:'الاتصال اتقطع'}}
    if(!a.ok){hy.disabled=hn.disabled=false;msg('✗ '+a.error,9000);return}
    it.html=a.html;it.held.done=a.done;D.done[it.id]=true;show();msg(ap?'✓ اتغيّرت في ملف الورد (متعلّمة بالأصفر).':'✓ اتسابت زي ما هي.',6000)};
  if(hy){hy.onclick=()=>hd(true);hn.onclick=()=>hd(false)}
  const pc=document.getElementById('phcp');if(pc)pc.onclick=async()=>{try{await navigator.clipboard.writeText(it.phr);pc.textContent='✓ اتنسخت'}catch(e){pc.textContent='النسخ مش متاح'}};
  if(it.page){$('nopage').style.display='none';const src=it.src==='cr'?'cr':'pdf';
    if(!OFF&&(src!==CUR_SRC||it.page!==CUR_PAGE)){$('pdf').src='/rv/pdf?f='+encodeURIComponent(F)+'&src='+src+'&p='+it.page+'#page='+it.page+'&view=FitH';CUR_SRC=src;CUR_PAGE=it.page}}
  else $('nopage').style.display='flex'}
// نسخة ٥٤: click a highlighted word and correct it right there (saved in the Word file)
function lineOf(mk,box){const tds=[...box.querySelectorAll('td')],cells=tds.length?tds:[box];let li=0;
  for(const c of cells){const lines=[['']];let hit=null;
    const walk=n=>{for(const x of n.childNodes){if(x.nodeName==='BR'){lines.push(['']);continue}
      if(x===mk)hit={li:lines.length-1,off:lines[lines.length-1][0].length};
      if(x.nodeType===3)lines[lines.length-1][0]+=x.textContent;else walk(x)}};
    walk(c);if(hit){const line=lines[hit.li][0];return {li:li+hit.li,line,off:hit.off}}li+=lines.length}
  return null}
function wordFix(it){const box=$('card').querySelector('.ar');if(!box)return;
  box.querySelectorAll('mark').forEach(mk=>{mk.style.cursor='text';const lab=mk.getAttribute('title')||'',was=mk.dataset.old||'';
    mk.title=lab?lab+(was?' (كانت «'+was+'»)':'')+' — دوس عشان تصلّحها':'دوس على الكلمة وصلّحها هنا';
    mk.onclick=()=>{if(mk.querySelector('input'))return;const L=lineOf(mk,box);if(!L)return;
      const old=mk.textContent,k=L.line.slice(0,L.off).split(old).length-1;
      const inp=document.createElement('input');inp.value=old;inp.dir='rtl';
      inp.style.cssText='font:inherit;width:'+Math.max(4,old.length+3)+'ch;padding:0 4px;border:2px solid var(--ac);border-radius:6px;background:var(--card);color:var(--fg)';
      mk.textContent='';mk.appendChild(inp);let busy=false;
      if(was&&was!==old){const u=document.createElement('button');u.type='button';u.textContent='↩ رجّعها «'+was+'»';u.title='ترجع زي ما كانت قبل '+(lab||'التغيير');
        u.style.cssText='margin-inline-start:6px;padding:0 8px;font:600 13px "Segoe UI",Tahoma,sans-serif;border:1px solid var(--ac);border-radius:6px;background:var(--card);color:var(--ac);cursor:pointer;vertical-align:middle';
        u.onmousedown=e=>{e.preventDefault();save(was)};mk.appendChild(u)}
      inp.focus();inp.select();
      const back=()=>{mk.textContent=old};
      const save=async v=>{const undo=typeof v==='string',nw=(undo?v:inp.value).trim();if(busy)return;if(!nw||nw===old){back();return}busy=true;inp.disabled=true;
        let a;try{a=await (await fetch('/rv/wordfix',{method:'POST',body:JSON.stringify({f:F,id:it.id,li:L.li,line:L.line,k,old,new:nw})})).json()}catch(e){a={ok:false,error:'الاتصال اتقطع'}}
        if(!a.ok){back();msg('✗ '+a.error,9000);return}
        it.html=a.html;show();
        if(undo){msg('✓ «'+nw+'» رجعت زي ما كانت، في ملف الورد وقدامك هنا. (القاموس نفسه ما اتغيرش)',7000);return}
        msg('✓ «'+old+'» بقت «'+nw+'» في ملف الورد (متعلّمة بالأصفر).',6000);
        const g=document.createElement('div');g.style.cssText='margin:.5em 0;display:flex;gap:8px;align-items:center;flex-wrap:wrap';
        g.innerHTML='<span>«'+esc(old)+'» ← «'+esc(nw)+'»</span><button type="button" style="padding:3px 12px;border:0;border-radius:6px;background:var(--ac);color:#fff;font-weight:600;cursor:pointer">عمّمها في القاموس</button><span class="s">(تتغير في التقرير كله وفي التقارير الجاية)</span>';
        const bx=$('card').querySelector('.ar');if(bx)bx.after(g);
        g.querySelector('button').onclick=async()=>{g.querySelector('button').disabled=true;await dictAdd(old,nw);g.remove()}};
      inp.onkeydown=e=>{e.stopPropagation();if(e.key==='Enter'){e.preventDefault();save()}else if(e.key==='Escape'){busy=true;back()}};
      inp.onblur=()=>{if(!busy)save()}}})}
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function go(d){if(!LIST.length)return;POS=Math.min(LIST.length-1,Math.max(0,POS+d));show()}
async function ok(){const it=LIST[POS];if(!it)return;D.done[it.id]=true;
  mark(it.id,true);
  if($('flt').value==='todo'){LIST.splice(POS,1);if(POS>=LIST.length)POS=Math.max(0,LIST.length-1);show()}else go(1)}
$('prev').onclick=()=>go(-1);$('next').onclick=()=>go(1);$('ok').onclick=ok;$('flt').onchange=()=>build();
$('ord').onchange=()=>{fetch('/prefs',{method:'POST',body:JSON.stringify({ord:$('ord').value})});POS=0;LIST=[];build()};
$('chk').onclick=async()=>{const old=document.getElementById('chkbox');if(old)old.remove();
  const d=document.createElement('div');d.id='chkbox';
  d.style.cssText='position:fixed;inset:60px 16px auto auto;width:min(560px,92vw);max-height:78vh;overflow:auto;background:var(--card);color:var(--fg);border:2px solid var(--ac);border-radius:14px;padding:14px;box-shadow:0 6px 24px #0004;z-index:9;direction:rtl';
  d.innerHTML='<b>فحص التقرير</b> <button type="button" data-a="x" style="float:left">قفل</button><div class="m" style="margin-top:.5em">احفظ ملف الورد الأول لو فيه تعديلات... جاري الفحص</div>';
  document.body.appendChild(d);d.querySelector('[data-a=x]').onclick=()=>d.remove();
  let r;try{r=await (await fetch('/rv/check',{method:'POST',body:JSON.stringify({f:F})})).json()}catch(e){r={ok:false,error:'الاتصال اتقطع'}}
  const m=d.querySelector('.m');
  if(!r.ok){m.textContent='✗ '+r.error;return}
  if(!r.items.length){m.innerHTML='✓ مالقيتش مشاكل. (الفحص بيدوّر على: الترقيم، عمود إيضاح، الهيدرز، Error!، كلمات لازقة، إنجليزي متنسي، أقواس، إجماليات، أرقام القوائم قصاد الإيضاحات، ومعنى الفقرات قصاد الإنجليزي)';return}
  const ne=r.items.filter(x=>x.lvl==='err').length;
  m.innerHTML='<p style="margin:.2em 0 .6em">'+(ne?'<b style="color:#b00">'+ne+' مشكلة مهمة</b> و':'')+(r.items.length-ne)+' تنبيه للمراجعة. «نسخ» بينسخ كلام تدوّر عليه في Word (Ctrl+F).</p>'
   +r.items.map((x,i)=>'<div style="border-top:1px solid var(--bd);padding:.45em 0"><span class="badge" style="background:'+(x.lvl==='err'?'var(--r)':'var(--y)')+'">'+esc(x.what)+'</span> '+esc(x.text)
     +(x.where?' <button type="button" data-i="'+i+'" style="padding:0 8px;border:1px solid var(--bd);border-radius:6px;background:transparent;color:var(--ac);cursor:pointer">نسخ</button>':'')
     +(x.find&&itemOf(x.find)?' <button type="button" data-j="'+i+'" style="padding:0 8px;border:1px solid var(--ac);border-radius:6px;background:transparent;color:var(--ac);cursor:pointer">'+(x.what==='المعنى'?'روح للبند':'روح للقائمة')+'</button>':'')
     +(x.find2&&x.find2.length&&itemOf(x.find2)?' <button type="button" data-k="'+i+'" style="padding:0 8px;border:1px solid var(--ac);border-radius:6px;background:transparent;color:var(--ac);cursor:pointer">روح للإيضاح</button>':'')+'</div>').join('');
  const jump=parts=>{const it=itemOf(parts);if(!it)return;$('flt').value='all';build();POS=Math.max(0,LIST.findIndex(y=>y.id===it.id));show();d.remove()};
  m.querySelectorAll('[data-j]').forEach(b=>b.onclick=()=>jump(r.items[+b.dataset.j].find));
  m.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>jump(r.items[+b.dataset.k].find2));
  m.querySelectorAll('[data-i]').forEach(b=>b.onclick=async()=>{try{await navigator.clipboard.writeText(r.items[+b.dataset.i].where);b.textContent='✓ اتنسخ'}catch(e){b.textContent='مش متاح'}});};
$('openw').onclick=()=>fetch('/rv/open?f='+encodeURIComponent(F));
$('copy').onclick=async()=>{const it=LIST[POS];if(!it)return;const t=document.createElement('div');t.innerHTML=it.html;
  let s=(t.textContent||'').replace(/\s+/g,' ').trim();s=s.split(' ').slice(0,8).join(' ');
  try{await navigator.clipboard.writeText(s);$('copied').textContent='اتنسخ: الصقه في بحث Word (Ctrl+F)'}catch(e){$('copied').textContent='النسخ مش متاح'}
  setTimeout(()=>$('copied').textContent='',4000)};
document.addEventListener('keydown',e=>{if(['SELECT','TEXTAREA','INPUT'].includes(e.target.tagName))return;if(e.key==='Enter'){e.preventDefault();ok()}else if(e.key==='ArrowLeft')go(1);else if(e.key==='ArrowRight')go(-1)});
$('fin').onclick=async()=>{const left=D.items.length-Object.values(D.done).filter(Boolean).length;
  if(!confirm((left?'لسه فيه '+left+' بند ما اتراجعش.\n':'')+'احفظ أي تعديلات عملتها في ملف الورد الأول.\nأعمل نسخة التسليم النهائي (من غير ألوان ولا ملاحظات)؟'))return;
  $('copied').textContent='جاري عمل الملف النهائي...';
  const r=await (await fetch('/rv/final',{method:'POST',body:JSON.stringify({f:F})})).json();
  $('copied').textContent=r.ok?'✓ اتعمل '+r.files.join(' و ')+' في نفس الفولدر'+(r.learned?' · اتحفظت '+r.learned+' صياغة من تعديلاتك':'')+(r.tm?' · ذاكرة الترجمة: '+r.tm+' فقرة':'')+(r.template?' · واتحفظ كقالب للشركة دي':'')+(r.note?' · '+r.note:''):'✗ '+r.error;
  if(r.ok&&r.suggest&&r.suggest.length)learnBox(r.suggest)};
function learnBox(S){const old=document.getElementById('learn');if(old)old.remove();const d=document.createElement('div');d.id='learn';
  d.style.cssText='position:fixed;inset:auto 16px 16px auto;max-width:440px;max-height:70vh;overflow:auto;background:#fff8e1;border:2px solid #d9a400;border-radius:14px;padding:14px;box-shadow:0 6px 24px #0003;z-index:9;direction:rtl';
  d.innerHTML='<b>الكلمات اللي غيّرتها في الورد</b><div style="font-size:.9em;color:#555;margin:.3em 0 .5em">علّم على اللي عايزه يتصلح لوحده في التقارير الجاية:</div>'
   +S.map((x,i)=>'<label style="display:block;margin:.35em 0"><input type="checkbox" data-i="'+i+'"> '+esc(x.wrong)+' ← <b>'+esc(x.right)+'</b>'+(x.n>1?' <small>('+x.n+' مرات)</small>':'')+'</label>').join('')
   +'<button type="button" class="main" data-a="add">أضف للقاموس</button> <button type="button" data-a="x">قفل</button> <span class="m"></span>';
  document.body.appendChild(d);d.querySelector('[data-a=x]').onclick=()=>d.remove();
  d.querySelector('[data-a=add]').onclick=async()=>{const ch=[...d.querySelectorAll('input:checked')].map(c=>S[+c.dataset.i]);
    if(!ch.length){d.querySelector('.m').textContent='علّم على كلمة الأول';return}let ok=0;
    for(const x of ch){const j=await (await fetch('/dict/add',{method:'POST',body:JSON.stringify({wrong:x.wrong,right:x.right})})).json();if(j.ok)ok++}
    d.querySelector('.m').textContent='✓ اتضاف '+ok+' للقاموس';d.querySelector('[data-a=add]').disabled=true;};}
$('adddict').onclick=async()=>{const sel=(window.getSelection()+'').trim();
  const w=prompt('الكلمة الغلط (حدّدها بالماوس قبل ما تدوس، أو اكتبها):',sel);if(!w||!w.trim())return;
  const r=prompt('الصح بدل «'+w.trim()+'»:','');if(!r||!r.trim())return;
  dictAdd(w,r)};
async function dictAdd(w,r){
  const j=await (await fetch('/dict/add',{method:'POST',body:JSON.stringify({wrong:w,right:r})})).json();
  if(!j.ok){msg('✗ '+j.error);return}
  const L=async a=>{try{return await (await fetch('/rv/dictlive',{method:'POST',body:JSON.stringify({f:F,wrong:w,right:r,apply:a})})).json()}catch(e){return {ok:false,error:'الاتصال اتقطع'}}};
  const c=await L(false);
  if(!c.ok||(!c.count&&!c.held)){msg('✓ اتضافت للقاموس، وهتتطبق في التقارير الجاية'+(c.ok?' (مش موجودة في التقرير ده)':''));return}
  const a=await L(true);
  if(a.ok&&a.held)await heldReload(a.held);
  if(a.ok&&a.locked){D.items.forEach(x=>{const h=a.items_html[String(x.id)];if(h!=null)x.html=h});show();
    msg('✓ اتضافت للقاموس واتغيّرت قدامك هنا. ملف الورد مفتوح، فاحفظه واقفله ودوس «حطّهم دلوقتي» عشان تتغير فيه كمان.',14000);autofix();return}
  if(!a.ok){msg('✓ اتضافت للقاموس. '+a.error+' وهتتحط لوحدها أول ما تفتح المراجعة تاني والملف مقفول.',12000);return}
  D.items.forEach(x=>{const h=a.items_html[String(x.id)];if(h!=null)x.html=h});show();
  msg('✓ اتغيّرت في '+a.count+' مكان في ملف الورد (متعلّمة بالأصفر)، واتضافت للقاموس.',7000)}
function msg(t,ms){$('copied').textContent=t;clearTimeout(msg.t);msg.t=setTimeout(()=>$('copied').textContent='',ms||5000)}
$('addph').onclick=()=>{const sel=(window.getSelection()+'').trim(),it=LIST[POS],whole=!sel;
  const tx=sel||(it?(new DOMParser().parseFromString(it.html||'','text/html').body.textContent||'').replace(/\s+/g,' ').trim():'');
  const old=document.getElementById('phbox');if(old)old.remove();
  const d=document.createElement('div');d.id='phbox';
  d.style.cssText='position:fixed;inset:auto 16px 16px auto;width:min(620px,94vw);background:var(--card);color:var(--fg);border:2px solid var(--ac);border-radius:14px;padding:14px;box-shadow:0 6px 24px #0004;z-index:9;direction:rtl';
  d.innerHTML='<b>احفظ كصياغة معتمدة</b><p style="margin:.3em 0 .5em;font-size:.9rem">عدّل النص للصياغة اللي انت عايزها (لو عدّلته في Word، الصق نسختك هنا). (احفظ ملف الورد الأول.) Claude هيكتب بيها في التقارير الجاية لما المعنى يبقى نفسه، ولو فقرة طلعت هي هي تقريباً حرفياً بتتحط لوحدها.</p><textarea rows="6" style="width:100%;box-sizing:border-box;direction:rtl;font:inherit;padding:.5em;border:1px solid var(--bd);border-radius:8px;background:var(--bg);color:var(--fg)"></textarea><div style="margin-top:.5em"><button type="button" data-a="s" style="padding:5px 14px;border:0;border-radius:8px;background:var(--ac);color:#fff;font-weight:600;cursor:pointer">حفظ</button> <button type="button" data-a="x" style="padding:5px 14px;border:1px solid var(--bd);border-radius:8px;background:transparent;color:var(--fg);cursor:pointer">إلغاء</button> <span class="m"></span></div>';
  document.body.appendChild(d);const ta=d.querySelector('textarea');ta.value=tx;ta.focus();
  const sv=d.querySelector('[data-a=s]');
  if(whole&&it&&!/table/.test(it.kind)){sv.disabled=true;d.querySelector('.m').textContent='بجيب نصك من ملف الورد...';   // نسخة ٥١: his edit in Word, not the old text
    fetch('/rv/cur?f='+encodeURIComponent(F)+'&id='+it.id).then(r=>r.json()).then(c=>{if(c.text&&ta.value===tx){ta.value=c.text;d.querySelector('.m').textContent=c.text!==tx?'✓ ده النص زي ما هو في ملف الورد دلوقتي (آخر حفظ)':''}else d.querySelector('.m').textContent=''}).catch(()=>{d.querySelector('.m').textContent=''}).finally(()=>{sv.disabled=false})}
  d.querySelector('[data-a=x]').onclick=()=>d.remove();
  sv.onclick=async()=>{const t=ta.value.trim(),m=d.querySelector('.m');if(t.split(/\s+/).length<3){m.textContent='اكتب ٣ كلمات على الأقل';return}
    sv.disabled=true;m.textContent='جاري الحفظ...';
    let r;try{r=await (await fetch('/phrases/add',{method:'POST',body:JSON.stringify({text:t})})).json()}catch(e){r={ok:false,error:'الاتصال اتقطع'}}
    if(!r.ok){sv.disabled=false;m.textContent='✗ ما اتحفظتش'+(r.error?' ('+r.error+')':'')+'، دوس حفظ تاني';return}
    d.remove();const head=r.added?'✓ اتحفظت كصياغة معتمدة (عندك '+r.n+')':'✓ الصياغة دي محفوظة عندك قبل كده';
    const plain=(new DOMParser().parseFromString(it&&it.html||'','text/html').body.textContent||'').replace(/\s+/g,' ').trim();
    if(!whole||!it||/table/.test(it.kind)||plain===t.replace(/\s+/g,' ')){msg(head,7000);return}
    msg(head+'. بحطها مكان البند في ملف الورد...',20000);
    let a;try{a=await (await fetch('/rv/phraselive',{method:'POST',body:JSON.stringify({f:F,id:it.id,text:t})})).json()}catch(e){a={ok:false,error:'الاتصال اتقطع'}}
    if(!a.ok){msg(head+'. بس ما اتحطتش في ملف الورد: '+a.error,12000);return}
    it.html=a.html;show();msg(head+'، واتحطت مكان البند في ملف الورد (التغيير متعلّم بالأصفر).',8000)}};
async function tat(mode){
  const msg=mode==='hdr'?'ترجّع لكل قائمة هيدرها المنفصل، وترجّع حقول أرقام الصفحات اللي اتكتبت بإيدك؟ (تعديلاتك في النص مش هتتلمس)':mode==='pages'?'تحدّث أرقام الصفحات في الفهرس وتحت القوائم المالية حسب الصفحات دلوقتي؟':mode==='add'?'تضيف عناوين (تتمة) أول كل صفحة بيكمل فيها موضوع؟\n(القديمة بتتشال الأول وتتحط من جديد حسب الصفحات دلوقتي)':'تشيل كل عناوين (تتمة) من كل الصفحات نهائياً؟';
  if(!confirm(msg+'\n\nاحفظ ملف الورد واقفله الأول. نسخة قبل التعديل بتتحفظ في الفولدر المخفي .targama'))return;
  $('copied').textContent=mode==='hdr'?'جاري تصليح الهيدرز...':mode==='pages'?'جاري تحديث أرقام الصفحات في Word...':mode==='add'?'جاري حساب الصفحات وإضافة التتمة (ممكن ياخد دقايق)...':'جاري حذف التتمة...';
  $('tadd').disabled=$('tdel').disabled=$('tpg').disabled=$('thdr').disabled=true;
  let r;try{r=await (await fetch('/rv/tatimma',{method:'POST',body:JSON.stringify({f:F,mode})})).json()}catch(e){r={ok:false,error:'الاتصال اتقطع'}}
  $('tadd').disabled=$('tdel').disabled=$('tpg').disabled=$('thdr').disabled=false;
  $('copied').textContent=r.ok?(mode==='hdr'?((r.n||r.nf)?'✓ اترجّع '+r.n+' فاصل سكشن و'+r.nf+' رقم صفحة':'✓ الهيدرز سليمة، مفيش حاجة اتغيرت'):mode==='pages'?'✓ اتحدّثت أرقام الصفحات':mode==='add'?'✓ اتحطت التتمة: '+r.n+' عنوان':'✓ اتشال '+r.n+' عنوان تتمة')+(r.note?' — '+r.note:'')+'. افتح ملف الورد وبص عليه.':'✗ '+r.error}
$('tadd').onclick=()=>tat('add');$('tdel').onclick=()=>tat('del');$('tpg').onclick=()=>tat('pages');$('thdr').onclick=()=>tat('hdr');
load();
</script></body></html>"""
