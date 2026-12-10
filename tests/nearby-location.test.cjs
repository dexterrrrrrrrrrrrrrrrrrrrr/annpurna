'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function setup(position,error){
 const status={textContent:''},results={innerHTML:'old area restaurants'},errors={textContent:'old error',className:'form-error'};
 const form={isConnected:true,elements:{lat:{value:'12'},lng:{value:'77'},address:{value:''},radius_km:{value:'3'}},querySelector:()=>status};
 const calls=[];
 const context=vm.createContext({window:{isSecureContext:true},navigator:{geolocation:{getCurrentPosition(ok,fail,opts){calls.push(opts);error?fail(error):ok(position);}}},document:{addEventListener(){}},$:(id)=>({'#community-results':results,'#discovery-error':errors}[id]),communityResults:()=>'<empty results>',Number,Math,Promise,Error,setTimeout,clearTimeout});
 vm.runInContext(fs.readFileSync('annapurna/static/community.js','utf8'),context);
 // Avoid fixture data for community cards; only test location state and external-call boundaries.
 vm.runInContext("communityResults=()=>'<empty results>';discovery={places:[{name:'old area'}]}",context);
 return {context,form,status,results,errors,calls};
}
test('one-shot location fills center, clears stale leads, and makes no discovery request',async()=>{
 const s=setup({coords:{latitude:13.123456,longitude:77.654321,accuracy:42.1}});
 await s.context.locateNearby(s.form);
 assert.equal(s.form.elements.lat.value,'13.12346');assert.equal(s.form.elements.lng.value,'77.65432');
 assert.match(s.status.textContent,/accuracy ±43 m/);assert.match(s.status.textContent,/confirm map search permission/);
 assert.equal(s.results.innerHTML,'<empty results>');assert.equal(s.errors.textContent,'');
 assert.equal(s.calls.length,1);assert.equal(s.calls[0].timeout,15000);
 assert.equal(vm.runInContext('discovery',s.context),null);
});
for(const [code,message] of [[1,/permission was denied/],[2,/unavailable/],[3,/timed out/]])test('location failure '+code+' preserves manual search',async()=>{
 const s=setup(null,{code});await assert.rejects(s.context.locateNearby(s.form),message);
 assert.equal(s.form.elements.lat.value,'12');assert.match(s.status.textContent,/search for your town/i);
});
test('insecure origin and unavailable geolocation fail without prompting',async()=>{
 const s=setup();s.context.window.isSecureContext=false;await assert.rejects(s.context.locateNearby(s.form),/HTTPS/);assert.equal(s.calls.length,0);
 s.context.window.isSecureContext=true;s.context.navigator.geolocation=null;await assert.rejects(s.context.locateNearby(s.form),/does not support/);
});
test('invalid coordinates are rejected and navigation ignores a late result',async()=>{
 const s=setup({coords:{latitude:NaN,longitude:77,accuracy:5}});await assert.rejects(s.context.locateNearby(s.form),/invalid coordinates/);
 const t=setup({coords:{latitude:13,longitude:77,accuracy:5}});t.form.isConnected=false;await t.context.locateNearby(t.form);assert.equal(t.form.elements.lat.value,'12');
});

test('a delayed location cannot overwrite a manually selected landmark',async()=>{
 const s=setup();let success;
 s.context.navigator.geolocation.getCurrentPosition=ok=>{success=ok;};
 const pending=s.context.locateNearby(s.form);
 s.context.setNearbyLocation(s.form,15,75,'Chosen landmark');
 success({coords:{latitude:13,longitude:77,accuracy:4}});await pending;
 assert.equal(s.form.elements.lat.value,'15.00000');assert.match(s.status.textContent,/Chosen landmark/);
});
test('own deadline handles an unanswered browser permission prompt',async()=>{
 const s=setup();let deadline;
 s.context.setTimeout=fn=>{deadline=fn;return 1;};s.context.clearTimeout=()=>{};
 s.context.navigator.geolocation.getCurrentPosition=()=>{};
 const pending=s.context.locateNearby(s.form);deadline();
 await assert.rejects(pending,/timed out/);assert.equal(s.form.elements.lat.value,'12');
});
