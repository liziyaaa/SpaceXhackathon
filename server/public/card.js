function makeCard(){
  const canvas=$('card'), ctx=canvas.getContext('2d'), slots=[...document.querySelectorAll('.slot')]
  const single=location.pathname==='/card/'
  const panels=[...document.querySelectorAll('.controls')]
  if(single){
    slots.pop().remove();panels.pop().remove();panels[0].querySelector('b').remove()
    $('mine').classList.add('single')
  }
  let name,versionId=0
  const crops=[{},{}]
  const photos=[null,null],versions=[0,0],originals=[],urls=new Set()
  let frame,disposed=false,pending=0,saving=false
  function updateSave(){ $('save').disabled=!frame||disposed||saving||pending>0||!photos.some(Boolean) }
  function draw(i){
    if(!frame||disposed)return
    const rect=layouts[name][i]
    ctx.drawImage(frame,...rect,...rect)
    if(photos[i])drawPhoto(ctx,rect,photos[i])
  }
  async function layout(tall){
    const id=++versionId,next=single?(tall?'solo':'single'):(tall?'portrait':'frame')
    pending++;updateSave()
    try{
      const template=await getTemplate(next)
      if(disposed||id!==versionId)return
      frame=template;name=next
      canvas.width=frame.naturalWidth;canvas.height=frame.naturalHeight
      ctx.drawImage(frame,0,0)
      $('mine').classList.toggle('vertical',tall)
      $('wide').setAttribute('aria-pressed',String(!tall));$('tall').setAttribute('aria-pressed',String(tall))
      slots.forEach((slot,i)=>{
        const [x,y,w,h]=layouts[name][i]
        Object.assign(slot.style,{left:x/canvas.width*100+'%',top:y/canvas.height*100+'%',width:w/canvas.width*100+'%',height:h/canvas.height*100+'%'})
        if(photos[i])setters[i](photos[i].image,true)
      })
    }finally{pending--;updateSave()}
  }
  $('wide').onclick=()=>layout(false).catch(error)
  $('tall').onclick=()=>layout(true).catch(error)
  const setters=slots.map((slot,i)=>{
    const panel=panels[i], find=s=>panel.querySelector(s)
    const file=find('[type=file]'),range=find('[type=range]'),output=find('output'),pick=find('.pick'),clear=find('.clear')
    let drag
    function set(img,retain=false){
      drag=null
      if(!retain){versions[i]++;crops[i]={}}
      photos[i]=img?(crops[i][name]??={image:img,zoom:1,dx:0,dy:0}):null
      slot.classList.toggle('filled',!!img)
      range.value=Math.round((photos[i]?.zoom||1)*100);output.value=range.value+'%';range.disabled=clear.disabled=!img
      pick.textContent=img?'换照片':'选照片'
      draw(i);updateSave()
    }
    async function put(blob){
      if(!blob)return
      const version=++versions[i],url=URL.createObjectURL(blob)
      pending++;updateSave()
      $('error').textContent=''
      try{
        const img=await decodeImage(url)
        if(!disposed&&version===versions[i])set(img)
      }catch(e){if(!disposed&&version===versions[i])error(e)}
      finally{URL.revokeObjectURL(url);pending--;updateSave()}
    }
    file.onchange=()=>{put(file.files[0]);file.value=''}
    pick.onclick=()=>file.click()
    clear.onclick=()=>set(null)
    slot.onclick=e=>{if(!photos[i]||!e.detail)file.click()}
    slot.ondragover=e=>e.preventDefault()
    slot.ondrop=e=>{e.preventDefault();put(e.dataTransfer.files[0])}
    range.oninput=()=>{
      const p=photos[i],zoom=range.value/100
      p.dx*=zoom/p.zoom;p.dy*=zoom/p.zoom;p.zoom=zoom
      output.value=range.value+'%';draw(i)
    }
    slot.onpointerdown=e=>{
      const p=photos[i]
      if(!p||!e.isPrimary)return
      slot.setPointerCapture(e.pointerId)
      drag={x:e.clientX,y:e.clientY,dx:p.dx,dy:p.dy,id:e.pointerId}
    }
    slot.onpointermove=e=>{
      if(drag?.id!==e.pointerId)return
      const p=photos[i],ratio=canvas.width/canvas.getBoundingClientRect().width
      p.dx=drag.dx+(e.clientX-drag.x)*ratio;p.dy=drag.dy+(e.clientY-drag.y)*ratio
      draw(i)
    }
    slot.onlostpointercapture=()=>{drag=null}
    return set
  })
  function release(url){URL.revokeObjectURL(url);urls.delete(url)}
  const editor={
    async load(sources){
      const [, ...images]=await Promise.all([layout(single&&matchMedia('(orientation:portrait)').matches),...sources.map(decodeImage)])
      if(disposed)return
      originals.push(...images)
      setters.forEach((set,i)=>images.length?set(images[i]):draw(i))
      updateSave()
    },
    dispose(){
      disposed=true;originals.length=0;photos.fill(null);crops.length=0;frame=null;canvas.width=canvas.width
      urls.forEach(release)
    }
  }
  $('restore').onclick=()=>setters.forEach((set,i)=>set(originals[i]))
  $('save').onclick=async()=>{
    saving=true;updateSave();$('error').textContent=''
    try{
      if(editor.check&&!await editor.check())return
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'))
      if(disposed)return
      if(!blob)throw new Error('导出失败，请重试。')
      const a=document.createElement('a'),url=URL.createObjectURL(blob)
      urls.add(url);a.href=url;a.download='洄游-SlideX-'+(single?'单图':'双图')+(canvas.width>canvas.height?'横版':'竖版')+'.png'
      document.body.append(a);a.click();a.remove();setTimeout(()=>release(url),30000)
    }catch(e){error(e)}finally{saving=false;updateSave()}
  }
  return editor
}
