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
async function take(){
  const editor=makeCard()
  if(location.pathname==='/card/'){
    if(location.protocol==='http:'){
      const link=document.querySelector('header a:last-child')
      link.href='/ops/';link.textContent='运营看板 ↗'
    }
    await editor.load([])
    show('mine');hide('loading')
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
else take().catch(e=>{hide('loading');error(e)})
