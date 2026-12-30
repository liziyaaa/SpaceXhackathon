const el=id=>document.getElementById(id)
let latest=0
async function sync(){
  const stamp=++latest
  el('refresh').setAttribute('aria-busy','true')
  try{
    const res=await fetch('/api/overview/',{cache:'no-store',signal:AbortSignal.timeout?.(6000)})
    if(stamp!==latest)return
    if(res.status===401){el('content').hidden=true;location.replace('/ops/');return}
    if(!res.ok)throw Error()
    const {created,claimed,saved}=await res.json()
    if(stamp!==latest)return
    el('created').textContent=created;el('claimed').textContent=claimed;el('saved').textContent=saved
    el('pct').textContent=created?(claimed/created*100).toFixed(1)+'%':'—'
    el('sync').textContent='更新于 '+new Date().toLocaleTimeString('zh-CN',{hour12:false})
    el('content').hidden=false;el('status').hidden=true
  }catch{
    if(stamp!==latest)return
    el('content').hidden=true;el('status').hidden=false
  }finally{
    if(stamp===latest)el('refresh').setAttribute('aria-busy','false')
  }
}
sync()
el('refresh').onclick=sync
window.addEventListener('online',sync)
window.addEventListener('offline',sync)
window.addEventListener('pagehide',()=>{++latest;el('content').hidden=true})
window.addEventListener('pageshow',e=>{if(e.persisted)sync()})
document.addEventListener('visibilitychange',()=>{if(!document.hidden)sync()})
setInterval(()=>{if(!document.hidden)sync()},15000)
if('serviceWorker' in navigator)navigator.serviceWorker.register('/ops/sw.js',{scope:'/ops/'})
