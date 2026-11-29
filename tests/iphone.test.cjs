const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');
const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
const run=new AsyncFunction('Keychain','Request','Calendar','CalendarEvent','Script',fs.readFileSync('shortcuts/Synchroniser.js','utf8'));
const id='11111111-1111-4111-8111-111111111111';
function fixture(){const now=new Date();const a=new Date(now);a.setUTCHours(0,0,0,0);const b=new Date(+a+14*86400000);const events=[{uid:id,subject:'Maths',room:'A',teacher:'X',start:new Date(+a+8*3600000).toISOString(),end:new Date(+a+9*3600000).toISOString()}];const s={schema:1,complete:true,error:null,version:'v',checked_at:now.toISOString(),start:a.toISOString().slice(0,10),end:b.toISOString().slice(0,10),events};const existing=[];let output;let fail=false;
 class Event{static async between(){return [...existing]} save(){if(fail)throw Error('save');if(!existing.includes(this))existing.push(this)} remove(){existing.splice(existing.indexOf(this),1)}}
 class Request{constructor(){this.response={statusCode:200}}async loadJSON(){return s}}
 const call=()=>run({get:()=>JSON.stringify({url:'https://test.ts.net',token:'abc',calendar:'cal'})},Request,{forEvents:async()=>[{identifier:'cal',allowsContentModifications:true}]},Event,{setShortcutOutput:v=>output=v,complete(){}});
 return {s,existing,call,get output(){return output},setFail:()=>fail=true};}
test('ajout, mise à jour, pas de doublon, suppression',async()=>{const f=fixture();await f.call();assert.equal(f.existing.length,1);await f.call();assert.equal(f.existing.length,1);f.s.events[0].room='B';await f.call();assert.equal(f.existing[0].location,'B');f.s.events=[];await f.call();assert.equal(f.existing.length,0)});
test('réponse périmée ne supprime rien',async()=>{const f=fixture();await f.call();f.s.events=[];f.s.error='auth';await f.call();assert.equal(f.existing.length,1);assert.match(f.output,/Échec/)});
test('événement non géré préservé',async()=>{const f=fixture();f.existing.push({notes:'manuel'});await f.call();f.s.events=[];await f.call();assert.equal(f.existing.length,1)});
test('échec de création ne supprime pas les anciens',async()=>{const f=fixture();await f.call();f.s.events[0].uid='22222222-2222-4222-8222-222222222222';f.setFail();await f.call();assert.equal(f.existing.length,1);assert.match(f.output,/Échec/)});
