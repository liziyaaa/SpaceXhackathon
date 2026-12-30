// Photo rectangles are in export pixels. The editor and the display use identical crops.
const layouts={
  frame:[[200,280,1180,1350],[1420,280,1180,1350]],
  single:[[200,280,2400,1350]],
  portrait:[[160,240,1840,1220],[160,1500,1840,1220]],
  solo:[[160,240,1840,2480]]
}
const templates=new Map()
async function decodeImage(src){
  const image=new Image()
  image.src=src
  try{await image.decode();return image}
  catch{throw new Error('图片加载失败，请重试。')}
}
function getTemplate(name){
  if(!templates.has(name))templates.set(name,decodeImage('/'+name+'.png').catch(e=>{templates.delete(name);throw e}))
  return templates.get(name)
}
function drawPhoto(ctx,[x,y,width,height],photo){
  const {image,zoom}=photo
  const scale=Math.max(width/image.naturalWidth,height/image.naturalHeight)*zoom
  const w=image.naturalWidth*scale,h=image.naturalHeight*scale
  const clamp=(v,m)=>Math.max(-m,Math.min(m,v))
  photo.dx=clamp(photo.dx,Math.max(0,(w-width)/2))
  photo.dy=clamp(photo.dy,Math.max(0,(h-height)/2))
  ctx.save();ctx.beginPath();ctx.rect(x,y,width,height);ctx.clip()
  ctx.drawImage(image,x+(width-w)/2+photo.dx,y+(height-h)/2+photo.dy,w,h)
  ctx.restore()
}
