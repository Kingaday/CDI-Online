// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

// Convert column-major palette indices once per frame of artwork.
function discTile(palette,[width,height,encoded],wall=false,flip=false){
  const pixels=atob(encoded),tile=document.createElement('canvas');
  tile.width=wall?64:width;tile.height=height;
  const c=tile.getContext('2d'),image=c.createImageData(tile.width,height);
  for(let x=0;x<tile.width;x++){
    const column=wall?Math.min(x,63-x):flip?width-1-x:x;
    for(let y=0;y<height;y++){
      const index=pixels.charCodeAt(column*height+y);
      if(!wall&&(index===0||index===255))continue;
      const offset=4*(y*tile.width+x);
      for(let k=0;k<3;k++)image.data[offset+k]=palette.charCodeAt(3*index+k);
      image.data[offset+3]=255;
    }
  }
  c.putImageData(image,0,0);
  return tile;
}

// PIC numbers and positions from cdi_game's 384-byte display planes.
function discCockpit(bank,palette){
  const pictures={};
  for(const [id,frame] of Object.entries(bank.hud))pictures[id]=discTile(palette,frame);
  const panel=document.createElement('canvas');
  panel.width=384;panel.height=280;
  const c=panel.getContext('2d');
  c.imageSmoothingEnabled=false;
  function number(value,x){
    const digits=String(clamp(value,999)).padStart(3);
    for(const digit of digits){
      c.drawImage(pictures[digit===' '?17:7+Number(digit)],x,226);
      x+=12;
    }
  }
  return (ctx,g)=>{
    c.clearRect(0,0,384,280);
    c.drawImage(pictures[0],0,1);
    c.drawImage(pictures[1],352,40);
    c.drawImage(pictures[2],0,214);
    c.drawImage(pictures[3],0,40);
    number(g.health,44);number(g.power,96);
    c.drawImage(pictures[17+g.weapon],248,226);
    number(g.ammo[g.weapon-1],278);
    if(g.keys.has(13))c.drawImage(pictures[4],316,226);
    if(g.keys.has(6))c.drawImage(pictures[6],328,226);
    if(g.keys.has(5))c.drawImage(pictures[5],340,226);
    if(g.flash>0&&g.fired===1){
      c.save();
      if(g.shots%2){c.translate(284,197);c.scale(-1,1);}
      else c.translate(102,197);
      c.drawImage(pictures[36],0,0);
      c.restore();
    }
    ctx.drawImage(panel,0,0,640,480);
  };
}

// Build the panorama once. The last 160 pixels of each SKY row repeat
// the beginning. Pad by 16 more on each side under the cockpit borders.
function discBackdrop(bank){
  const sky=atob(bank.sky),rgb=atob(bank.colours);
  const strip=document.createElement('canvas');
  strip.width=2112;strip.height=90;
  const ctx=strip.getContext('2d'),image=ctx.createImageData(strip.width,strip.height);
  for(let y=0;y<90;y++){
    // The floor uses the same five indices with identical colours.
    for(let x=0;x<strip.width;x++){
      const index=y>=21&&y<=40?sky.charCodeAt((40-y)*2080+(x+1904)%1920):1;
      const offset=(y*5+index-1)*3,pixel=(y*strip.width+x)*4;
      for(let k=0;k<3;k++)image.data[pixel+k]=rgb.charCodeAt(offset+k);
      image.data[pixel+3]=255;
    }
  }
  ctx.putImageData(image,0,0);
  return (c,angle,cockpit)=>{
    const column=((Math.round(angle*960/Math.PI)%1920+1920)%1920)&~1;
    // 192 pixels across the screen, 160 visible inside the cockpit.
    if(cockpit)c.drawImage(strip,column,0,192,90,0,25,640,309);
    else c.drawImage(strip,column+16,0,160,90,0,0,640,360);
  };
}

