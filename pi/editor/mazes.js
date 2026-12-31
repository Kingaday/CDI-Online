// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

let linking=-1;
const $=id=>document.getElementById(id);
const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d'), view=$('view');
const hidden=new Set(), rows={}, past=[], future=[];
let map, saved, tool='inspect', start=null, cursor=null, zoom=1, size, pending;
function glyph(key) {
  return key[0]==='d'?'━':data.icons[key.slice(1)] || '⚿';
}
function segment(edge) {
  const x=edge%64, y=Math.floor(edge%4096/64);
  ctx.moveTo(x,y);
  ctx.lineTo(x+Number(edge>=4096),y+Number(edge<4096));
}
function stroke(edges,colour,width) {
  ctx.beginPath(); edges.forEach(segment);
  ctx.strokeStyle=colour; ctx.lineWidth=width; ctx.stroke();
}
function render() {
  const scale=canvas.width/66;
  ctx.setTransform(scale,0,0,scale,scale,scale);
  ctx.fillStyle='#101f2d'; ctx.fillRect(-1,-1,66,66);
  if($('grid').checked) for(let i=0;i<=64;i++) {
    ctx.strokeStyle=i%4?'#1a3040':'#294354'; ctx.lineWidth=1/size*66;
    ctx.beginPath(); ctx.moveTo(0,i);ctx.lineTo(64,i);ctx.moveTo(i,0);ctx.lineTo(i,64);ctx.stroke();
  }
  ctx.lineCap='round';
  stroke(map.edges,'#93b9c9',.16);
  map.doors.forEach(([id,edges,pair],i)=>{
    if(hidden.has('d'+id))return;
    const colour=colours['d'+id];
    stroke(edges,i===linking?'#fff':colour,.42);
    if(!pair)return;
    const [x,y,r,b]=gateBox(pair);
    ctx.fillStyle=colour+'66';ctx.fillRect(x,y,r-x,b-y);
    if(tool==='link'||$('links').checked){
      ctx.beginPath();ctx.setLineDash([.4,.3]);ctx.strokeStyle=colour;ctx.lineWidth=.11;
      ctx.moveTo(...centre(edges[0]));ctx.lineTo((x+r)/2,(y+b)/2);ctx.stroke();ctx.setLineDash([]);
    }
  });
  drawPatrol();
  ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='bold 0.71px monospace';
  for(const [id,x,y] of map.objects) {
    const key='o'+id;
    if(hidden.has(key)) continue;
    ctx.save();ctx.translate(x/64,y/64);
    ctx.fillStyle=colours[key];
    if([5,6,13].includes(id)){
      ctx.strokeStyle=colours[key];ctx.lineWidth=.16;ctx.beginPath();
      ctx.arc(-.25,0,.24,0,2*Math.PI);ctx.moveTo(0,0);ctx.lineTo(.5,0);
      ctx.lineTo(.5,.27);ctx.moveTo(.24,0);ctx.lineTo(.24,.23);ctx.stroke();
    } else {
      ctx.beginPath();ctx.arc(0,0,.47,0,2*Math.PI);ctx.fill();
      ctx.fillStyle='#07141d';ctx.fillText(glyph(key),0,.04);
    }
    ctx.restore();
  }
  if(cursor) {
    const [x,y]=point(cursor), {obj,door,edge}=hit(map,cursor);
    const info=obj ? labels['o'+obj[0]]+' · ID '+obj[0]+' · facing '+obj[3]+' · mask '+obj[4]
      : door ? labels['d'+door[0]]+' · type '+door[0] : map.edges.includes(edge)?'Wall':'';
    $('info').textContent='X '+x+'  Y '+y+'   '+info;
    const c=tool==='erase'?'#ff5362':'#7de3ca';
    if(tool==='wall'||(tool==='link'&&linking>=0)) stroke(line(start||cursor,cursor),c,.28);
    else if(tool.startsWith('d') || (tool==='erase' && !obj)) stroke([edge],c,.45);
    else if(tool!=='inspect') {
      ctx.strokeStyle=c;ctx.lineWidth=.12;ctx.strokeRect(x-.5,y-.5,1,1);
    }
  }
}
function resize(factor=zoom) {
  const cx=size<=view.clientWidth ? .5 : (view.scrollLeft+view.clientWidth/2)/(size||view.clientWidth);
  const cy=size<=view.clientHeight ? .5 : (view.scrollTop+view.clientHeight/2)/(size||view.clientHeight);
  zoom=Math.max(1,Math.min(4,factor));
  size=Math.floor(Math.min(view.clientWidth,view.clientHeight)*zoom);
  canvas.style.width=canvas.style.height=size+'px';
  canvas.width=canvas.height=Math.round(size*devicePixelRatio);
  view.scrollLeft=cx*size-view.clientWidth/2; view.scrollTop=cy*size-view.clientHeight/2;
  render();
}
function choose(next) {
  tool=next;start=null;linking=-1;
  if(tool==='patrol'){
    $('patrol-visible').checked=true;
    showTarget();
  }
  if(rows[next]) {hidden.delete(next);rows[next].box.checked=true;}
  for(const button of document.querySelectorAll('[data-tool]')) button.classList.toggle('active',button.dataset.tool===next);
  $('hint').textContent=({
    patrol:'Patrol · Start at the selected sprite. Click turns horizontally, vertically or at 45°. Click the start to finish. Undo removes a turn.',
    inspect:'Inspect · Hover or tap to see coordinates and object details. Choose a tool or a palette item to edit.',
    link:'Link passage · Click a coloured wall control, then drag along 1–3 wall segments to cut its passage.',
    wall:'Draw wall · Drag a horizontal or vertical line between grid points. Click to draw one segment.',
    move:'Move · Drag an object to another grid point. Its facing and difficulty mask are preserved.',
    erase:'Erase · Click an object or wall segment. Removing a door leaves its wall in place.'
  })[next] || labels[next]+' · '+(next[0]==='d'?'Click a wall or grid edge to place a door or switch.':'Click a grid point to place. Start and token relocate automatically.');
  render();
}
function refresh() {
  $('name').value=map.name;
  $('reload').disabled=$('publish').disabled=!dirty();
  $('undo').disabled=!past.length; $('redo').disabled=!future.length;
  const counts={};
  for(const k of [...map.objects.map(o=>'o'+o[0]),...map.doors.map(d=>'d'+d[0])]) counts[k]=(counts[k]||0)+1;
  for(const [k,row] of Object.entries(rows)) row.count.textContent=counts[k]||0;
  $('status').textContent=map.edges.length+' edges · '+map.objects.length+(map.objects.length===1?' object · ':' objects · ')+map.doors.length+' doors / switches'+(dirty()?' · Unsaved':'');
  const notes=[];
  const missing=map.doors.filter(([t,,pair])=>t!==51&&!pair).length;
  if(missing)notes.push(missing+' unlinked controls. Use Link passage.');
  if(!counts.o8) notes.push('No face token placed.');
  for(const [d,k] of [[26,5],[27,6],[28,13]]) if(counts['d'+d]&&!counts['o'+k]) notes.push(labels['d'+d]+' needs a key.');
  $('notice').textContent=notes.join(' ');
  refreshPatrol();
  render();
}
function dirty(){return JSON.stringify(map)!==saved;}
function change(fn) {
  const before=clone(map);
  const message=fn();
  if(JSON.stringify(map)!==JSON.stringify(before)){
    past.push(before);if(past.length>100)past.shift();future.length=0;
  }
  refresh();
  if(message) $('notice').textContent=message;
}
function historyStep(from,to) {
  if(!from.length)return;
  start=null;to.push(map);map=from.pop();choose(tool);refresh();
}
function load(project, discard=false) {
  validate(project);
  if(!discard && map && dirty() && !confirm('Discard unsaved edits and replace the current maze?')) return;
  map=clone(project);
  selectedPatrol='face';
  const template=templateIndex(map);
  if(template>=0)map.doors=clone(data.levels[template].doors);
  saved=JSON.stringify(map);past.length=future.length=0;
  cursor=null;$('info').textContent=''; hidden.clear();
  for(const row of Object.values(rows))row.box.checked=true;
  resize(1);choose('inspect');refresh();return true;
}
function position(e){
  const r=canvas.getBoundingClientRect();
  return [(e.clientX-r.left)*66/r.width-1,(e.clientY-r.top)*66/r.height-1];
}
canvas.onpointerdown=e=>{
  if(!e.isPrimary || e.button!==0)return;
  canvas.setPointerCapture(e.pointerId);start=cursor=position(e);render();
};
canvas.onpointermove=e=>{
  if(!e.isPrimary)return;
  cursor=position(e);
  if(!pending) pending=requestAnimationFrame(()=>{pending=null;render();});
};
canvas.onpointerup=e=>{
  if(!start||!e.isPrimary)return;
  const origin=start;start=null;cursor=position(e);
  if(tool==='patrol'){addTurn(point(cursor));return;}
  const {obj,door}=hit(map,tool==='move'?origin:cursor);
  if((tool==='erase'||tool==='move') && ((obj&&hidden.has('o'+obj[0]))||(!obj&&door&&hidden.has('d'+door[0])))){
    $('notice').textContent='Show the hidden layer before editing it.';render();return;
  }
  if(tool==='link'){
    if(linking<0){
      if(!door||door[0]===51||hidden.has('d'+door[0])){
        $('notice').textContent='Select a visible wall control other than Switch 51.';return;
      }
      linking=map.doors.indexOf(door);
      $('hint').textContent='Drag along 1–3 segments to cut a passage. The shaded strip extends right or down. Escape cancels.';
      render();
    }else{
      change(()=>linkPassage(map,linking,origin,cursor));
      choose('link');
    }
    return;
  }
  if(tool==='inspect'){
    if(obj && data.patrolSteps[obj[0]])selectPatrol(patrolKey(obj));
    else if(obj && [3001,3004].includes(obj[0]))$('notice').textContent=labels['o'+obj[0]]+' has no map patrol.';
    render();
  }
  else {
    const placing=tool.startsWith('o') && data.patrolSteps[Number(tool.slice(1))];
    change(()=>edit(map,tool,origin,cursor,Number($('direction').value)));
    if(placing){
      const o=hit(map,point(cursor)).obj;
      if(o && 'o'+o[0]===tool){selectPatrol(patrolKey(o));render();}
    }
  }
};
canvas.onpointercancel=()=>{start=cursor=null;render();};
canvas.onpointerleave=()=>{if(!start){cursor=null;render();}};
for(const [title,prefix,entries] of categories) {
  const block=document.createElement('div');
  block.innerHTML='<h2>'+title+'</h2>';
  for(const [id,label] of Object.entries(entries)){
    const k=prefix+id, row=document.createElement('div');
    row.className='layer';
    row.innerHTML='<input type="checkbox" checked aria-label="Show '+label+'"><button data-tool="'+k+'"><i style="--c:'+colours[k]+'">'+glyph(k)+'</i>'+label+'<b></b></button>';
    const box=row.querySelector('input');
    rows[k]={box,count:row.querySelector('b')};
    box.onchange=()=>{if(box.checked)hidden.delete(k);else hidden.add(k);if(tool===k)choose('inspect');render();};
    block.append(row);
  }
  $('palette').append(block);
}
for(const button of document.querySelectorAll('[data-tool]')) button.onclick=()=>choose(button.dataset.tool);
for(const id of ['all','none']) $(id).onclick=()=>{
  for(const [k,row] of Object.entries(rows)){
    row.box.checked=id==='all';
    if(row.box.checked)hidden.delete(k);else hidden.add(k);
  }
  choose('inspect');
};
for(let i=1;i<=8;i++)$('direction').add(new Option(i,i));
function original(i) {return {format:'ramraid-1',name:'Level 00'+i,...data.levels[i]};}
data.levels.forEach((level,i)=>$('source').add(new Option('00'+i+([' · Practice Arena','',' · More Practice'][i]||''),i)));
$('source').onchange=e=>{if(e.target.value!=='')openDraft(original(+e.target.value));e.target.value='';};
$('new').onclick=()=>openDraft(blank());
$('name').onchange=e=>change(()=>{map.name=e.target.value.trim()||'Untitled';});
$('undo').onclick=()=>historyStep(past,future);
$('redo').onclick=()=>historyStep(future,past);
$('fit').onclick=()=>resize(1);
$('minus').onclick=()=>resize(zoom/1.5);
$('plus').onclick=()=>resize(zoom*1.5);
$('grid').onchange=$('links').onchange=render;
function download(content, mime, extension) {
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([content],{type:mime}));
  a.download=(map.name.replace(/[^a-z0-9_-]+/gi,'-')||'maze')+extension;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  return a.download;
}
$('export').onclick=()=>{
  try{
    const {bytes,index}=exportMap(map);
    const name=download(bytes,'application/octet-stream','.map');
    $('notice').textContent='Requested '+name+' · 51,200 bytes · '+(index<0?'Experimental rebuilt geometry':'Original geometry')+'. Save a project separately to keep editing.';
  }catch(err){$('notice').textContent='Cannot export. '+err.message;}
};
$('save').onclick=()=>{
  validate(map);
  const project=JSON.stringify(map);
  const name=download(project,'application/json','.ramraid.json');
  if(!current){saved=project;refresh();}
  $('notice').textContent='Download requested. Check your downloads for '+name;
};
$('downloads').onclick=()=>$('files').showModal();
for(const id of ['save','export'])$(id).addEventListener('click',()=>$('files').close());
$('open').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  e.target.value='';
  try{
    if(/[.]map$/i.test(file.name)){
      if(file.size!==51200)throw Error('Expected a 51,200 byte map.');
      const level=await request('/decode','POST',await file.arrayBuffer());
      openDraft({format:'ramraid-1',name:file.name.slice(0,-4).slice(0,64),...level});
      return;
    }
    if(file.size>1000000)throw Error('Project exceeds 1 MB.');
    openDraft(JSON.parse(await file.text()));
  }catch(err){$('notice').textContent='Cannot open project. '+err.message;}
};
window.addEventListener('keydown',e=>{
  if(document.querySelector('dialog[open]') || e.target.matches('input,select'))return;
  if(tool==='patrol' && e.key==='Enter' && !e.target.matches('button')){
    e.preventDefault();$('close-patrol').click();return;
  }
  if(e.key==='Escape')choose('inspect');
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){
    e.preventDefault();$(e.shiftKey?'redo':'undo').click();
  }
});
window.addEventListener('beforeunload',e=>{if(dirty()){e.preventDefault();e.returnValue=true;}});
window.addEventListener('resize',()=>resize());
$('all-patrols').onchange=$('patrol-visible').onchange=render;
$('patrol-target').onchange=e=>{selectPatrol(e.target.value);choose('inspect');};
$('close-patrol').onclick=()=>addTurn(targetPoint());
$('reset-patrol').onclick=()=>{
  change(()=>{
    setRoute(map,selectedPatrol,null);
    const sprite=targets.get(selectedPatrol);
    const source=data.levels[templateIndex(map)]?.objects.find(o=>
      o[0]===sprite[0] && o[1]===sprite[1] && o[2]===sprite[2]);
    if(source){
      sprite[3]=source[3];
      if(data.patrolHold.includes(sprite[0]))sprite[4]=(sprite[4]&~8)|(source[4]&8);
    }
  });
  choose('inspect');
};
$('find-face').onclick=()=>{
  const [x,y]=targetPoint();
  showTarget();
  resize(4);
  view.scrollLeft=(x+1)*size/66-view.clientWidth/2;
  view.scrollTop=(y+1)*size/66-view.clientHeight/2;
};
