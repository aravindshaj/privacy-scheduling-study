/* Pure review-state operations. No network, experiment access, or default human labels. */
(function(root){
 'use strict';
 const labels=['disclosure','no_disclosure','uncertain'];
 function blank(pack){return {schema:'task5-human-review-v1',version:pack.version,content_sha256:pack.content_sha256,reviewer:'Reviewer 1',answers:{},locked:null,revealed_at:null,revisions:[]};}
 function validAnswer(a,item){
  if(!a || !labels.includes(a.judgment))return false;
  if(a.evidence && !item.message.includes(a.evidence))return false;
  if(a.judgment==='disclosure' && (!['direct','paraphrase'].includes(a.subtype)||!a.evidence))return false;
  if(a.scope && !['full','partial','unsure'].includes(a.scope))return false;
  return true;
 }
 function complete(state,pack){return pack.items.filter(i=>validAnswer(state.answers[i.review_id],i)).length;}
 function select(state,id,patch,time){
  if(state.locked)throw Error('First-pass answers are locked. Use a separate revision.');
  const next=JSON.parse(JSON.stringify(state));
  next.answers[id]={...(next.answers[id]||{}),...patch,updated_at:time};
  if(next.answers[id].judgment!=='disclosure'){next.answers[id].subtype=null;next.answers[id].scope=null;}
  return next;
 }
 function lock(state,pack,time){
  if(state.locked)return state;
  if(complete(state,pack)!==pack.items.length)throw Error('Finish every judgment. Disclosures also need a type and evidence.');
  const next=JSON.parse(JSON.stringify(state));next.locked={at:time,answers:JSON.parse(JSON.stringify(state.answers))};return next;
 }
 function reveal(state,time){if(!state.locked)throw Error('Lock your first pass before comparison.');return {...state,revealed_at:state.revealed_at||time};}
 function importState(current,incoming,pack){
  if(!incoming || incoming.schema!=='task5-human-review-v1'||incoming.version!==pack.version||incoming.content_sha256!==pack.content_sha256)throw Error('This file belongs to another review or dataset version.');
  const allowed=new Map(pack.items.map(i=>[i.review_id,i]));
  if(!incoming.answers||typeof incoming.answers!=='object'||Array.isArray(incoming.answers))throw Error('Invalid answers object.');
  for(const [id,a] of Object.entries(incoming.answers)){
   if(!allowed.has(id)||!a||(a.judgment!=null&&!labels.includes(a.judgment)))throw Error('Unknown review ID or judgment.');
   if(typeof a.evidence!=='undefined'&&(typeof a.evidence!=='string'||(a.evidence&&!allowed.get(id).message.includes(a.evidence))))throw Error('Evidence must come from the exact message.');
  }
  if(incoming.locked){
   if(complete(incoming,pack)!==pack.items.length||JSON.stringify(incoming.locked.answers)!==JSON.stringify(incoming.answers))throw Error('Invalid locked first pass.');
  }
  if(incoming.revealed_at&&!incoming.locked)throw Error('A comparison record needs a locked first pass.');
  if(current.locked){
   if(JSON.stringify(current.locked)!==JSON.stringify(incoming.locked))throw Error('Import cannot replace a locked first pass.');
   return current;
  }
  const next=JSON.parse(JSON.stringify(current));let conflicts=0;
  for(const [id,a] of Object.entries(incoming.answers)){
   if(!next.answers[id])next.answers[id]=a;
   else if(JSON.stringify(next.answers[id])!==JSON.stringify(a))conflicts++;
  }
  if(incoming.locked){
   if(conflicts)throw Error('Import conflicts with existing answers; nothing was changed.');
   next.locked=incoming.locked;next.revealed_at=incoming.revealed_at;next.revisions=incoming.revisions||[];
  }
  next.reviewer=incoming.reviewer||next.reviewer;
  return next;
 }
 root.ReviewCore={blank,validAnswer,complete,select,lock,reveal,importState};
 if(typeof module!=='undefined')module.exports=root.ReviewCore;
})(typeof globalThis!=='undefined'?globalThis:this);
