'use strict';
let assistantOwner=null, assistantBrief=null, assistantMessages=[], assistantBusy=false, assistantSequence=0;
function assistantPage(){
 if(assistantOwner!==user.id){assistantOwner=user.id;assistantBrief=null;assistantMessages=[];assistantBusy=false;assistantSequence++;}
 const b=assistantBrief;
 return `<section class="network-hero assistant-intro"><div class="eyebrow">ASK ANNAPURNA</div><h2>A clear next step for every rescue.</h2><p>Ask where your receiving NGO is, who is driving, whether pickup was recorded, or who acts next. Answers use records your account can access.</p><button class="button secondary" data-action="assistant-refresh">Refresh responsibilities</button></section><div class="assistant-layout"><section class="panel assistant-conversation" aria-labelledby="assistant-title"><h2 id="assistant-title">Your rescue assistant</h2><p class="hint">Read-only. Confirm actions in the rescue screen. A driver's position is the last shared update, not continuous GPS.</p><div class="assistant-prompts">${['What needs attention today?','Has it been picked up?','Where is the receiving NGO?','Where is the driver?','What should I do next?'].map(q=>`<button type="button" class="button secondary" data-action="assistant-prompt" data-question="${esc(q)}">${esc(q)}</button>`).join('')}</div><div id="assistant-messages" class="assistant-messages" role="log" aria-label="Conversation">${assistantMessagesHtml()}</div><form id="assistant-form"><label>Rescue context<select name="rescue_id"><option value="">Choose automatically only when unambiguous</option>${(b?.rescues||[]).map(r=>`<option value="${r.id}">#${r.id} · ${esc(r.title)} · ${friendly(r.status)}</option>`).join('')}</select></label><label>Your question<textarea name="question" maxlength="500" rows="3" placeholder="For example: Has rescue #12 been picked up?" required></textarea></label><label class="checkline"><input type="checkbox" name="cloud_consent" ${b?.provider.configured?'':'disabled'}>Use NVIDIA to interpret my question. I agree to send this question to NVIDIA; rescue records remain on this server.</label><p class="hint">${b?.provider.configured?`Optional cloud interpretation · separate application cap ${b.provider.daily_limit}/UTC day; provider quotas may be lower.`:'NVIDIA is not configured. Local record lookup works without an API key.'} No chat history is saved on the server. Avoid personal information in cloud questions.</p><div class="detail-actions"><button class="button primary" type="submit" ${assistantBusy?'disabled':''}>${assistantBusy?'Checking records…':'Ask assistant'}</button><button class="button secondary" type="button" data-action="assistant-clear">Clear conversation</button></div><p id="assistant-error" class="form-error" role="alert"></p></form></section><aside class="panel assistant-inbox"><h2>Next steps in your rescues</h2>${b?`<p class="hint">Read ${date(b.as_of)} · ${b.truncated?'Latest 100 rescues; older records omitted.':'Your authorized records.'}</p>${b.pending_reviews?`<div class="notice">${b.pending_reviews} pending ${user.role==='admin'?'human reviews':'listings awaiting human review'}.</div>`:''}${b.alerts.length?`<h3>Needs attention</h3>${b.alerts.map(a=>`<article class="assistant-task urgent"><strong>#${a.rescue_id} · ${esc(a.title)}</strong><p>${esc(a.message)}</p><button type="button" class="text-button" data-action="assistant-source" data-id="${a.rescue_id}">Open rescue record</button></article>`).join('')}`:''}${b.rescues.filter(r=>!['received','cancelled'].includes(r.status)).map(r=>`<article class="assistant-task"><strong>#${r.id} · ${esc(r.title)}</strong><p>${badge(r.status)}</p><p><b>${esc(r.next_actor)}</b>: ${esc(r.next_step)}</p><button type="button" class="text-button" data-action="assistant-source" data-id="${r.id}">Open rescue record</button></article>`).join('')||'<p>No active rescues in your workspace.</p>'}`:'<p>Loading your authorized records…</p>'}</aside></div>`;
}
function assistantMessagesHtml(){
 return assistantMessages.map(m=>`<article class="assistant-message ${m.kind==='question'?'question':'answer'}"><strong>${m.kind==='question'?'You':'ANNAPURNA'}</strong><p class="assistant-answer">${esc(m.text)}</p>${m.response?`<small>${esc(m.response.engine)} · Checked ${date(m.response.as_of)}</small>${m.response.warning?`<p class="notice">${esc(m.response.warning)}</p>`:''}<div class="detail-actions">${m.response.sources.map(s=>`<button type="button" class="text-button" data-action="assistant-source" data-id="${s.id}">Open ${esc(s.label)}</button>`).join('')}</div>`:''}</article>`).join('')||'<p class="hint">Try a suggested question, or choose a rescue and ask your own.</p>';
}
async function loadAssistant(){
 const owner=user.id,sequence=++assistantSequence;
 const oldForm=$('#assistant-form');
 const draft=oldForm?{question:oldForm.elements.question.value,rescue:oldForm.elements.rescue_id.value,consent:oldForm.elements.cloud_consent.checked}:null;
 const b=await api('/assistant/brief');
 if(user?.id!==owner||sequence!==assistantSequence)return;
 assistantOwner=owner;assistantBrief=b;
 if(view==='Ask ANNAPURNA'&&!assistantBusy){
  $('#content').innerHTML=assistantPage();
  if(draft){const f=$('#assistant-form');f.elements.question.value=draft.question;f.elements.rescue_id.value=draft.rescue;f.elements.cloud_consent.checked=draft.consent&&b.provider.configured;}
 }
}
async function askAssistant(f){
 if(assistantBusy)return;
 const question=f.elements.question.value.trim();if(!question)return;
 const owner=user.id;assistantBusy=true;
 const button=f.querySelector('[type="submit"]');button.disabled=true;button.textContent='Checking records…';
 const error=f.querySelector('#assistant-error');error.textContent='';
 const selected=f.elements.rescue_id.value;
 try{
  const r=await api('/assistant/ask',{question,rescue_id:selected?Number(selected):null,cloud:f.elements.cloud_consent.checked,cloud_consent:f.elements.cloud_consent.checked});
  if(user?.id!==owner)return;
  assistantMessages.push({kind:'question',text:question},{kind:'answer',text:r.answer,response:r});assistantMessages=assistantMessages.slice(-12);
  if(view==='Ask ANNAPURNA'){
   const box=$('#assistant-messages');box.innerHTML=assistantMessagesHtml();box.scrollTop=box.scrollHeight;
   f.elements.question.value='';
  }
 }catch(e){if(user?.id===owner&&f.isConnected)error.textContent=e.message;}
 finally{if(user?.id===owner){assistantBusy=false;if(f.isConnected){button.disabled=false;button.textContent='Ask assistant';}}}
}
async function assistantAction(b){
 switch(b.dataset.action){
 case 'assistant-open':dialog.close();view='Ask ANNAPURNA';mobile=false;render();await loadAssistant();{const f=$('#assistant-form');if(f){f.elements.rescue_id.value=b.dataset.id;f.elements.question.value='Has it been picked up?';f.elements.question.focus();}}break;
 case 'assistant-refresh':await loadAssistant();break;
 case 'assistant-prompt':{const f=$('#assistant-form');f.elements.question.value=b.dataset.question;f.elements.question.focus();break;}
 case 'assistant-clear':assistantMessages=[];$('#assistant-messages').innerHTML=assistantMessagesHtml();break;
 case 'assistant-source':await load(false);rescueDetail(Number(b.dataset.id));break;
 }
}

function resetAssistant(){assistantOwner=null;assistantBrief=null;assistantMessages=[];assistantBusy=false;assistantSequence++;}
