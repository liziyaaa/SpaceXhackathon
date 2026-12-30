const cacheName='slide-ops-static-v5'
const shell=['/ops/offline.html','/ops/main.css','/ops/main.js','/ops/app.webmanifest','/ops/icon-192.png','/ops/icon-512.png','/ops/icon-180.png','/brand.svg','/night.png','/dusk.png','/sky.css','/sky.js','/swim.png','/cloud0.png','/cloud1.png','/cloud2.png']
self.addEventListener('install',e=>e.waitUntil(caches.open(cacheName).then(c=>c.addAll(shell)).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const k of await caches.keys())if(k.startsWith('slide-ops-static-')&&k!==cacheName)await caches.delete(k)
  await self.clients.claim()
})()))
self.addEventListener('fetch',e=>{
  const url=new URL(e.request.url)
  if(e.request.method==='GET'&&e.request.mode==='navigate'&&url.origin===self.location.origin&&url.pathname==='/ops/board/'){
    e.respondWith(fetch(e.request).catch(()=>caches.match('/ops/offline.html')))
    return
  }
  if(e.request.method!=='GET'||url.origin!==self.location.origin||!shell.includes(url.pathname))return
  if(url.search&&url.search!=='?v=5')return
  e.respondWith(caches.open(cacheName).then(async c=>(await c.match(url.pathname))||fetch(e.request)))
})
