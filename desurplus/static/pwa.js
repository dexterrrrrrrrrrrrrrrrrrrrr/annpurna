'use strict';
(()=>{
 let installPrompt=null;
 const dialog=document.querySelector('#install-dialog'),install=document.querySelector('#install-native'),status=document.querySelector('#install-status');
 const standalone=()=>matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
 const refresh=()=>{install.hidden=!installPrompt||standalone();status.textContent=standalone()?'ANNAPURNA is already running as an installed app.':'Install from your browser. The same account works across devices. Internet is required for operations.'};
 window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installPrompt=e;refresh()});
 window.addEventListener('appinstalled',()=>{installPrompt=null;refresh()});
 document.addEventListener('click',async e=>{
  if(e.target.closest('[data-install]')){refresh();dialog.showModal()}
  if(e.target.closest('#install-close'))dialog.close();
  if(e.target.closest('#install-native')&&installPrompt){const prompt=installPrompt;installPrompt=null;refresh();try{await prompt.prompt();await prompt.userChoice}catch{status.textContent='Use your browser menu to install ANNAPURNA.'}refresh()}
 });
 const connection=()=>{document.querySelector('#connection-notice').hidden=navigator.onLine};
 window.addEventListener('online',connection);window.addEventListener('offline',connection);connection();
 if('serviceWorker' in navigator&&window.isSecureContext){window.addEventListener('load',()=>navigator.serviceWorker.register('/sw.js',{scope:'/',updateViaCache:'none'}).catch(()=>{status.textContent='App installation support could not load. You can still use the website online.'}))}
 refresh();
})();
