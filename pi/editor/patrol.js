// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

// The face keeps its legacy project field. Enemy routes follow spawn coordinates.
let selectedPatrol='face', targets=new Map(), preview={}, patrolError='', previewTimer, previewVersion=0, loadingPatrol=false;
function targetPoint(){
  const o=targets.get(selectedPatrol);
  return o && [o[1]/64,o[2]/64];
}
function incomplete(route=routeFor(map,selectedPatrol)){
  return route && !samePoint(route[0],route.at(-1));
}
function showTarget(){
  const o=targets.get(selectedPatrol);
  if(!o)return;
  $('patrol-visible').checked=true;
  const key='o'+o[0];
  hidden.delete(key);rows[key].box.checked=true;
}
function selectPatrol(key){
  selectedPatrol=$('patrol-target').value=key;
  showTarget();
  patrolStatus();
}
function patrolStatus(){
  const sprite=targets.get(selectedPatrol), status=$('patrol-status');
  const route=routeFor(map,selectedPatrol), face=selectedPatrol==='face';
  $('draw-patrol').disabled=$('find-face').disabled=!sprite;
  $('close-patrol').disabled=!incomplete(route);
  $('reset-patrol').disabled=!route;
  status.className=patrolError?'invalid':'';
  const paused=face && slots[current]?.stationary?'Stationary face. Enable movement in Edit maze settings. ':'';
  let text;
  if(!sprite)text='Place a face or a patrolling enemy first.';
  else if(patrolError)text=patrolError;
  else if(incomplete(route))text='Next turn from '+route.at(-1).join(', ')+'. Return to the start to finish.';
  else if(route)text='Custom loop · '+(route.length-1)+' segments. Draw again to replace it.';
  else if(loadingPatrol)text='Checking routes…';
  else if(preview[selectedPatrol]?.length)text=face?'Default face route.':'Base patrol. Combat can interrupt it.';
  else if(face)text='No safe patrol. The face will stay still.';
  else if(data.patrolHold.includes(sprite[0]) && (sprite[4]&8))text='Patrol disabled on disc. Drawing a route enables it.';
  else text='No closed patrol found. Draw a loop for this enemy.';
  status.textContent=paused+text;
}
function refreshPatrol(){
  clearTimeout(previewTimer);
  const version=++previewVersion, picker=$('patrol-target');
  preview={};patrolError='';loadingPatrol=false;
  targets=new Map(map.objects.filter(o=>data.patrolSteps[o[0]]).map(o=>[patrolKey(o),o]));
  picker.replaceChildren();
  picker.disabled=!targets.size;
  if(!targets.has(selectedPatrol))selectedPatrol=targets.has('face')?'face':targets.keys().next().value;
  for(const [key,o] of targets){
    const text=labels['o'+o[0]]+' · '+o[1]/64+', '+o[2]/64+(routeFor(map,key)?' (custom)':'');
    picker.add(new Option(text,key));
  }
  if(!targets.size)picker.add(new Option('No patrol targets',''));
  picker.value=selectedPatrol||'';
  if(targets.size){
    loadingPatrol=true;
    previewTimer=setTimeout(async()=>{
      try{
        const routes=await request('/patrol','POST',exportMap(map,true).bytes);
        if(version===previewVersion)preview=routes;
      }catch(err){if(version===previewVersion)patrolError=err.message;}
      if(version===previewVersion){loadingPatrol=false;patrolStatus();render();}
    },180);
  }
  patrolStatus();
}
function addTurn(p){
  const origin=targetPoint();
  if(!origin)return;
  const route=incomplete()?routeFor(map,selectedPatrol):[origin];
  if(samePoint(route.at(-1),p))return;
  const patrol=[...route,p], candidate=clone(map);
  setRoute(candidate,selectedPatrol,patrol);
  try{exportMap(candidate,true);}
  catch(err){$('notice').textContent=err.message;return;}
  change(()=>{setRoute(map,selectedPatrol,patrol);});
  if(!incomplete())choose('inspect');
}
function drawPatrol(){
  if(!$('patrol-visible').checked)return;
  if($('all-patrols').checked){
    for(const [key,sprite] of targets){
      if(key!==selectedPatrol && !hidden.has('o'+sprite[0]))drawRoute(key,false);
    }
  }
  const sprite=targets.get(selectedPatrol);
  if(sprite && !hidden.has('o'+sprite[0]))drawRoute(selectedPatrol,true);
}
function drawRoute(key,selected){
  const route=routeFor(map,key)||preview[key]||[];
  const colour=selected?(patrolError?'#ff785f':incomplete()?'#7de3ca':'#ffd477'):
    key==='face'?'#ffcb71':'#6dcaff';
  ctx.save();
  ctx.strokeStyle=ctx.fillStyle=colour;ctx.lineWidth=selected ? .16 : .10;
  if(selected){
    ctx.beginPath();ctx.arc(...targetPoint(),.68,0,Math.PI*2);ctx.stroke();
  }else ctx.globalAlpha=.72;
  for(let i=1;i<route.length;i++){
    const [x,y]=route[i-1], [a,b]=route[i];
    const length=Math.hypot(a-x,b-y);
    ctx.save();ctx.translate(x,y);ctx.rotate(Math.atan2(b-y,a-x));
    ctx.beginPath();ctx.moveTo(0,.13);ctx.lineTo(length,.13);ctx.stroke();
    ctx.translate(length/2,.13);
    ctx.beginPath();ctx.moveTo(.23,0);ctx.lineTo(-.18,-.18);ctx.lineTo(-.18,.18);ctx.fill();
    ctx.restore();
    ctx.beginPath();ctx.arc(a,b,.18,0,Math.PI*2);ctx.fill();
  }
  if(selected && tool==='patrol' && cursor){
    const [x,y]=incomplete()?route.at(-1):targetPoint(), [a,b]=point(cursor);
    ctx.strokeStyle=x===a||y===b||Math.abs(x-a)===Math.abs(y-b)?'#7de3ca':'#ff785f';
    ctx.setLineDash([.34,.24]);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.stroke();
  }
  ctx.restore();
}