function discArt(art){
  const cache=new Map(),wallPalette=atob(art.PLT),spritePalette=atob(art.PLS);
  return {
    backdrop:art.backdrop?discBackdrop(art.backdrop):null,
    cockpit:art.hud?discCockpit(art,spritePalette):null,
    wall(id,time){
      const frames=art.walls[id];
      if(!frames)return;
      const frame=Math.floor(time*6)%frames.length,key='w'+id+'/'+frame;
      if(!cache.has(key))cache.set(key,discTile(wallPalette,[32,64,frames[frame]],true));
      return cache.get(key);
    },
    sprite(g,o){
      const state=o.ai&&'cai'+o.words.getUint16(0).toString(16);
      // Older artwork banks lack death frames. Never substitute a live enemy.
      if(o.ai?.[0]===3&&!art.sprites[state])return;
      const id=art.sprites[state]?state:o.id===8?g.face:o.id,frames=art.sprites[id];
      if(!frames)return;
      const cycle=o.ai?o.ai[12]-1:frames[5]?Math.floor(g.time*7)%8:0;
      const relative=Math.atan2(g.y-o.y,g.x-o.x)-o.angle;
      const direction=Math.round(relative*4/Math.PI+16)%8;
      const view=Math.min(direction,8-direction);
      const phase=frames[cycle*5]?cycle*5:0;
      const index=frames[phase+view]?phase+view:phase;
      const flip=index!==phase&&direction>4,key='s'+id+'/'+index+'/'+flip;
      if(!cache.has(key))cache.set(key,discTile(spritePalette,frames[index],false,flip));
      return cache.get(key);
    }
  };
}

// Schematic fallback for older installations and objects without a disc frame.
function playTexture(paint){
  const tile=document.createElement('canvas');
  tile.width=tile.height=64;
  const c=tile.getContext('2d');
  c.textAlign='center';c.font='bold 30px monospace';
  paint(c);
  return tile;
}
function wallTile(kind){
  return playTexture(c=>{
    const accent=kind===-1?'#63ffcf':kind===-2?'#ffbf57':colours['d'+kind]||'#55e4d4';
    function rect(col,x,y,w,h){c.fillStyle=col;c.fillRect(x,y,w,h);}
    rect('#0a192b',0,0,64,64);
    rect('#527089',1,1,62,62);
    rect('#29425a',1,2,62,60);
    rect('#12293c',5,9,54,46);
    rect('#39566d',7,11,50,42);
    rect(accent,12,4,40,2);
    rect(accent,5,58,54,1);
    if(kind){
      rect('#091b2b',12,15,40,34);
      c.fillStyle=accent;c.fillText(kind===-1?'✓':kind===-2?'×':'E',32,42);
      for(let y=14;y<52;y+=6)rect(accent,6,y,3,4);
    }else{
      for(let y=37;y<50;y+=4)rect('#192e43',12,y,22,2);
      rect('#527089',9,12,46,2);
    }
  });
}
function spriteTile(o,portrait){
  return playTexture(c=>{
    const id=o.id,face=id===8;
    if(id==='blast'||o.ticks!==undefined){
      c.fillStyle=id==='grenade'?'#9bef72':'#ff793d';
      c.beginPath();c.arc(32,32,28,0,Math.PI*2);c.fill();
      c.fillStyle='#fff5a8';c.beginPath();c.arc(32,32,16,0,Math.PI*2);c.fill();
      return;
    }
    c.lineWidth=4;c.strokeStyle='#071423';
    c.fillStyle=face?(portrait==='Paul'?'#ffbf57':'#63ffcf'):o.hostile?'#ff687b':id===2013?'#ffe16a':colours['o'+id];
    if(o.hostile){
      c.fillRect(1,21,62,19);c.strokeRect(2,21,60,19);
      c.fillRect(10,9,44,46);c.strokeRect(10,9,44,46);
    }else{
      c.beginPath();c.arc(32,32,28,0,Math.PI*2);c.fill();c.stroke();
    }
    c.fillStyle=c.strokeStyle;
    if(face||id===2013){
      c.fillRect(18,20,7,10);c.fillRect(39,20,7,10);
      c.beginPath();c.arc(32,33,15,.2,Math.PI-.2);c.stroke();
      if(face)c.strokeRect(13,16,38,17);
    }else if([5,6,13].includes(id)){
      c.beginPath();c.arc(21,32,9,0,Math.PI*2);c.stroke();
      c.fillRect(30,30,22,5);c.fillRect(45,34,6,7);
    }else c.fillText(data.icons[id],32,42);
  });
}

