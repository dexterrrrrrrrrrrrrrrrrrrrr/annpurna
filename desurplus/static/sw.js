/* Only public offline help is stored. Never cache authenticated pages, API, GPS,
   CSV, photos or mutations; never queue handoffs for later submission. */
'use strict';
const OFFLINE_CACHE='annapurna-public-offline-v1';
const OFFLINE_FILES=['/static/offline.html','/static/offline.css'];
self.addEventListener('install',event=>{event.waitUntil(caches.open(OFFLINE_CACHE).then(cache=>cache.addAll(OFFLINE_FILES)))});
self.addEventListener('activate',event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('annapurna-public-offline-')&&k!==OFFLINE_CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/')||url.pathname==='/health')return;
 if(request.mode==='navigate'){
  event.respondWith(fetch(request).catch(async()=>await caches.match('/static/offline.html')||Response.error()));
 }else if(OFFLINE_FILES.includes(url.pathname)){
  event.respondWith(caches.match(request).then(cached=>cached||fetch(request)));
 }
});
