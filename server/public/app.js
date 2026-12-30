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
  $('codeForm').onsubmit=async e=>{
    e.preventDefault()
    $('error').textContent=''
    try{
      const result=await api('code',{code:$('code').value.trim()})
      location.href='/take/#open='+result.round
    }catch(e){error(e)}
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
  const fragment=location.hash.slice(1)
  const returning=/^open=[0-9a-f-]{36}$/.test(fragment)
  const ticket=returning?'':fragment
  if(ticket)history.replaceState(null,'',location.pathname)
  let round, timer, ready=false
  function close(message){
    clearTimeout(timer)
    hide('mine');show('gone')
    $('why').textContent=message
    for(const k of ['entry','exit']){$(k).removeAttribute('src');$(k+'Save').removeAttribute('href')}
    sessionStorage.removeItem('album')
    $('error').textContent=''
  }
  await api('start')
  if(ticket){
    sessionStorage.removeItem('album')
    try{
      const result=await api('pair',{ticket})
      round=result.round
      sessionStorage.setItem('album',JSON.stringify(result))
    }catch(e){return close(e.message)}
  }else if(returning){
    round=fragment.slice(5)
  }else{
    const saved=JSON.parse(sessionStorage.getItem('album')||'null')
    if(!saved)return close('请扫描出口屏幕上的二维码，或回到首页输入四位取图码。')
    round=saved.round
  }
  const route='album/'+round
  async function refresh(){
    clearTimeout(timer)
    try{
      const state=await api(route)
      $('error').textContent=''
      if(!ready){
        ready=true
        // 回访只保留场次引用，仍需本浏览器的 HttpOnly 凭据。
        history.replaceState(null,'',location.pathname+'#open='+round)
        show('mine')
        for(const k of ['entry','exit']){
          $(k).src='/api/'+route+'/'+k+'/'
          $(k+'Save').href=$(k).src+'?download=1'
        }
      }
      $('pin').textContent=state.code
      $('limit').textContent='请在 '+new Date(Date.now()+state.seconds*1000).toLocaleString('zh-CN',{hour12:false})+' 前保存。'
      timer=setTimeout(refresh,Math.min(30000,(state.seconds+1)*1000))
    }catch(e){
      if(e.status===410)return close(e.message)
      error(e);timer=setTimeout(refresh,2500)
    }
  }
  $('save').onclick=async()=>{
    try{
      const state=await api(route)
      if(!state.ready) return
      await Promise.all(['entry','exit'].map(k=>$(k).decode()))
      const c=document.createElement('canvas')
      c.width=1440;c.height=1190
      const g=c.getContext('2d')
      g.fillStyle='#123e38';g.fillRect(0,0,c.width,c.height)
      function label(text,x,y,size,color){
        g.fillStyle=color||'#fff';g.font='bold '+size+'px "Microsoft YaHei", sans-serif';g.fillText(text,x,y)
      }
      label('出口见。',65,112,66);label('3F  →  2F     /     成都 · 洄游',881,102,34,'#ddff82')
      for(const [img,x] of [[$('entry'),64],[$('exit'),736]]){
        const side=Math.min(img.naturalWidth,img.naturalHeight)
        g.drawImage(img,(img.naturalWidth-side)/2,(img.naturalHeight-side)/2,side,side,x,170,640,640)
      }
      label('3F    入口',64,878,36);label('2F    出口',736,878,36)
      label('从三楼出发，在二楼相见。',64,1030,72,'#ddff82')
      label('成都 · 洄游    /    滑梯纪念卡',66,1122,44)
      c.toBlob(blob=>{
        if(!blob)return error(new Error('生成失败，请分别下载'))
        const a=document.createElement('a')
        a.href=URL.createObjectURL(blob);a.download='出口见-双格纪念卡.jpg';a.click()
        setTimeout(()=>URL.revokeObjectURL(a.href),10000)
      },'image/jpeg',.94)
    }catch(e){if(e.status===410)close(e.message);else error(e)}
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
  window.addEventListener('pageshow',e=>{if(e.persisted && $('gone').hidden)refresh()})
  await refresh()
}
if($('codeForm'))home().catch(error)
else if($('issue'))admin().catch(error)
else take().catch(error)
