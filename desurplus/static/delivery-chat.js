'use strict';
let deliveryLanguage='en',deliveryEpoch=0;
const deliveryLabels={
 en:{title:'Delivery assistant',intro:'Ask about dispatch, delivery or your driver. Each reply checks your organization’s latest records.',choose:'Choose a rescue',question:'Your question',send:'Check delivery',quick:['Has the food been dispatched?','Where is the driver?','What is the delivery status?'],map:'View last shared location on OpenStreetMap',checked:'Records checked',wait:'Checking delivery records…',error:'Could not check delivery. Please try again.'},
 hi:{title:'डिलीवरी सहायक',intro:'भोजन रवाना हुआ या नहीं, डिलीवरी और ड्राइवर के बारे में पूछें। हर जवाब आपके संगठन के नवीनतम रिकॉर्ड से मिलता है।',choose:'डिलीवरी चुनें',question:'आपका सवाल',send:'स्थिति जाँचें',quick:['क्या भोजन रवाना हो गया?','ड्राइवर कहाँ है?','डिलीवरी की स्थिति क्या है?'],map:'OpenStreetMap पर आखिरी साझा स्थान देखें',checked:'रिकॉर्ड जाँचे गए',wait:'डिलीवरी रिकॉर्ड जाँच रहे हैं…',error:'स्थिति जाँची नहीं जा सकी। फिर कोशिश करें।'},
 kn:{title:'ವಿತರಣಾ ಸಹಾಯಕ',intro:'ಆಹಾರ ರವಾನೆ, ವಿತರಣೆ ಅಥವಾ ಚಾಲಕರ ಬಗ್ಗೆ ಕೇಳಿ. ಪ್ರತಿ ಉತ್ತರ ನಿಮ್ಮ ಸಂಸ್ಥೆಯ ಇತ್ತೀಚಿನ ದಾಖಲೆಗಳನ್ನು ಪರಿಶೀಲಿಸುತ್ತದೆ.',choose:'ವಿತರಣೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ',question:'ನಿಮ್ಮ ಪ್ರಶ್ನೆ',send:'ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಿ',quick:['ಆಹಾರ ರವಾನೆಯಾಗಿದೆಯೇ?','ಚಾಲಕರು ಎಲ್ಲಿದ್ದಾರೆ?','ವಿತರಣೆಯ ಸ್ಥಿತಿ ಏನು?'],map:'OpenStreetMap ನಲ್ಲಿ ಕೊನೆಯದಾಗಿ ಹಂಚಿಕೊಂಡ ಸ್ಥಳ ನೋಡಿ',checked:'ದಾಖಲೆ ಪರಿಶೀಲಿಸಿದ ಸಮಯ',wait:'ವಿತರಣೆಯ ದಾಖಲೆಗಳನ್ನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ…',error:'ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.'}
};
function renderDeliveryChat(){
 const t=deliveryLabels[deliveryLanguage];deliveryEpoch++;
 $('#content').insertAdjacentHTML('beforeend',`<section class="card delivery-chat" lang="${deliveryLanguage}"><div class="row"><h2>${t.title}</h2><label>Language / भाषा / ಭಾಷೆ<select id="delivery-language"><option value="en">English</option><option value="hi">हिन्दी</option><option value="kn">ಕನ್ನಡ</option></select></label></div><p class="muted">${t.intro}</p><label>${t.choose}<select id="delivery-shipment"><option value="">—</option>${state.shipments.map(x=>`<option value="${x.id}">#${x.id} · ${esc(x.title)}</option>`).join('')}</select></label><div class="delivery-prompts">${t.quick.map((q,i)=>`<button type="button" class="secondary" data-delivery-prompt="${i}">${q}</button>`).join('')}</div><div id="delivery-log" role="log" aria-live="polite" aria-relevant="additions"></div><form id="delivery-question"><label>${t.question}<input id="delivery-text" required maxlength="500" autocomplete="off" placeholder="${t.quick[0]}"></label><button>${t.send}</button></form></section>`);
 $('#delivery-language').value=deliveryLanguage;
 if(state.shipments.length===1)$('#delivery-shipment').value=state.shipments[0].id;
 deliveryAsk(t.quick[2]);
}
async function deliveryAsk(message){
 const root=$('.delivery-chat');if(!root||root.getAttribute('aria-busy')==='true')return;
 const uid=user.id,epoch=deliveryEpoch,t=deliveryLabels[deliveryLanguage],log=$('#delivery-log');
 const add=(text,cls)=>{let p=document.createElement('p');p.className='delivery-bubble '+cls;p.textContent=text;log.append(p);return p};
 add(message,'delivery-user');let reply=add(t.wait,'delivery-reply');root.setAttribute('aria-busy','true');root.querySelectorAll('button,input,select').forEach(x=>x.disabled=true);
 try{
  const data=await api('/delivery-assistant',{language:deliveryLanguage,shipment_id:+$('#delivery-shipment').value||null,message});
  if(user?.id!==uid||page!=='Delivery assistant'||epoch!==deliveryEpoch)return;
  reply.textContent=data.text;
  if(data.location){let loc=data.location;let a=document.createElement('a');a.textContent=t.map+' ↗';a.href=`https://www.openstreetmap.org/?mlat=${loc.lat}&mlon=${loc.lng}#map=16/${loc.lat}/${loc.lng}`;a.target='_blank';a.rel='noreferrer';reply.append(document.createElement('br'),a,document.createElement('br'),new Date(loc.at*1000).toLocaleString(deliveryLanguage==='kn'?'kn-IN':deliveryLanguage==='hi'?'hi-IN':'en-IN'));}
  let small=document.createElement('small');small.textContent=t.checked+': '+new Date(data.at*1000).toLocaleString();reply.append(document.createElement('br'),small);
  $('#delivery-text').value='';
 }catch(e){
  const errors={
   en:{401:'Your session has expired. Sign in again.',403:'Access was denied. Refresh the page and try again; your account may need administrator verification.',404:'This delivery is no longer available to your organization. Refresh the page.'},
   hi:{401:'आपका सत्र समाप्त हो गया है। फिर से साइन इन करें।',403:'अनुमति नहीं मिली। पेज रिफ्रेश करें; खाते का व्यवस्थापक सत्यापन आवश्यक हो सकता है।',404:'यह डिलीवरी आपके संगठन के लिए उपलब्ध नहीं है। पेज रिफ्रेश करें।'},
   kn:{401:'ನಿಮ್ಮ ಅವಧಿ ಮುಗಿದಿದೆ. ಮತ್ತೆ ಸೈನ್ ಇನ್ ಮಾಡಿ.',403:'ಪ್ರವೇಶ ನಿರಾಕರಿಸಲಾಗಿದೆ. ಪುಟವನ್ನು ನವೀಕರಿಸಿ; ಖಾತೆಗೆ ನಿರ್ವಾಹಕರ ಪರಿಶೀಲನೆ ಬೇಕಾಗಬಹುದು.',404:'ಈ ವಿತರಣೆ ನಿಮ್ಮ ಸಂಸ್ಥೆಗೆ ಲಭ್ಯವಿಲ್ಲ. ಪುಟವನ್ನು ನವೀಕರಿಸಿ.'}
  };
  reply.textContent=errors[deliveryLanguage][e.status]||t.error;
 }
 finally{root.removeAttribute('aria-busy');root.querySelectorAll('button,input,select').forEach(x=>x.disabled=false);log.scrollTop=log.scrollHeight;}
}
document.addEventListener('submit',e=>{if(e.target.id!=='delivery-question')return;e.preventDefault();const q=$('#delivery-text').value.trim();if(q)deliveryAsk(q)});
document.addEventListener('click',e=>{const b=e.target.closest('[data-delivery-prompt]');if(b)deliveryAsk(deliveryLabels[deliveryLanguage].quick[+b.dataset.deliveryPrompt])});
document.addEventListener('change',e=>{if(e.target.id==='delivery-language'){deliveryLanguage=e.target.value;body()}if(e.target.id==='delivery-shipment')deliveryAsk(deliveryLabels[deliveryLanguage].quick[2])});
