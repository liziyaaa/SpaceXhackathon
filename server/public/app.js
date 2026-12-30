const $ = id => document.getElementById(id)
const error = e => { $('error').textContent = e.message || '暂时无法连接' }
const show = id => $(id).hidden=false
const hide = id => $(id).hidden=true
async function api(path, payload) {
  const options={cache:'no-store'}
  if (payload) {
    options.method='POST'
    const cookie=location.protocol==='https:'?'__Host-sxcsrf=':'slide_csrf_'+location.port+'='
    options.headers={'X-CSRFToken':document.cookie.split('; ').find(c=>c.startsWith(cookie))?.slice(cookie.length)||''}
    options.body=payload instanceof FormData ? payload : new URLSearchParams(payload)
  }
  const response=await fetch('/api/'+path+'/',options)
  const data=await response.json().catch(()=>({error:'服务暂时不可用，请重试'}))
  if (!response.ok) throw Object.assign(new Error(data.error),{status:response.status})
  return data
}
async function home(){
  const code=$('code'), boxes=[...document.querySelectorAll('.digits span')]
  function paint(){
    code.value=code.value.normalize('NFKC').replace(/[^0-9]/g,'').slice(0,4)
    boxes.forEach((box,i)=>{
      box.textContent=code.value[i]||''
      box.classList.toggle('cursor',i===Math.min(code.selectionStart,3))
    })
  }
  code.oninput=()=>{paint();$('error').textContent=''}
  code.onfocus=code.onkeyup=paint
  code.onclick=()=>{code.setSelectionRange(code.value.length,code.value.length);paint()}
  window.addEventListener('pageshow',paint)
  $('about').onclick=()=>$('story').showModal()
  $('story').onclick=e=>{if(e.target===$('story'))$('story').close()}
  $('codeForm').onsubmit=async e=>{
    e.preventDefault()
    if(code.value.length!==4){error(new Error('请输入四位取图码'));code.focus();return}
    $('claim').disabled=true
    $('error').textContent=''
    try{
      const result=await api('code',{code:code.value})
      code.value='';paint()
      location.href='/take/#open='+result.round
    }catch(e){error(e);code.focus();code.select()}
    finally{$('claim').disabled=false}
  }
}
async function admin(){
  await api('desk')
  let round='', seen='', timer, polling=false, busy=false
  function clearCode(){
    clearInterval(timer)
    round=''
    hide('issued');show('request')
    $('pin').textContent='····'
    $('qr').removeAttribute('src')
    $('simulate').removeAttribute('href')
  }
  function display(key,result){
    clearCode()
    if(!result.seconds)return
    round=key
    $('error').textContent=''
    hide('request');show('issued')
    $('pin').textContent=result.code
    $('qr').src='data:image/png;base64,'+result.qr
    $('simulate').href=result.link
    const end=Date.now()+result.seconds*1000
    function tick(){
      const t=Math.ceil((end-Date.now())/1000)
      if(t<=0)return clearCode()
      $('ttl').textContent='二维码还剩 '+t+' 秒'
    }
    timer=setInterval(tick,500);tick()
  }
  async function poll(){
    if(polling||busy||document.hidden)return
    polling=true
    try{
      const response=await fetch('/api/screen/?seen='+seen,{cache:'no-store'})
      if(response.status===401){clearCode();location.reload();return}
      if(!response.ok)throw Error()
      const data=await response.json()
      if(busy)return
      if(data.round && data.round!==seen){
        seen=data.round;display(seen,data);sync()
      }else if(!data.round && round && round===seen)clearCode()
    }catch{ $('sync').textContent='暂时无法连接服务' }
    finally{polling=false}
  }
  $('dismiss').onclick=clearCode
  $('issue').onclick=async()=>{
    busy=true;$('issue').disabled=true
    try{
      const key=crypto.randomUUID()
      display(key,await api('issue',{round:key,agree:'yes'}))
      sync()
    }catch(e){error(e)}finally{busy=false;$('issue').disabled=false}
  }
  $('cancel').onclick=async()=>{
    if(!round||!confirm('删除本局相册并停用取图码？'))return
    busy=true
    try{
      await api('cancel',{round})
      clearCode()
    }catch(e){error(e)}finally{busy=false}
  }
  async function sync(){
    try{
      const {created,claimed,saved}=await api('overview')
      $('created').textContent=created
      $('claimed').textContent=claimed
      $('saved').textContent=saved
      $('pct').textContent=created?(claimed/created*100).toFixed(1)+'%':'—'
      $('sync').textContent='同步于 '+new Date().toLocaleTimeString('zh-CN',{hour12:false})
    }catch(e){
      if(e.status===401){location.reload();return}
      $('sync').textContent='暂时无法连接服务'
    }
  }
  sync();poll();setInterval(poll,2000)
  document.addEventListener('visibilitychange',poll)
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
  setInterval(()=>{if(!document.hidden)sync()},15000)
}
async function take(){
  const editor=makeCard()
  if(location.pathname==='/card/'){
    if(location.protocol==='http:'){
      const link=document.querySelector('header a:last-child')
      link.href='/ops/';link.textContent='运营看板 ↗'
    }
    show('mine');hide('loading')
    await editor.load([])
    return
  }
  const fragment=location.hash.slice(1)
  const returning=/^open=[0-9a-f-]{36}$/.test(fragment)
  const ticket=returning?'':fragment
  if(ticket)history.replaceState(null,'',location.pathname)
  let round, timer, ready=false, closed=false, refreshing=false
  function close(message){
    closed=true
    clearTimeout(timer)
    editor.dispose()
    hide('loading');hide('mine');show('gone')
    $('why').textContent=message
    for(const k of ['entry','exit'])$(k+'Save').removeAttribute('href')
    $('pin').textContent=''
    $('error').textContent=''
  }
  if(ticket){
    try{
      await api('start')
      const result=await api('pair',{ticket})
      round=result.round
      history.replaceState(null,'',location.pathname+'#open='+round)
    }catch(e){return close(e.message)}
  }else if(returning){
    round=fragment.slice(5)
  }else{
    return close('请扫码或在首页输入四位取图码。')
  }
  if(!ticket)await api('start')
  const route='album/'+round
  editor.check=async()=>{
    try{await api(route);return !closed}
    catch(e){if(e.status===410)close(e.message);else error(e);return false}
  }
  async function refresh(){
    if(closed||refreshing)return
    refreshing=true
    clearTimeout(timer)
    try{
      const state=await api(route)
      if(closed)return
      if(!ready){
        $('error').textContent=''
        const urls=['entry','exit'].map(k=>'/api/'+route+'/'+k+'/')
        await editor.load(urls)
        if(closed)return
        ready=true;hide('loading');show('mine');show('album');show('manage')
        for(const k of ['entry','exit']){
          $(k+'Save').href='/api/'+route+'/'+k+'/?download=1'
        }
      }
      $('pin').textContent=state.code
      $('limit').textContent=new Date(Date.now()+state.seconds*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})+' 到期'
      timer=setTimeout(refresh,Math.min(30000,(state.seconds+1)*1000))
    }catch(e){
      if(e.status===410)return close(e.message)
      error(e);timer=setTimeout(refresh,2500)
    }finally{refreshing=false}
  }
  $('erase').onclick=()=>{hide('erase');show('confirmDelete')}
  $('keep').onclick=()=>{hide('confirmDelete');show('erase')}
  $('really').onclick=async()=>{
    try{
      await api(route+'/remove',{confirm:'yes'})
      close('本局相册已删除。已下载到设备的照片仍由你保管。')
    }catch(e){if(e.status===410)close(e.message);else error(e)}
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&$('gone').hidden)refresh()})
  window.addEventListener('pagehide',()=>hide('mine'))
  window.addEventListener('pageshow',e=>{if(e.persisted && !closed)location.reload()})
  await refresh()
}
if($('codeForm'))home().catch(error)
else if($('issue'))admin().catch(error)
else take().catch(error)
