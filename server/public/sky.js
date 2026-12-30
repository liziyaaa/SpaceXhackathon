;(()=>{
  const sky=document.createElement('div')
  sky.className='night-sky';sky.setAttribute('aria-hidden','true')
  document.body.prepend(sky)
  function add(cls,x,y,period,delay){
    const el=document.createElement('i');el.className=cls
    Object.assign(el.style,{left:x+'%',top:y+'%',animationDuration:period+'s',animationDelay:delay+'s'})
    sky.append(el)
  }
  const stars=[[5,33],[20,15],[34,10],[59,6],[69,31],[92,14],[95,44],[29,51],[12,49],[71,54]]
  for(let i=0;i<72;i++){
    const [x,y]=stars[i]||[(i*31.91)%100,(i*19.37)%56]
    if(x>74&&x<90&&y<30)continue
    add(i<stars.length?'spark cross':'spark',x,y,1.4+(i*1.23)%2.8,-i*.7)
  }
  add('meteor',32,6,12,-.3);add('meteor',95,29,16,4);add('meteor',62,2,19,8);add('meteor',21,24,21,15)
  for(const layer of ['far','mid','near']){
    const el=document.createElement('div');el.className='cloud '+layer;sky.append(el)
  }
  const fish=new Image(),sprite=document.createElement('canvas'),g=sprite.getContext('2d')
  sprite.width=420;sprite.height=170;sky.append(sprite)
  g.scale(2,2);g.imageSmoothingEnabled=false
  const motion=matchMedia('(prefers-reduced-motion: reduce)'),sin=Math.sin,cos=Math.cos
  const colors=['#ff9c76','#ffaaee','#bd81ff','#86cfff','#ffe9a5']
  let id,last=0,t=0,w,h,scale,compact
  // Crop each water column from the same pixel art, leaving the gaps and sky untouched.
  const towers=document.createElement('div')
  towers.className='towers';sky.append(towers)
  function lightTowers(width,height){
    const mobile=width===292
    // Centre, radius and height above the bank in the two source images.
    const columns=mobile
      ? [[188,2,58],[192,1,31],[197,2,51],[202,1,40],[207,1,34],[213,2,60]]
      : [[479,5,85],[488,2,45],[499,5,74],[510,3,58],[520,3,49],[533,5,87]]
    const halos=['#9d76ff','#ff653b','#ffbc31','#b881ff','#619aff','#30ffed']
    columns.forEach(([x,r,h],i)=>{
      const beam=document.createElement('canvas'),left=x-r,top=shore-1-h
      beam.width=2*r+1;beam.height=h
      const c=beam.getContext('2d')
      c.drawImage(scene,-left,-top)
      if(r>1){
        const cap=Math.ceil(.35*h)
        c.clearRect(0,0,1,cap);c.clearRect(2*r,0,1,cap)
      }
      c.clearRect(0,0,beam.width,1)
      beam.style.setProperty('--halo',halos[i])
      Object.assign(beam.style,{left:100*left/width+'%',top:100*top/height+'%',
        width:100*beam.width/width+'%',height:100*h/height+'%',
        animationDuration:(5.4+(i%3)*.45)+'s',animationDelay:-(i*1.3+.4)+'s'})
      towers.append(beam)
    })
  }
  // Sample glints from the reflected lights below the shoreline.
  const water=document.createElement('canvas'),ctx=water.getContext('2d')
  const portrait=matchMedia('(max-aspect-ratio:1/1)'),scene=new Image()
  water.className='ripples';sky.append(water)
  let shore,glints=[],lastWave=0
  function loadScene(){
    towers.replaceChildren()
    water.hidden=true
    if(!motion.matches)scene.src=portrait.matches?'/dusk.png':'/night.png'
  }
  scene.onload=()=>{
    if(motion.matches)return
    const width=scene.naturalWidth,height=scene.naturalHeight
    shore=Math.floor(height*.876)+1
    lightTowers(width,height)
    water.width=width;water.height=height-shore
    water.style.height=100*water.height/height+'%'
    ctx.drawImage(scene,0,-shore)
    const pixels=ctx.getImageData(0,0,width,water.height).data
    glints=[]
    for(let y=1;y<water.height;y++){
      for(let x=3+(y*29)%7;x<width-3;x+=7){
        const i=4*(y*width+x),r=pixels[i],g=pixels[i+1],b=pixels[i+2]
        if(r+g+b<280)continue
        const color=r>b?'#ffdfa0':g>r?'#94ecff':'#e1b6ff'
        glints.push({x,y,color,phase:x*.37+y*5,speed:1.6+(x%17)*.07})
      }
    }
    water.hidden=motion.matches
  }
  function ripple(){
    if(water.hidden||t-lastWave<1/24)return
    lastWave=t
    const {width,height}=water
    ctx.globalAlpha=1
    for(let y=0;y<height;y++){
      const dx=(.5+1.3*y/height)*(sin(y*1.83+t*1.65)+.55*sin(y*.64-t*2.1))
      ctx.drawImage(scene,0,shore+y,width,1,dx,y,width,1)
    }
    for(const {x,y,color,phase,speed} of glints){
      const v=Math.max(0,sin(t*speed+phase))**6
      if(v<.04)continue
      ctx.globalAlpha=.62*v;ctx.fillStyle=color
      ctx.fillRect(x+2*sin(t*1.4+phase),y,1+3*v,1)
    }
  }
  portrait.addEventListener('change',loadScene)
  motion.addEventListener('change',loadScene);loadScene()
  function resize(){
    w=sky.clientWidth;h=sky.clientHeight;compact=w<h||w<760
    scale=Math.min(compact?w/420:w/845,h/340,2.8)
    sprite.style.width=210*scale+'px';sprite.style.height=85*scale+'px'
    paint()
  }
  function paint(){
    const duration=compact?21:30,phase=t/duration+.274,dir=Math.floor(phase)%2?-1:1
    const u=phase%1,x=(w+scale*320)*u-scale*95+sin(2*Math.PI*u)*w*.022
    const edge=compact ? .166 : .087,amp=compact ? .024 : .152
    const y=h*(edge+amp*(.5+.5*cos(u*Math.PI*2))+.018*sin(t*.91)+.012*sin(t*.46))
    const slope=h*(-amp*Math.PI*sin(u*Math.PI*2)/duration+.01638*cos(t*.91)+.00552*cos(t*.46))
    const angle=Math.atan2(slope,(w+scale*320)/duration)*.7+.045*sin(t*2.4)
    sprite.style.transform=`translate3d(${dir===1?x:w-x}px,${y}px,0) scaleX(${dir}) rotate(${angle}rad) translate(-82%,-50%)`
    g.clearRect(0,0,210,85)
    const beat=t*3.45+.46*sin(t*.9)
    // A travelling wave peaks at the fork of the tail. The head stays nearly still.
    const tail=8*sin(beat-3.7)
    for(let j=0;j<5;j++){
      g.fillStyle=colors[j]
      for(let i=0;i<68;i++){
        const z=(i/68+t*.31+j*.173)%1
        const dy=tail*(1-z)**5+z*(10*sin(beat-6*z+j*.56)+7*sin(12*z-t*1.35+j*.43)+6*sin(i*37+j))
        g.globalAlpha=(1-z)*(.62+.32*cos(i*5+j+t*3))
        g.fillRect(150-z*145,42+dy,1.45-z*.65,1.4-z*.6)
      }
    }
    g.globalAlpha=1
    if(!fish.naturalWidth)return
    for(let i=0;i<80;i++){
      const q=1-i/80,dy=8*q*q*sin(beat-3.7*q)+1.6*q*sin(t*1.42)
      g.drawImage(fish,i,0,1,52,125+i,16+dy,1,52)
    }
  }
  function step(now){
    if(last)t+=Math.min(60,now-last)/1000
    last=now;paint();ripple();id=requestAnimationFrame(step)
  }
  function start(){
    cancelAnimationFrame(id);last=0
    if(document.hidden)return
    resize();if(!motion.matches)id=requestAnimationFrame(step)
  }
  fish.onload=start;fish.src='/swim.png'
  addEventListener('resize',resize);document.addEventListener('visibilitychange',start)
  motion.addEventListener('change',start);start()
})()
