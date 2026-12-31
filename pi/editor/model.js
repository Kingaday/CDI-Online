// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

'use strict';
// Edge IDs use the two original 4096-byte planes. Objects retain native units.
const labels = {}, colours = {}, categories = [];
Object.entries(data.groups).forEach(([name, entries], i) => {
  categories.push([name, 'o', entries]);
  for (const [id, label] of Object.entries(entries)) {
    labels['o'+id] = label;
    colours['o'+id] = i === 3 ? data.colours[id] : ['#fff','#ff876c','#ffc374',null,'#58efbc'][i];
  }
});
categories.push(['Doors and switches', 'd', data.doors]);
for (const [id, label] of Object.entries(data.doors)) {
  labels['d'+id] = label;
  colours['d'+id] = data.colours[id];
}
const clone = x => JSON.parse(JSON.stringify(x));
const clamp = (x, max=63) => Math.min(max,Math.max(0,x));
const point = p => [clamp(Math.round(p[0])),clamp(Math.round(p[1]))];
const validEdge = n => Number.isInteger(n) && n >= 0 && n < 8192;
const patrolKey=o=>o[0]===8?'face':[o[1]/64,o[2]/64].join(',');
const routeFor=(project,key)=>key==='face'?project.patrol:project.enemyPatrols?.[key];
function setRoute(project,key,route){
  if(key==='face'){
    if(route)project.patrol=route;
    else delete project.patrol;
  }else if(route){
    (project.enemyPatrols??={})[key]=route;
  }else if(project.enemyPatrols){
    delete project.enemyPatrols[key];
    if(!Object.keys(project.enemyPatrols).length)delete project.enemyPatrols;
  }
}
function validate(input) {
  const {name,edges,objects,doors,format} = input;
  function check(ok) { if (!ok) throw Error('Invalid RAM RAID project or unsupported version.'); }
  check(format === 'ramraid-1' && typeof name === 'string' && name.length <= 64);
  check([edges,objects,doors].every(Array.isArray) && edges.length<=8192 && objects.length<=4096 && doors.length<=8192);
  const walls = new Set(edges), occupied = new Set();
  check(walls.size === edges.length && edges.every(validEdge));
  for (const obj of objects) {
    check(Array.isArray(obj) && obj.length===5 && obj.every(Number.isInteger));
    const [id,x,y,f,m] = obj;
    check(labels['o'+id] && [x,y].every(v=>v>=0 && v<=4032 && v%64===0));
    check(f>=1 && f<=8 && m>=0 && m<=65535 && !occupied.has(x+y*64));
    occupied.add(x+y*64);
  }
  check(objects.filter(o=>o[0]===1).length===1);
  if(input.enemyPatrols!==undefined){
    check(input.enemyPatrols && typeof input.enemyPatrols==='object' && !Array.isArray(input.enemyPatrols));
    check(!Object.hasOwn(input.enemyPatrols,'face') && Object.keys(input.enemyPatrols).length<=100);
  }
  const routes=Object.entries(input.enemyPatrols||{});
  if(input.patrol!==undefined)routes.push(['face',input.patrol]);
  for(const [key,route] of routes){
    check(Array.isArray(route) && route.length>=2 && route.length<=4097);
    check(route.every(p=>Array.isArray(p)&&p.length===2&&p.every(n=>Number.isInteger(n)&&n>=0&&n<64)));
    const sprite=objects.find(o=>data.patrolSteps[o[0]] && patrolKey(o)===key);
    check(sprite && route[0][0]*64===sprite[1] && route[0][1]*64===sprite[2]);
  }
  for (const door of doors) {
    check(Array.isArray(door) && [2,3].includes(door.length) && Number.isInteger(door[0]) && labels['d'+door[0]]);
    if(door.length===3){
      const pair=door[2];
      check(door[0]!==51 && Array.isArray(pair) && pair.length===2 && pair.every(validEdge));
      const [a,b]=pair;
      check(a!==b && (a<4096 && b<4096 && (a>>6)===(b>>6) && Math.abs(a-b)<=3 ||
        a>=4096 && b>=4096 && a%64===b%64 && Math.abs(a-b)<=192));
      check(pair.every(e=>walls.delete(e)));
    }
    check(Array.isArray(door[1]) && door[1].length>0 && door[1].every(e=>walls.delete(e)));
  }
}
function blank() {
  const edges=[];
  for(let i=1;i<63;i++) edges.push(i*64+1,i*64+63,4160+i,8128+i);
  return {format:'ramraid-1',name:'New maze',edges,objects:[[1,192,192,1,7]],doors:[]};
}
function nearest([x,y]) {
  const vertical = Math.abs(x-Math.round(x)) < Math.abs(y-Math.round(y));
  return vertical ? clamp(Math.round(x))+64*clamp(Math.floor(y))
                  : 4096+clamp(Math.floor(x))+64*clamp(Math.round(y));
}
function line(start,end) {
  const [x,y]=point(start), [u,v]=end.map(n=>clamp(Math.round(n),64));
  if (x===u && y===v) return [nearest(start)];
  const horizontal = Math.abs(u-x)>=Math.abs(v-y);
  const a=horizontal?x:y, b=horizontal?u:v;
  return Array.from({length:Math.abs(a-b)},(_,i)=>{
    const n=Math.min(a,b)+i;
    return horizontal ? 4096+y*64+n : n*64+x;
  });
}
function hit(map,p) {
  const [x,y]=point(p);
  const obj=Math.hypot(p[0]-x,p[1]-y)<.44 && map.objects.find(o=>o[1]===64*x && o[2]===64*y);
  const edge=nearest(p);
  const door=map.doors.find(d=>d[1].includes(edge));
  const gate=map.doors.find(d=>d[2]?.includes(edge));
  return {obj,edge,door,gate};
}
function edit(map,tool,start,end,facing) {
  const [x,y]=point(end).map(n=>n*64);
  const {obj,edge,door,gate}=hit(map,tool==='move'?start:end);
  const id=Number(tool.slice(1));
  if (tool==='wall') {
    map.edges=[...new Set(map.edges.concat(line(start,end)))];
  } else if (tool==='erase') {
    if (obj) {
      if(obj[0]===1) return 'Move the player start instead of erasing it.';
      setRoute(map,patrolKey(obj),null);
      map.objects.splice(map.objects.indexOf(obj),1);
    } else if (door) map.doors.splice(map.doors.indexOf(door),1);
    else if(gate) return 'This wall bounds a linked passage. Relink or erase its control first.';
    else map.edges=map.edges.filter(e=>e!==edge);
  } else if (tool.startsWith('d')) {
    if(gate)return 'This wall bounds a linked passage. Choose another wall.';
    if(door){
      if(id===51)door.length=2;
      door[0]=id;
    }
    else {
      if (!map.edges.includes(edge)) map.edges.push(edge);
      map.doors.push([id,[edge]]);
    }
  } else if (tool==='move' || tool.startsWith('o')) {
    const target=tool==='move'?obj:([1,8].includes(id)?map.objects.find(o=>o[0]===id):null);
    if(tool==='move' && !target) return 'Drag from an object. Reposition a door by erasing and placing it again.';
    if(map.objects.some(o=>o!==target && o[1]===x && o[2]===y)) return 'That position is occupied.';
    if(target) {
      if(routeFor(map,patrolKey(target)) && (target[1]!==x || target[2]!==y)){
        return 'Reset the patrol before moving this object.';
      }
      target[1]=x; target[2]=y;
      if(tool!=='move') target[3]=facing;
    } else map.objects.push([id,x,y,facing,7]);
  }
}
function passageEdges(start,end) {
  const edges=line(start,end), e=edges[0], n=edges.length;
  const pair=e<4096?[e+4096,e+4096+64*n]:[e-4096,e-4096+n];
  return {edges,pair};
}
function linkPassage(project,index,start,end){
  const {edges,pair}=passageEdges(start,end);
  if(edges.length>3 || pair.some(e=>!validEdge(e)||e%64<2||Math.floor(e%4096/64)<2||
    e%64>62||Math.floor(e%4096/64)>62))return 'Draw a passage 1 to 3 segments long inside the perimeter.';
  const taken=new Set(project.doors.flatMap(([,ids,p],i)=>ids.concat(i===index?[]:p||[])));
  if([...edges,...pair].some(e=>taken.has(e)))return 'Passage overlaps another control or passage.';
  const opposite=edges.map(e=>e+(e<4096?1:64));
  if(opposite.some(e=>project.edges.includes(e)))return 'Leave the opposite side of the passage clear.';
  const walls=new Set(project.edges);
  for(const id of edges)walls.delete(id);
  for(const id of pair)walls.add(id);
  project.edges=[...walls];project.doors[index][2]=pair;
}
