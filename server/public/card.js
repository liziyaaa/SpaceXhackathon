function makeCard(){
  const canvas=$('card'), ctx=canvas.getContext('2d'), slots=[...document.querySelectorAll('.slot')]
  const width=1080,height=810,left=[96,1224],top=260
  const photos=[null,null],versions=[0,0],originals=[],urls=new Set()
  let frame,disposed=false,pending=0,saving=false
  function updateSave(){ $('save').disabled=!frame||disposed||saving||pending>0 }
  const clamp=(x,max)=>Math.max(-max,Math.min(max,x))
  function draw(i){
    if(!frame||disposed)return
    const x=left[i],p=photos[i]
    ctx.drawImage(frame,x,top,width,height,x,top,width,height)
    if(!p)return
    const w=p.image.naturalWidth*p.scale,h=p.image.naturalHeight*p.scale
    p.dx=clamp(p.dx,Math.max(0,(w-width)/2))
    p.dy=clamp(p.dy,Math.max(0,(h-height)/2))
    ctx.save();ctx.beginPath();ctx.rect(x,top,width,height);ctx.clip()
    ctx.drawImage(p.image,x+(width-w)/2+p.dx,top+(height-h)/2+p.dy,w,h)
    ctx.restore()
  }
  async function image(src){
    const img=new Image()
    img.src=src
    try{await img.decode();return img}
    catch{throw new Error('图片加载失败，请刷新或换用 JPG、PNG 图片。')}
  }
  const setters=slots.map((slot,i)=>{
    const panel=document.querySelectorAll('.controls')[i], find=s=>panel.querySelector(s)
    const file=find('[type=file]'),range=find('[type=range]'),output=find('output'),pick=find('.pick'),clear=find('.clear')
    let drag
    function set(img){
      drag=null;versions[i]++
      const base=img&&Math.max(width/img.naturalWidth,height/img.naturalHeight)
      photos[i]=img?{image:img,base,scale:base,dx:0,dy:0}:null
      slot.classList.toggle('filled',!!img)
      range.value=100;output.value='100%';range.disabled=clear.disabled=!img
      pick.textContent=img?'换照片':'选照片'
      draw(i)
    }
    async function put(blob){
      if(!blob)return
      const version=++versions[i],url=URL.createObjectURL(blob)
      pending++;updateSave()
      $('error').textContent=''
      try{
        const img=await image(url)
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
      const p=photos[i],scale=p.base*range.value/100
      p.dx*=scale/p.scale;p.dy*=scale/p.scale;p.scale=scale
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
      const [template,...images]=await Promise.all(['/frame.png',...sources].map(image))
      if(disposed)return
      frame=template;ctx.drawImage(frame,0,0);originals.push(...images)
      setters.forEach((set,i)=>images.length?set(images[i]):draw(i))
      updateSave()
    },
    dispose(){
      disposed=true;originals.length=0;photos.fill(null);frame=null;canvas.width=canvas.width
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
      urls.add(url);a.href=url;a.download='洄游-SlideX-双格纪念卡.png'
      document.body.append(a);a.click();a.remove();setTimeout(()=>release(url),30000)
    }catch(e){error(e)}finally{saving=false;updateSave()}
  }
  return editor
}
