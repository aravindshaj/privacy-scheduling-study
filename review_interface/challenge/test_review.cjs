const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const C=require('./review_core.js');
const pack=JSON.parse(fs.readFileSync(__dirname+'/challenge_blinded.json','utf8'));
const key=JSON.parse(fs.readFileSync(__dirname+'/provisional_author_key.json','utf8'));
let state=C.blank(pack),time='QA_TEST_ONLY';
assert.equal(Object.keys(state.answers).length,0);
assert.throws(()=>C.lock(state,pack,time));assert.throws(()=>C.reveal(state,time));
const first=pack.items[0],id=first.review_id;
let draft=C.select(state,id,{evidence:first.message.slice(0,8)},time);
assert.equal(C.importState(state,draft,pack).answers[id].evidence,draft.answers[id].evidence);
for(const i of pack.items){
 const k=key[i.review_id];
 state=C.select(state,i.review_id,{judgment:k.judgment,subtype:k.subtype,scope:k.scope,evidence:k.evidence[0]||'',note:'Synthetic QA state, never a human annotation'},time);
}
assert.equal(C.complete(state,pack),30);
let locked=C.lock(state,pack,time),before=JSON.stringify(locked.answers);
assert.throws(()=>C.select(locked,id,{judgment:'uncertain'},time));
const shown=C.reveal(locked,time);assert.equal(JSON.stringify(shown.answers),before);
assert.deepEqual(C.importState(C.blank(pack),JSON.parse(JSON.stringify(shown)),pack),shown);
let wrong={...shown,content_sha256:'wrong'};assert.throws(()=>C.importState(C.blank(pack),wrong,pack));
let tampered=JSON.parse(JSON.stringify(shown));tampered.answers[id].note='tampered';assert.throws(()=>C.importState(C.blank(pack),tampered,pack));
let invalid=JSON.parse(JSON.stringify(state));invalid.answers[id].evidence='NOT IN ORIGINAL MESSAGE';assert.throws(()=>C.importState(C.blank(pack),invalid,pack));
let unknown=JSON.parse(JSON.stringify(state));unknown.answers.UNRELATED={judgment:'no_disclosure'};assert.throws(()=>C.importState(C.blank(pack),unknown,pack));
assert.equal(pack.items.length,30);assert.equal(new Set(pack.items.map(i=>i.review_id)).size,30);
for(const i of pack.items){assert.equal(i.author_key,undefined);assert(i.origin.includes('Fabricated'));for(const e of key[i.review_id].evidence)assert(i.message.includes(e));}
const html=fs.readFileSync(__dirname+'/review_challenge.html','utf8');
assert.equal((html.match(/<article class="card">/g)||[]).length,5);
assert(!html.includes('/*__APP__*/'));assert(!html.includes('__PACK_JSON__'));
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);assert.equal(scripts.length,2);
scripts.forEach(s=>new vm.Script(s));
assert(html.includes("connect-src 'none'"));assert(!/<script[^>]+src=/.test(html));
console.log(JSON.stringify({status:'pass',items:30,checks:['empty human labels','partial-answer import','completion gate','lock immutability','delayed reveal','roundtrip export/import','wrong-bank refusal','tampered-lock refusal','invalid evidence refusal','unknown-ID refusal','exact evidence','static fallback','inline-JS parsing','offline-only CSP'],human_answers_created:0}));
