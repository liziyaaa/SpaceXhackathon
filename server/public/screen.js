const $=id=>document.getElementById(id)
const canvas=$('card'),ctx=canvas.getContext('2d'),screenBox=$('display')
const upright=matchMedia('(orientation:portrait)')
let vertical=upright.matches,current=null,checking=false,epoch=0,quiet,wake
function clearScreen(){
  screenBox.hidden=true
  current?.controller.abort();current=null
  ctx.clearRect(0,0,canvas.width,canvas.height)
  $('qr').removeAttribute('src');$('pin').textContent=$('ttl').textContent=''
}
function tick(){
  if(!current)return
  const seconds=Math.ceil((current.end-Date.now())/1000)
  if(seconds<=0){clearScreen();return}
  $('ttl').textContent=seconds+' s'
}
async function render(session){
  if(!session?.images)return
  const name=vertical?'portrait':'frame'
  const template=await getTemplate(name)
  if(session!==current||name!==(vertical?'portrait':'frame'))return
  tick();if(session!==current)return
  canvas.width=template.naturalWidth;canvas.height=template.naturalHeight
  ctx.drawImage(template,0,0)
  layouts[name].forEach((rect,i)=>drawPhoto(ctx,rect,{image:session.images[i],zoom:1,dx:0,dy:0}))
  screenBox.classList.toggle('portrait',vertical)
  $('pin').textContent=session.code;$('qr').src=session.qr
  screenBox.hidden=false
}
async function loadPhotos(session){
  const get=async side=>{
    const res=await fetch('/api/screen/'+session.key+'/'+side+'/',{cache:'no-store',signal:session.controller.signal})
    if(!res.ok)throw Error()
    const url=URL.createObjectURL(await res.blob())
    try{return await decodeImage(url)}finally{URL.revokeObjectURL(url)}
  }
  try{
    const images=await Promise.all(['entry','exit'].map(get))
    if(session!==current)return
    session.images=images
    await render(session)
  }catch{if(current===session)clearScreen()}
}
async function poll(){
  if(document.hidden||checking)return
  checking=true
  const started=Date.now(),id=epoch,seen=current?.key||''
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),5500)
  try{
    const response=await fetch('/api/screen/?seen='+seen,{cache:'no-store',signal:controller.signal})
    if(response.status===401){clearScreen();location.reload();return}
    if(!response.ok)throw Error()
    const data=await response.json()
    if(id!==epoch||document.hidden)return
    $('status').hidden=true
    if(!data.round)return clearScreen()
    if(data.round===seen)return
    clearScreen()
    const end=started+data.remainingMs
    if(!Number.isFinite(end)||end<=Date.now())return
    current={key:data.round,code:data.code,qr:'data:image/png;base64,'+data.qr,end,controller:new AbortController()}
    loadPhotos(current)
  }catch{if(id===epoch){clearScreen();$('status').hidden=false}}
  finally{clearTimeout(timeout);checking=false}
}
function rotate(value){
  vertical=value
  $('rotate').setAttribute('aria-pressed',String(vertical))
  getTemplate(vertical?'portrait':'frame').then(()=>render(current)).catch(()=>{vertical=screenBox.classList.contains('portrait')})
}
$('rotate').onclick=()=>rotate(!vertical)
if(!document.fullscreenEnabled)$('full').hidden=true
$('full').onclick=async()=>{
  if(document.fullscreenElement)await document.exitFullscreen()
  else await document.documentElement.requestFullscreen()
}
upright.onchange=e=>rotate(e.matches)
function controls(){
  document.body.classList.remove('quiet');clearTimeout(quiet)
  quiet=setTimeout(()=>{
    document.querySelector('details').open=false
    if(!document.activeElement.matches(':focus-visible'))document.activeElement.blur()
    document.body.classList.add('quiet')
  },5000)
}
for(const event of ['pointermove','pointerdown','keydown'])document.addEventListener(event,controls)
async function keepAwake(){
  if(!navigator.wakeLock||document.hidden||wake&&!wake.released)return
  try{wake=await navigator.wakeLock.request('screen')}catch{}
}
function suspend(){epoch++;clearScreen()}
document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();else{poll();keepAwake()}})
window.addEventListener('pagehide',suspend)
window.addEventListener('pageshow',()=>{poll();keepAwake()})
window.addEventListener('online',poll)
window.addEventListener('offline',suspend)
controls();rotate(vertical);poll();setInterval(poll,1600);setInterval(tick,150)