function playView(screen){
  const c=screen.getContext('2d'),depth=new Float32Array(640);
  c.imageSmoothingEnabled=false;
  const walls=new Map(),sprites=new Map(),focal=425;
  const background=c.createLinearGradient(0,0,0,360);
  background.addColorStop(0,'#1b3853');background.addColorStop(.5,'#030915');
  background.addColorStop(1,'#214656');
  function text(s,x,y,col='#efffff',size=14,align='center'){
    c.fillStyle=col;c.textAlign=align;c.font='bold '+size+'px monospace';c.fillText(s,x,y);
  }
  function sprite(g,o,art){
    const tile=art?.sprite(g,o);
    if(tile||o.ai?.[0]===3)return tile;
    const key=o.id===8?g.face:o.id;
    if(!sprites.has(key))sprites.set(key,spriteTile(o,g.face));
    return sprites.get(key);
  }
  // VictoryCam runs the same face states again. Replay the recorded cycles
  // without a second round of damage or a change to the result.
  function victory(g,art,height){
    const {cycle,captured}=g.enemies.faceFrames[Math.floor(g.replay)];
    const face=captured?g.challenger:g.ownerFace;
    const tile=sprite({face,x:1,y:0,time:0},{id:8,x:0,y:0,angle:0},art);
    const mid=height/2,w=cycle===8?48:96;
    c.fillStyle='#06101d';c.fillRect(0,0,640,height);
    text(g.outcome,320,mid-135,'#80ffe1',24);
    text('Power '+g.power+' / Target '+g.target,320,mid-109);
    c.drawImage(tile,320-w/2,mid-88+(cycle-1)*12,w,96);
    text((captured?'Challenger':'Owner')+' · '+face,320,mid+118,'#80ffe1',16);
    text('R · Restart    Esc · Editor',320,mid+148);
  }
  function world(g,art){
    const dx=Math.cos(g.angle),dy=Math.sin(g.angle);
    if(art?.backdrop)art.backdrop(c,g.angle,art.cockpit);
    else{
      c.fillStyle=background;c.fillRect(0,0,640,360);
      c.fillStyle='#387081';
      for(let i=1;i<32;i++)c.fillRect(0,180+focal*.5/i,640,1);
    }
    for(let x=0;x<640;x++){
      const k=(x-320)/focal,hit=g.ray(dx-dy*k,dy+dx*k,g.x,g.y,true);
      const kind=hit.active||hit.material===2?-1:hit.material===0?-2:hit.control?.kind||0;
      const tile=art?.wall(hit.material,g.time);
      if(!tile&&!walls.has(kind))walls.set(kind,wallTile(kind));
      depth[x]=hit.t;
      const h=focal/Math.max(.01,hit.t);
      c.globalAlpha=1;
      c.fillStyle='#040d18';c.fillRect(x,180-h/2,1,h);
      c.globalAlpha=(hit.vertical?1:.8)/(1+.09*hit.t);
      c.drawImage(tile||walls.get(kind),Math.floor(hit.pos*64)&63,0,1,64,x,180-h/2,1,h);
    }
    c.globalAlpha=1;
    const visible=[];
    for(const o of [...g.sprites,...g.projectiles,...g.bursts]){
      if(o.gone)continue;
      const a=o.x-g.x,b=o.y-g.y,z=a*dx+b*dy;
      if(z<.08)continue;
      const scale=focal/z,big=o.hostile||o.id===8;
      const tile=sprite(g,o,art);
      if(!tile)continue;
      const blast=o.id==='blast',grenade=o.id==='grenade',projectile=o.ticks!==undefined;
      // Face cycles 2–7 have 32 rows in a 64-row column at offsets 4…24.
      const cycle=o.id===8?o.ai[12]:0;
      const size=scale*(cycle ? .5 : blast?1.2:big ? .73 : .32);
      const width=cycle===8?size/2:size*tile.width/tile.height;
      const offset=cycle?(cycle-1)/16:grenade?(.26-.45*Math.sin(Math.min(1,o.age*1.6)*Math.PI)):
        (big||projectile||blast?0:.28);
      const x=320+(b*dx-a*dy)*scale-width/2;
      if(x+width>0&&x<640)visible.push({tile,width,x,y:180+offset*scale-size/2,size,z,
        alpha:blast?(o.until-g.time)/.24:o.hitUntil>g.time ? .55 : 1});
    }
    for(const {tile,width,x,y,size,z,alpha} of visible.sort((a,b)=>b.z-a.z)){
      c.save();
      try{
        c.beginPath();
        const end=Math.min(640,Math.ceil(x+width));
        for(let i=Math.max(0,Math.floor(x));i<end;){
          if(depth[i]<=z){i++;continue;}
          const start=i++;
          while(i<end&&depth[i]>z)i++;
          c.rect(start,0,i-start,360);
        }
        c.clip();c.globalAlpha=alpha;c.drawImage(tile,x,y,width,size);
      }finally{c.restore();}
    }
    if(g.hurt>.55){c.fillStyle='#ff394531';c.fillRect(0,0,640,360);}
    if(!art){
      c.fillStyle=g.flash?'#ffdc72':'#c6fff5';
      for(const d of [-11,5]){c.fillRect(319,180+d,2,6);c.fillRect(320+d,179,6,2);}
    }
    const control=g.nearbySwitch();
    if(control&&!g.open.has(control.number))text('E · '+labels['d'+control.kind],320,222);
  }
  // Approximate the gun pointer in sprite palette yellow (entry 77).
  function gunPointer(top){
    for(const border of [2,0]){
      c.fillStyle=border?'#141414':'#ebce14';
      for(const [row,half] of [1,3,5,7,9,3,3,3].entries()){
        c.fillRect(320-half-border,top+row*2-border,2*(half+border),2+2*border);
      }
    }
  }
  function overview(g){
    c.fillStyle='#091624';c.fillRect(0,0,640,360);
    c.save();c.translate(176,36);c.scale(4.5,4.5);
    c.fillStyle='#9abcca';
    for(let i=0;i<4096;i++){
      if(g.bytes[i])c.fillRect(i%64,i>>6,.35,1);
      if(g.bytes[i+4096])c.fillRect(i%64,i>>6,1,.35);
    }
    for(let v=0;v<256;v++)for(let u=0;u<256;u++){
      if(movement(g.bytes,u,v)!==2)continue;
      c.fillStyle=g.gate(u,v)?'#ffbf57':'#63ffcf';
      c.fillRect(u/4,v/4,.3,.3);
    }
    for(const control of g.switches){
      c.fillStyle=g.open.has(control.number)?'#63ffcf':colours['d'+control.kind];
      c.fillRect(control.x-.5,control.y-.5,1,1);
    }
    for(const o of [...g.sprites,...g.projectiles,...g.bursts]){
      if(o.gone||o.ai?.[0]===3)continue;
      c.fillStyle=o.id===8?'#63ffcf':o.hostile?'#ff687b':'#ffe16a';
      c.fillRect(o.x-.45,o.y-.45,.9,.9);
    }
    c.translate(g.x,g.y);c.rotate(g.angle);c.fillStyle='white';
    c.beginPath();c.moveTo(2,0);c.lineTo(-1,-1);c.lineTo(-1,1);c.fill();c.restore();
    text('YOU',80,134);text('FACE',80,158,'#63ffcf');text('ENEMY',80,182,'#ff687b');
    text('ITEM',80,206,'#ffe16a');text('M · Return',554,206);
    text('CLOSED',554,150,'#ffbf57');text('OPEN',554,174,'#63ffcf');
  }
  return (g,paused,showMap,art)=>{
    const cockpit=!showMap&&art?.cockpit;
    const height=cockpit?480:360;
    if(screen.height!==height){
      screen.height=height;
      c.imageSmoothingEnabled=false;
    }
    if(g.replay!==undefined)return victory(g,art,height);
    if(cockpit){
      c.fillStyle='#030915';c.fillRect(0,0,640,480);
      c.save();
      try{
        c.translate(0,34);
        world(g,art);
      }finally{c.restore();}
      cockpit(c,g);
      if(g.time<g.messageUntil){
        c.fillStyle='#04121bd9';c.fillRect(125,68,390,24);
        text(g.message,320,85);
      }
    }else{
      if(showMap)overview(g);else world(g,art);
      basicHud(g);
    }
    if(art&&!showMap)gunPointer(cockpit?345:307);
    if(g.outcome||paused){
      const offset=cockpit?34:0;
      c.fillStyle='#04121beb';c.fillRect(0,129+offset,640,102);
      text(g.outcome||'Paused',320,173+offset,'#80ffe1',26);
      text(g.outcome?'R · Restart    Esc · Editor':'P · Resume',320,206+offset);
    }
  };
  function basicHud(g){
    c.fillStyle='#06101de8';c.fillRect(0,0,640,30);c.fillRect(0,330,640,30);
    text('HP '+g.health,14,20,'#ff9da7',15,'left');
    text('POWER '+g.power+' / '+g.target,320,20,'#80ffe1',15);
    text('XY '+Math.round(g.x)+','+Math.round(g.y),626,20,'white',14,'right');
    text('KEYS',12,350,'white',12,'left');
    [5,6,13].forEach((key,i)=>{c.fillStyle=g.keys.has(key)?colours['o'+key]:'#35475a';c.fillRect(52+i*14,340,10,10);});
    if(g.time<g.messageUntil)text(g.message,320,350);
  }
}

