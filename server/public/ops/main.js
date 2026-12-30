const el=id=>document.getElementById(id)
const days=[
  {rides:[8,14,25,21,18,28,36,42,30,14],games:[96,48,36],completed:165,expired:11},
  {rides:[6,11,22,17,15,20,33,26,19,9],games:[62,42,24],completed:115,expired:8}
]
let current=0
function paint(i){
  current=i
  document.querySelectorAll('.range').forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)))
  const d=days[i], sum=xs=>xs.reduce((a,b)=>a+b,0)
  el('total').textContent=sum(d.rides)
  el('started').textContent=sum(d.games)
  el('completed').textContent=d.completed+' 局完成'
  el('expired').textContent=d.expired+' 局超时 · '+(sum(d.games)-d.completed-d.expired)+' 局取消'
  el('rate').textContent=(100*d.completed/sum(d.games)).toFixed(1)+'%'
  const high=Math.max(...d.rides)
  el('bars').replaceChildren()
  d.rides.forEach((value,h)=>{
    const bar=document.createElement('button'), fill=document.createElement('div')
    const title=(h+9)+' 时 · '+value+' 人次'
    bar.setAttribute('aria-label',title)
    fill.style.height=value/high*100+'%'
    bar.append(fill);el('bars').append(bar)
    bar.onclick=()=>{
      for(const b of el('bars').children)b.setAttribute('aria-pressed',String(bar===b))
      el('point').textContent=(value===high?'峰值 ':'')+title
    }
  })
  el('bars').children[d.rides.indexOf(high)].click()
  el('games').replaceChildren(...d.games.map((n,k)=>{
    const game=document.createElement('div')
    game.className='game'
    const label=document.createElement('span'),count=document.createElement('b')
    label.textContent=['划拳','嘴硬挑战','捣蛋机'][k]
    count.textContent=n+' 局'
    const track=document.createElement('div'), fill=document.createElement('div')
    track.className='track'
    fill.style.width=n/sum(d.games)*100+'%'
    track.append(fill);game.append(label,track,count)
    return game
  }))
}
document.querySelectorAll('.range').forEach((b,i)=>b.onclick=()=>paint(i))
let latest=0
async function sync(){
  const stamp=++latest
  el('refresh').setAttribute('aria-busy','true')
  try{
    const res=await fetch('/api/overview/',{cache:'no-store',signal:AbortSignal.timeout?.(6000)})
    if(stamp!==latest)return
    if(res.status===401){el('content').hidden=true;location.replace('/ops/');return}
    if(!res.ok) throw Error()
    const {created,claimed}=await res.json()
    if(stamp!==latest)return
    el('created').textContent=created
    el('claimed').textContent=claimed
    el('pct').textContent=created?(claimed/created*100).toFixed(1)+'%':'—'
    el('sync').textContent='更新于 '+new Date().toLocaleTimeString('zh-CN',{hour12:false})
    el('content').hidden=false;el('status').hidden=true
  }catch{
    if(stamp!==latest)return
    el('sync').textContent='无法连接服务'
    el('content').hidden=true;el('status').hidden=false
  }finally{
    if(stamp===latest)el('refresh').setAttribute('aria-busy','false')
  }
}
paint(current);sync()
el('refresh').onclick=sync
window.addEventListener('online',sync)
window.addEventListener('offline',sync)
window.addEventListener('pagehide',()=>{++latest;el('content').hidden=true})
window.addEventListener('pageshow',e=>{if(e.persisted)sync()})
document.addEventListener('visibilitychange',()=>{if(!document.hidden)sync()})
setInterval(()=>{if(!document.hidden)sync()},15000)
if('serviceWorker' in navigator) navigator.serviceWorker.register('/ops/sw.js',{scope:'/ops/'})
