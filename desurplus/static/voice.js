/* Optional browser speech. Never submits, saves, or records audio automatically. */
(()=>{
 let recognition=null,epoch=0,language='en-IN',voiceURI='';
 const questions={
 'en-IN':['Which completed day? Enter YYYY-MM-DD or say yesterday.','How many meal portions did you prepare?','How many meal portions were consumed?','How many people visited?','How much rainfall, in millimetres?','What was the event multiplier? A normal day is 1.','Was it a holiday? Say yes or no.','Review the values and confirm Save record and CSV.'],
 'hi-IN':['किस पूरे हो चुके दिन का रिकॉर्ड है? तारीख लिखें या कल कहें।','कितने भोजन तैयार किए थे?','कितने भोजन खाए या परोसे गए?','कितने लोग आए थे?','कितनी बारिश हुई, मिलीमीटर में?','कार्यक्रम का गुणक कितना था? सामान्य दिन के लिए 1 कहें।','क्या उस दिन छुट्टी थी? हाँ या नहीं कहें।','जानकारी जाँचें और Save record & CSV दबाकर पुष्टि करें।'],
 'kn-IN':['ಯಾವ ಪೂರ್ಣಗೊಂಡ ದಿನದ ದಾಖಲೆ? ದಿನಾಂಕ ಬರೆಯಿರಿ ಅಥವಾ ನಿನ್ನೆ ಎಂದು ಹೇಳಿ.','ಎಷ್ಟು ಊಟಗಳನ್ನು ತಯಾರಿಸಿದ್ದೀರಿ?','ಎಷ್ಟು ಊಟಗಳನ್ನು ಸೇವಿಸಲಾಯಿತು?','ಎಷ್ಟು ಜನರು ಬಂದಿದ್ದರು?','ಮಳೆ ಎಷ್ಟು ಮಿಲಿಮೀಟರ್ ಆಗಿತ್ತು?','ಕಾರ್ಯಕ್ರಮದ ಗುಣಕ ಎಷ್ಟು? ಸಾಮಾನ್ಯ ದಿನಕ್ಕೆ 1 ಹೇಳಿ.','ಆ ದಿನ ರಜೆ ಇತ್ತೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಎಂದು ಹೇಳಿ.','ಮಾಹಿತಿ ಪರಿಶೀಲಿಸಿ Save record & CSV ಒತ್ತಿ ದೃಢೀಕರಿಸಿ.']};
 const question=()=>{const draft=typeof intakeData!=='undefined'?intakeData?.draft||{}:{};const keys=['day','prepared','consumed','footfall','rain_mm','event_scale','holiday'];let i=keys.findIndex(k=>!Object.hasOwn(draft,k));return questions[language][i<0?7:i]};
 const stop=()=>{epoch++;if(recognition){recognition.abort();recognition=null}if(window.speechSynthesis)window.speechSynthesis.cancel()};
 const mount=()=>{
  const input=document.querySelector('#intake-text');
  if(!input){if(recognition)stop();return}
  if(document.querySelector('#kitchen-voice'))return;
  const box=document.createElement('div');box.id='kitchen-voice';box.className='notice';
  box.innerHTML='<label>Assistant language / भाषा / ಭಾಷೆ<select id="voice-language"><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option><option value="kn-IN">ಕನ್ನಡ</option></select></label><label>Device voice<select id="voice-picker"></select></label><p id="voice-prompt"></p><div class="actions"><button type="button" class="secondary" id="voice-question">Read question aloud</button><button type="button" class="secondary" id="voice-start">Speak your answer</button><button type="button" class="secondary" id="voice-stop">Stop voice</button></div><p id="voice-status" role="status">Choose English, Hindi or Kannada. Use numeric counts. Review the text, then press Send. Saving still needs your confirmation.</p><small>No paid API is used by ANNAPURNA. Your browser may send audio to its speech provider and may require internet. Audio is not stored by ANNAPURNA.</small>';
  input.closest('form').insertBefore(box,input.closest('form').firstChild);
  const lang=box.querySelector('#voice-language'),picker=box.querySelector('#voice-picker');lang.value=language;
  const voices=()=>window.speechSynthesis?.getVoices?.()||[];
  const fill=()=>{const options=voices().filter(v=>v.lang.toLowerCase().startsWith(language.slice(0,2))).sort((a,b)=>Number(/natural|neural|premium|enhanced/i.test(b.name))-Number(/natural|neural|premium|enhanced/i.test(a.name)));picker.innerHTML='';for(const v of options){const o=document.createElement('option');o.value=v.voiceURI;o.textContent=v.name+' ('+v.lang+')';picker.append(o)}if(options.some(v=>v.voiceURI===voiceURI))picker.value=voiceURI;else voiceURI=options[0]?.voiceURI||'';box.querySelector('#voice-prompt').textContent=question();};
  lang.onchange=()=>{stop();language=lang.value;voiceURI='';fill()};picker.onchange=()=>{stop();voiceURI=picker.value};window.speechSynthesis?.addEventListener?.('voiceschanged',fill,{once:true});fill();
  const status=box.querySelector('#voice-status'),Constructor=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!Constructor){box.querySelector('#voice-start').disabled=true;status.textContent='Voice recognition is unavailable in this browser. Use your keyboard microphone or type your answer.'}
  if(!window.speechSynthesis)box.querySelector('#voice-question').disabled=true;
  box.querySelector('#voice-stop').onclick=()=>{stop();status.textContent='Voice stopped. Review or type your answer.'};
  box.querySelector('#voice-question').onclick=()=>{
   stop();const prompt=question();
   if(!prompt){status.textContent='No question is available yet.';return}
   const speech=new SpeechSynthesisUtterance(prompt);speech.lang=language;speech.rate=.95;const selected=voices().find(v=>v.voiceURI===voiceURI);if(!selected){status.textContent='No matching voice is installed for this language. Add a device voice in accessibility or speech settings; you can still read the question and dictate.';return}speech.voice=selected;window.speechSynthesis.speak(speech);status.textContent='Reading the latest assistant question.';
  };
  box.querySelector('#voice-start').onclick=()=>{
   stop();if(!window.isSecureContext){status.textContent='Voice needs HTTPS. Open the secure ANNAPURNA website.';return}
   const token=epoch,uid=typeof user!=='undefined'?user?.id:null,original=input.value;
   const r=new Constructor();recognition=r;r.lang=language;r.continuous=false;r.interimResults=false;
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
