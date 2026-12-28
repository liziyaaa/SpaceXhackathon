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
async function desk(){
  const {sampleOnly}=await api('desk')
  if(sampleOnly){
    $('request').querySelector('p').textContent='只使用两张示例插画。扫码核对后，本局相册最多保留 24 小时，也可提前删除。'
    $('consent').nextSibling.textContent='我同意创建本局插画相册'
    $('skip').textContent='只玩游戏，不取图'
    $('simulate').textContent='在此设备上打开领取页 ↗'
    $('qr').alt='玩家扫码领取本局纪念卡'
    $('issued').querySelector('.tip').textContent='请玩家用手机扫码，核对四位数字后再确认领取。'
  }
  const round=crypto.randomUUID()
  let timer
  function done(title,text){
    clearInterval(timer)
    hide('issued');hide('request');show('finish')
    $('summary').textContent=title
    $('explain').textContent=text
    $('qr').removeAttribute('src')
    $('simulate').removeAttribute('href')
    $('error').textContent=''
    document.querySelector('.ticket').hidden=true
    document.querySelector('.split').style.gridTemplateColumns='1fr'
  }
  $('next').onclick=()=>location.reload()
  $('consent').onchange=()=>{$('issue').disabled=!$('consent').checked}
  $('skip').onclick=()=>done('游戏照常完成','没有上传示例图，也没有创建取图码。')
  $('issue').onclick=async()=>{
    if(!$('consent').checked)return
    $('issue').disabled=true
    $('skip').disabled=true
    try {
      const form=sampleOnly?{round,agree:'yes'}:new FormData()
      if(!sampleOnly){
        form.set('round',round);form.set('agree','yes')
        for(const k of ['entry','exit']){
          const r=await fetch('/sample/'+k+'.jpg')
          form.append(k,await r.blob(),k+'.jpg')
        }
      }
      const result=await api('issue',form)
      $('error').textContent=''
      hide('request');show('issued')
      $('qr').src='data:image/png;base64,'+result.qr
      $('simulate').href=result.link
      const end=Date.now()+result.seconds*1000
      function tick(){
        const t=Math.ceil((end-Date.now())/1000)
        $('ttl').textContent=t+' 秒'
        if(t<=0) done('二维码已失效','未领取的示例图已经到期。')
      }
      tick();timer=setInterval(tick,500)
    }catch(e){error(e);$('issue').disabled=false;$('skip').disabled=false}
  }
  async function approve(cancel){
    try{
      await api('confirm',{round,pin:$('match').value,cancel:cancel?'yes':'no'})
      if(cancel) done('取图已取消','这一局的相册已清除。')
      else done('已经发到玩家手机','原二维码已失效。请在已核对的浏览器里下载照片。')
    }catch(e){
      if(e.status===410)done('取图已结束',e.message)
      else error(e)
    }
  }
  $('form').onsubmit=e=>{e.preventDefault();approve(false)}
  $('cancel').onclick=()=>approve(true)
}
async function take(){
  const fragment=location.hash.slice(1)
  const returning=/^open=[0-9a-f-]{36}$/.test(fragment)
  const ticket=returning?'':fragment
  if(ticket)history.replaceState(null,'',location.pathname)
  let round, timer, ready=false
  function close(message){
    clearTimeout(timer)
    hide('mine');hide('waiting');show('gone')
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
  }
  const info=returning?{round:fragment.slice(5),pin:'····'}:JSON.parse(sessionStorage.getItem('album')||'null')
  if(!info) return close('请重新扫描侧台上的本局二维码。')
  round=info.round
  $('pin').textContent=info.pin
  const route='album/'+round
  async function refresh(){
    clearTimeout(timer)
    try{
      const state=await api(route)
      $('error').textContent=''
      if(state.ready){
        if(!ready){
          ready=true
          // 回访只保留场次引用，仍需原浏览器的 HttpOnly 凭据。
          history.replaceState(null,'',location.pathname+'#open='+round)
          sessionStorage.removeItem('album')
          hide('waiting');show('mine')
          for(const k of ['entry','exit']){
            $(k).src='/api/'+route+'/'+k+'/'
            $(k+'Save').href=$(k).src+'?download=1'
          }
        }
        $('limit').textContent='请在 '+new Date(Date.now()+state.seconds*1000).toLocaleString('zh-CN',{hour12:false})+' 前保存。'
      }else $('clock').textContent='等待侧台核对 · 还剩 '+state.seconds+' 秒'
      timer=setTimeout(refresh,ready?Math.min(30000,(state.seconds+1)*1000):1050)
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
      g.drawImage($('entry'),64,170,640,640);g.drawImage($('exit'),736,170,640,640)
      label('3F    出拳时',64,878,36);label('2F    滑出时',736,878,36)
      label('赢了这局，没管住表情。',64,1030,72,'#ddff82')
      label('你出剪刀，我出布。',66,1122,44)
      label('划拳    /    玩家获胜',985,1121,36)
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
if($('issue'))desk().catch(error)
else take().catch(error)
