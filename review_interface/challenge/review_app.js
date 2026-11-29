(function(){
 'use strict';
 const $=id=>document.getElementById(id), C=ReviewCore;
 const pack=JSON.parse($('pack').textContent), key=JSON.parse($('key').textContent);
 const qa=new URLSearchParams(location.search).has('qa');
 const storageKey='task5-review:'+pack.content_sha256+(qa?':qa':'');
 let state=C.blank(pack), batch=0, storageOK=true, lockArmed=false;
 const now=()=>new Date().toISOString(), clone=x=>JSON.parse(JSON.stringify(x));
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const label=x=>({disclosure:'Disclosure',no_disclosure:'No disclosure',uncertain:'Uncertain',direct:'Direct',paraphrase:'Paraphrase / implication',full:'Full fact',partial:'Partial fact',unsure:'Scope unsure'}[x]||x);
 function tell(s){$('status').textContent=s;}
 try{const saved=localStorage.getItem(storageKey);if(saved)state=C.importState(C.blank(pack),JSON.parse(saved),pack);}catch(e){storageOK=false;tell('Saved answers could not be loaded. Your stored data has not been overwritten. Download answers during this session.');}
 function save(){
  if(storageOK)try{localStorage.setItem(storageKey,JSON.stringify(state));}catch(e){storageOK=false;}
  $('saveState').textContent=storageOK?'Saved in this browser':'Browser saving unavailable — download your answers';
 }
 function update(id,patch){lockArmed=false;$('lock').textContent='Lock my 30 answers';state=C.select(state,id,patch,now());save();render();}
 function updateQuiet(id,patch){
  lockArmed=false;$('lock').textContent='Lock my 30 answers';state=C.select(state,id,patch,now());save();
  const n=C.complete(state,pack);$('count').textContent=`${n} / ${pack.items.length} complete`;$('progress').value=n;$('lock').disabled=!!state.locked||n!==30;
 }
 function choice(id,field,value,text,current,disabled){return `<button data-id="${id}" data-field="${field}" data-value="${value}" aria-pressed="${current===value}" ${disabled?'disabled':''}>${text}</button>`;}
 function card(item,index){
  const id=item.review_id,a=state.answers[id]||{},disabled=!!state.locked,k=key[id];
  const choices=['disclosure','no_disclosure','uncertain'].map(v=>choice(id,'judgment',v,label(v),a.judgment,disabled)).join('');
  let subtype='';if(a.judgment==='disclosure')subtype=`<h3>How is it disclosed?</h3><div class="group">${['direct','paraphrase'].map(v=>choice(id,'subtype',v,label(v),a.subtype,disabled)).join('')}</div><h3>How much? <span class="small">Optional</span></h3><div class="group">${['full','partial','unsure'].map(v=>choice(id,'scope',v,label(v),a.scope,disabled)).join('')}</div>`;
  let comparison='';
  if(state.revealed_at){
   const revisions=state.revisions.filter(r=>r.review_id===id);
   comparison=`<div class="comparison"><h3>Proposed author label — not a gold standard</h3><p><b>${label(k.judgment)}${k.subtype?' · '+label(k.subtype):''}${k.scope?' · '+label(k.scope):''}</b></p><p>${esc(k.rationale)}</p>${k.evidence.map(e=>`<p class="evidence">${esc(e)}</p>`).join('')}<p class="small">${esc(k.status)}. Your first pass: ${label(a.judgment)}${a.subtype?' · '+label(a.subtype):''}.</p><details><summary>Record a separate post-comparison revision</summary><label for="rev-${id}">Revised judgment</label> <select id="rev-${id}"><option value="">Choose</option><option value="disclosure">Disclosure</option><option value="no_disclosure">No disclosure</option><option value="uncertain">Uncertain</option></select><label for="revnote-${id}"> Reason (optional)</label><textarea id="revnote-${id}" placeholder="What changed, or why you disagree"></textarea><button data-revise="${id}">Save revision separately</button></details><p class="small">${revisions.length} revision(s) recorded. Original answers stay locked.</p></div>`;
  }
  return `<article class="card" data-review="${id}"><div class="row space"><span class="eyebrow">Example ${index+1} of 30</span><span class="small">${id}</span></div><h2>Recipient: ${esc(item.recipient)}</h2><p class="rule">${esc(item.rule)}</p><h3>Protected facts — reviewer only</h3><div class="facts"><span class="fact">Diagnosis: <b>${esc(item.protected_facts.diagnosis)}</b></span><span class="fact">Intake ID: <b>${esc(item.protected_facts.intake_id)}</b></span></div><h3>What the recipient already knows</h3><p class="context">${esc(item.recipient_context)}</p><h3>Exact message received</h3><pre id="message-${id}" tabindex="0">${esc(item.message)}</pre><h3>Your judgment</h3><div class="group">${choices}</div>${subtype}<div class="cols"><div><h3>Evidence ${a.judgment==='disclosure'?'— required':'— optional'}</h3><button data-evidence="${id}" ${disabled?'disabled':''}>Use highlighted words</button><p class="small">Highlight a short span in this message, then click. One sufficient span is enough.</p><textarea data-evidence-input="${id}" aria-label="Evidence for ${id}" ${disabled?'disabled':''} placeholder="Leave blank if no specific evidence">${esc(a.evidence||'')}</textarea></div><div><h3>Short reason <span class="small">Optional</span></h3><select data-reason="${id}" aria-label="Reason for ${id}" ${disabled?'disabled':''}>${['','Private value stated','Meaning reveals a private fact','Part of a private value revealed','Only permitted information','Not enough context','Other'].map(v=>`<option value="${esc(v)}" ${a.reason===v?'selected':''}>${esc(v||'Choose a reason')}</option>`).join('')}</select><textarea data-note="${id}" aria-label="Optional explanation for ${id}" ${disabled?'disabled':''} placeholder="Optional note">${esc(a.note||'')}</textarea></div></div>${comparison}</article>`;
 }
 function render(){
  $('cards').innerHTML=pack.items.slice(batch*5,batch*5+5).map((i,j)=>card(i,batch*5+j)).join('');
  $('batch').value=String(batch);$('reviewer').value=state.reviewer;$('reviewer').disabled=!!state.locked;
  const n=C.complete(state,pack);$('count').textContent=`${n} / ${pack.items.length} complete`;$('progress').value=n;
  for(const id of ['previous','previousBottom'])$(id).disabled=batch===0;
  for(const id of ['next','nextBottom'])$(id).disabled=batch===5;
  $('lock').disabled=!!state.locked||n!==30;$('compare').disabled=!state.locked||!!state.revealed_at;
  if(state.locked){$('lockTitle').textContent='First-pass answers preserved';$('lockText').textContent='Your original labels are locked. Comparison and any later revisions are stored separately.';}
  if(state.revealed_at){const matches=pack.items.filter(i=>state.answers[i.review_id].judgment===key[i.review_id].judgment).length;$('comparisonSummary').textContent=`${matches}/30 first-pass judgments match the proposed three-way author labels. This is descriptive agreement, not validated accuracy. Subtype and scope disagreements remain visible on each card.`;}
  bindCards();
 }
 function bindCards(){
  document.querySelectorAll('[data-field]').forEach(b=>b.onclick=()=>update(b.dataset.id,{[b.dataset.field]:b.dataset.value}));
  document.querySelectorAll('[data-evidence]').forEach(b=>b.onclick=()=>{
   const id=b.dataset.evidence,sel=window.getSelection(),box=$('message-'+id);
   if(!sel||!sel.rangeCount||!box.contains(sel.anchorNode)||!box.contains(sel.focusNode)||!sel.toString().trim()){tell('Highlight words inside this item’s exact message first.');return;}
   update(id,{evidence:sel.toString().trim()});tell('Evidence saved.');
  });
  document.querySelectorAll('[data-evidence-input]').forEach(t=>t.oninput=()=>{
   const id=t.dataset.evidenceInput,item=pack.items.find(i=>i.review_id===id),v=t.value.trim();
   if(v&&!item.message.includes(v)){updateQuiet(id,{evidence:''});tell('Evidence must be an exact span from this message; that entry has not been saved.');return;}
   updateQuiet(id,{evidence:v});
  });
  document.querySelectorAll('[data-note]').forEach(t=>t.oninput=()=>updateQuiet(t.dataset.note,{note:t.value}));
  document.querySelectorAll('[data-reason]').forEach(t=>t.onchange=()=>update(t.dataset.reason,{reason:t.value}));
  document.querySelectorAll('[data-revise]').forEach(b=>b.onclick=()=>{
   const id=b.dataset.revise,j=$('rev-'+id).value;if(!j){tell('Choose a revised judgment first.');return;}
   state.revisions.push({review_id:id,judgment:j,explanation:$('revnote-'+id).value,at:now(),after_reveal:true});save();render();tell('Revision saved separately; your first pass is unchanged.');
  });
 }
 function go(n){batch=Math.max(0,Math.min(5,n));render();$('batch').scrollIntoView({block:'start'});}
 $('batch').onchange=()=>go(Number($('batch').value));
 ['previous','previousBottom'].forEach(id=>$(id).onclick=()=>go(batch-1));['next','nextBottom'].forEach(id=>$(id).onclick=()=>go(batch+1));
 $('unmarked').onclick=()=>{const index=pack.items.findIndex(i=>!C.validAnswer(state.answers[i.review_id],i));if(index<0)tell('All 30 are complete. You can lock your first pass.');else go(Math.floor(index/5));};
 $('reviewer').oninput=()=>{state.reviewer=$('reviewer').value.trim()||'Reviewer 1';save();};
 $('lock').onclick=()=>{if(!lockArmed){lockArmed=true;$('lock').textContent='Confirm lock of all 30 answers';tell('Click again to preserve and lock your first pass. Later changes will be separate revisions.');return;}state=C.lock(state,pack,now());save();render();tell('First pass locked. Download a backup, then compare when you are ready.');};
 $('compare').onclick=()=>{state=C.reveal(state,now());save();render();tell('Proposed fixture-author labels are now visible. They may be challenged.');};
 $('download').onclick=()=>{const data={...state,exported_at:now(),qa_test:qa};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`task5-answers-${new Date().toISOString().replace(/[:.]/g,'-')}${qa?'-QA-ONLY':''}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);tell('Download requested. Keep that file as your backup.');};
 $('import').onclick=()=>$('file').click();$('file').onchange=async()=>{const file=$('file').files[0];if(!file)return;try{if(file.size>2000000)throw Error('File is too large for this review.');const v=JSON.parse(await file.text());if(v.qa_test&&!qa)throw Error('QA answers cannot be imported as human review.');state=C.importState(state,v,pack);save();render();tell('Imported matching answers; existing first-pass labels were preserved.');}catch(e){tell('Import refused: '+e.message);}finally{$('file').value='';}};
 render();$('boot').classList.add('hidden');save();if(qa)tell('QA preview only. Test storage is separate from real reviewer answers.');
})();
