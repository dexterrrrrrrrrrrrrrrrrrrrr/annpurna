/* Optional browser speech. Never submits, saves, or records audio automatically. */
(()=>{
 let recognition=null,epoch=0;
 const stop=()=>{epoch++;if(recognition){recognition.abort();recognition=null}if(window.speechSynthesis)window.speechSynthesis.cancel()};
 const mount=()=>{
  const input=document.querySelector('#intake-text');
  if(!input){if(recognition)stop();return}
  if(document.querySelector('#kitchen-voice'))return;
  const box=document.createElement('div');box.id='kitchen-voice';box.className='notice';
  box.innerHTML='<div class="actions"><button type="button" class="secondary" id="voice-question">Read question aloud</button><button type="button" class="secondary" id="voice-start">Speak your answer</button><button type="button" class="secondary" id="voice-stop">Stop voice</button></div><p id="voice-status" role="status">Speak in English or Hinglish using numeric counts. Review the text, then press Send. Saving still needs your confirmation.</p><small>No paid API is used by ANNAPURNA. Your browser may send audio to its speech provider and may require internet. Audio is not stored by ANNAPURNA.</small>';
  input.closest('form').insertBefore(box,input.closest('form').firstChild);
  const status=box.querySelector('#voice-status'),Constructor=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!Constructor){box.querySelector('#voice-start').disabled=true;status.textContent='Voice recognition is unavailable in this browser. Use your keyboard microphone or type your answer.'}
  if(!window.speechSynthesis)box.querySelector('#voice-question').disabled=true;
  box.querySelector('#voice-stop').onclick=()=>{stop();status.textContent='Voice stopped. Review or type your answer.'};
  box.querySelector('#voice-question').onclick=()=>{
   stop();const messages=document.querySelectorAll('#intake-transcript .from-assistant p');const question=messages[messages.length-1]?.textContent;
   if(!question){status.textContent='No question is available yet.';return}
   const speech=new SpeechSynthesisUtterance(question);speech.lang='en-IN';speech.rate=.9;window.speechSynthesis.speak(speech);status.textContent='Reading the latest assistant question.';
  };
  box.querySelector('#voice-start').onclick=()=>{
   stop();if(!window.isSecureContext){status.textContent='Voice needs HTTPS. Open the secure ANNAPURNA website.';return}
   const token=epoch,uid=typeof user!=='undefined'?user?.id:null,original=input.value;
   const r=new Constructor();recognition=r;r.lang='en-IN';r.continuous=false;r.interimResults=false;
   r.onresult=e=>{if(epoch!==token||!input.isConnected||user?.id!==uid)return;const text=Array.from(e.results).filter(x=>x.isFinal).map(x=>x[0].transcript).join(' ');input.value=(original+' '+text).trim().slice(0,800);input.dispatchEvent(new Event('input',{bubbles:true}));status.textContent='Speech added. Check the numbers and press Send when correct.'};
   r.onerror=e=>{if(epoch!==token)return;status.textContent=({'not-allowed':'Microphone access was denied. Allow it in browser settings, or type your answer.','no-speech':'No speech detected. Try again or type your answer.','audio-capture':'No microphone is available. Type your answer.','network':'Speech service could not connect. Try your keyboard microphone or type instead.'})[e.error]||'Voice recognition could not complete. Please type your answer.'};
   r.onend=()=>{if(recognition===r)recognition=null};
   try{r.start();status.textContent='Listening… Tap Stop voice to cancel.'}catch{recognition=null;status.textContent='Microphone could not start. Try again or type.'}
  };
 };
 new MutationObserver(mount).observe(document.querySelector('#app'),{childList:true,subtree:true});
 document.addEventListener('click',e=>{if(e.target.closest('[data-action="nav"],[data-action="logout"],#intake-save'))stop()},true);
 document.addEventListener('submit',e=>{if(e.target.id==='intake-message')stop()},true);
 window.addEventListener('pagehide',stop);document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});mount();
})();
