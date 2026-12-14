const {test}=require('node:test');const assert=require('node:assert/strict');const vm=require('node:vm');const fs=require('node:fs');
function context(){
 const c=vm.createContext({user:{id:1,role:'donor'},view:'Ask ANNAPURNA',esc:s=>String(s??'').replace(/[<>&"']/g,x=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[x])),friendly:s=>s,date:s=>s,badge:s=>s,console});
 vm.runInContext(fs.readFileSync('annapurna/static/assistant.js','utf8'),c);return c;
}
test('assistant renders an accessible form and honest no-key state',()=>{
 const c=context(),html=c.assistantPage();assert.match(html,/id="assistant-form"/);assert.match(html,/role="log"/);assert.match(html,/NVIDIA is not configured/);assert.match(html,/not continuous GPS/);assert.match(html,/cloud_consent" disabled/);
});
test('model and user strings render as escaped text, never executable HTML',()=>{
 const c=context();c.assistantPage();vm.runInContext('assistantMessages=[{kind:"answer",text:"<img src=x onerror=alert(1)>"}]',c);
 const html=c.assistantMessagesHtml();assert.match(html,/&lt;img/);assert.doesNotMatch(html,/<img/);
});
test('sign out or account switch clears conversation and source records',()=>{
 const c=context();c.assistantPage();vm.runInContext('assistantMessages=[{kind:"question",text:"PRIVATE"}];assistantBrief={rescues:[],provider:{configured:false}}',c);
 c.user={id:2,role:'driver'};assert.doesNotMatch(c.assistantPage(),/PRIVATE/);
 vm.runInContext('assistantMessages=[{kind:"question",text:"SECRET"}]',c);c.resetAssistant();assert.doesNotMatch(c.assistantPage(),/SECRET/);
});
test('answers cite only backend record links and declare fresh read time',()=>{
 const c=context();c.assistantPage();vm.runInContext('assistantMessages=[{kind:"answer",text:"Status",response:{engine:"local record lookup",as_of:"2026-12-14",sources:[{id:42,label:"Rescue #42"}]}}]',c);
 const html=c.assistantMessagesHtml();assert.match(html,/data-action="assistant-source" data-id="42"/);assert.match(html,/Checked 2026-12-14/);
});
test('late answers after a different account signs in are discarded',async()=>{
 const c=context();let resolve;c.api=()=>new Promise(r=>resolve=r);const error={textContent:''},button={};
 const f={elements:{question:{value:'status'},rescue_id:{value:'1'},cloud_consent:{checked:false}},querySelector:s=>s==='#assistant-error'?error:button,isConnected:true};
 const pending=c.askAssistant(f);c.user={id:2};resolve({answer:'OLD ACCOUNT DATA',sources:[]});await pending;
 assert.doesNotMatch(c.assistantMessagesHtml(),/OLD ACCOUNT DATA/);
});
test('workspace polling does not erase a question being typed',()=>{
 const src=fs.readFileSync('annapurna/static/app.js','utf8');assert.match(src,/view!==\s*'Ask ANNAPURNA'/);assert.match(src,/if\(typeof resetAssistant==='function'\)resetAssistant\(\)/);
});