{
  const dialog=$('playtest'),screen=$('screen'),keys=new Set();
  let run,start,render,frame,last,paused,showMap,disc,audio;
  const turnSpeed=$('turn-speed');
  const speedKey='ramraid.turnSpeed';
  try{
    const saved=Number(localStorage.getItem(speedKey));
    if(saved>=10&&saved<=100)turnSpeed.value=String(saved);
  }catch{} // Storage can be disabled for the editor.
  function updateSpeed(){
    $('turn-value').textContent=turnSpeed.value+'%';
    if(run)run.turnSpeed=Number(turnSpeed.value)/100;
  }
  turnSpeed.oninput=updateSpeed;
  turnSpeed.onchange=()=>{
    updateSpeed();
    try{localStorage.setItem(speedKey,turnSpeed.value);}catch{}
    screen.focus();
  };
  function clearKeys(){
    keys.clear();
    run?.turn(0);
  }
  const graphicsButton=$('play-graphics');
  let original=false;
  function setGraphics(enabled){
    original=enabled;
    graphicsButton.hidden=!disc;
    graphicsButton.textContent=original?'Use schematic (G)':'Use original (G)';
    $('play-art').textContent=original?'Issue 02 graphics':'Schematic graphics';
  }
  function toggleGraphics(){
    if(!disc)return;
    setGraphics(!original);
    screen.focus();draw();
  }
  graphicsButton.onclick=toggleGraphics;
  function draw(){
    audio?.sync(paused||showMap,!!run.outcome);
    const cockpit=original&&disc.cockpit&&!showMap;
    dialog.classList.toggle('cockpit',!!cockpit);
    const status=['','Gun','Grenades','Missiles'][run.weapon]+' '+run.ammo[run.weapon-1]+' · Target '+run.target+
      ' · XY '+Math.round(run.x)+','+Math.round(run.y);
    if($('play-stats').textContent!==status)$('play-stats').textContent=status;
    render(run,paused,showMap,original?disc:null);
  }
  function animate(now){
    if(!dialog.open)return;
    const elapsed=Math.min(.1,(now-last)/1000);
    last=now;
    if(!paused&&!showMap&&!run.outcome){
      const steps=Math.ceil(elapsed*60);
      try{
        for(let i=0;i<steps;i++)run.tick(elapsed/steps,keys);
      }catch(error){
        console.error(error);
        run.outcome='Preview stopped · '+error.message;
      }
      draw();
    }else if(run.replay<run.enemies.faceFrames.length-1){
      const previous=Math.floor(run.replay);
      run.replay=Math.min(run.replay+elapsed*PLAY_HZ,run.enemies.faceFrames.length-1);
      if(Math.floor(run.replay)!==previous)draw();
    }
    frame=requestAnimationFrame(animate);
  }
  function restart(){
    audio?.restart();
    run=start();updateSpeed();clearKeys();paused=showMap=false;
    last=performance.now();screen.focus();draw();
  }
  function toggleMap(){
    if(run.outcome)return;
    clearKeys();showMap=!showMap;screen.focus();draw();
  }
  $('play').onclick=async()=>{
    $('play-error').textContent='';
    $('play').disabled=true;
    try{
      const project=clone(map),slot=slots[current];
      const {bytes}=exportMap(project);
      if(!project.objects.some(o=>o[0]===1))throw Error('Place a player start first.');
      audio=playAudio(data.audio);
      const portrait=$('play-portrait');
      portrait.hidden=!project.objects.some(o=>o[0]===8);
      const routes=portrait.hidden||slot?.stationary?{}:await request('/patrol/face','POST',bytes);
      start=()=>new MazeRun(project,bytes,routes,slot,audio?.sound,portrait.value);
      if(!render){
        const graphics=await request('/graphics','GET');
        disc=graphics?discArt(graphics):null;
        setGraphics(!!disc);
        render=playView(screen);
      }
      $('play-title').textContent=project.name;
      dialog.showModal();restart();audio?.start();frame=requestAnimationFrame(animate);
    }catch(error){
      audio?.close();audio=null;
      if(dialog.open)dialog.close();
      $('play-error').textContent=error.message;
    }finally{$('play').disabled=false;}
  };
  $('play-portrait').onchange=()=>{
    run.setChallenger($('play-portrait').value);
    screen.focus();draw();
  };
  $('play-reset').onclick=restart;
  $('play-map').onclick=toggleMap;
  $('play-exit').onclick=()=>dialog.close();
  dialog.onclose=()=>{
    cancelAnimationFrame(frame);clearKeys();run=start=null;
    audio?.close();audio=null;
  };
  dialog.onkeydown=e=>{
    if(e.target.tagName==='SELECT'||e.target.tagName==='INPUT')return;
    if(e.ctrlKey||e.altKey||e.metaKey||!['KeyW','KeyS','KeyA','KeyD','ArrowLeft','ArrowRight',
      'ArrowUp','ArrowDown','Space','KeyE','ShiftLeft','ShiftRight','KeyP','KeyM','KeyR','KeyG','Digit1','Digit2','Digit3'].includes(e.code))return;
    if(e.code==='Space'&&e.target!==screen)return;
    e.preventDefault();
    if(e.repeat)return;
    if(e.code==='KeyG')return toggleGraphics();
    if(e.code==='KeyR')return restart();
    if(e.code==='KeyM')return toggleMap();
    if(e.code==='KeyP'&&!run.outcome){
      clearKeys();showMap=false;paused=!paused;draw();return;
    }
    if(paused||showMap||run.outcome)return;
    if(e.code.startsWith('Digit')){
      run.weapon=Number(e.code.at(-1));draw();return;
    }
    keys.add(e.code);
    if(e.code==='ArrowRight'||e.code==='ArrowLeft'){
      run.turn(Number(keys.has('ArrowRight'))-Number(keys.has('ArrowLeft')));
    }
    if(e.code==='KeyE')run.use();
    if(e.code==='Space'){run.fire();draw();}
  };
  dialog.onkeyup=e=>{
    if(keys.delete(e.code)&&(e.code==='ArrowLeft'||e.code==='ArrowRight'))run.turn(0);
  };
  window.addEventListener('blur',()=>{
    if(dialog.open&&!run.outcome){clearKeys();paused=true;showMap=false;draw();}
  });
}
