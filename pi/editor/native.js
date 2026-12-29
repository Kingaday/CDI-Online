// Issue 02 OS-9 map layout. All table words are unsigned, big-endian.
const TEX=0x2000, SECTOR=0x2100, VIS=0x3100, MOVE=0x5100, NAV=0x9100, RECORDS=0xa100;
const materials={1:58,26:70,27:72,28:68,51:34,52:76};
function requireMap(ok,reason) { if(!ok) throw Error(reason); }
function centre(id) {
  return [id%64+(id>=4096 ? .5 : 0),Math.floor(id%4096/64)+(id<4096 ? .5 : 0)];
}
function gateBox(pair) {
  const [a,b]=pair.map(centre);
  return [Math.floor(Math.min(a[0],b[0])),Math.floor(Math.min(a[1],b[1])),
          Math.ceil(Math.max(a[0],b[0])),Math.ceil(Math.max(a[1],b[1]))];
}
function sameEdges(a,b) {
  const set=new Set(a);
  return a.length===b.length && b.every(e=>set.has(e));
}
function templateIndex(project) {
  return data.levels.findIndex(level=>sameEdges(level.edges,project.edges) &&
    level.doors.length===project.doors.length && level.doors.every(([type,edges,pair],i)=>{
      const [t,e,p]=project.doors[i];
      return type===t && sameEdges(edges,e) && (!p || (pair && sameEdges(pair,p)));
    }));
}
function originalBytes(i) { return Uint8Array.from(atob(data.raw[i]), c=>c.charCodeAt(0)); }
function tables(bytes, objects, switches, tail) {
  const view=new DataView(bytes.buffer);
  let p=RECORDS;
  function word(v){view.setUint16(p,v);p+=2;}
  for(const rows of [objects,switches]){
    word(rows.length);
    for(const row of rows) row.forEach(word);
  }
  bytes.fill(0,p);
  bytes.set(tail.subarray(0,bytes.length-p),p);
}
function nativeTables(bytes) {
  const view=new DataView(bytes.buffer);
  let p=RECORDS;
  function word(){p+=2;return view.getUint16(p-2);}
  function read(width){return Array.from({length:word()},()=>Array.from({length:width},word));}
  return {objects:read(5),switches:read(7),tail:bytes.slice(p)};
}
function movement(bytes,x,y) {
  return (bytes[MOVE+y*64+(x>>2)]>>(6-2*(x&3)))&3;
}
function collision(bytes,project) {
  // 256 x 256 samples packed four per byte. A switch can lift only state 2.
  function put(x,y,state) {
    if(x<0||y<0||x>=256||y>=256)return;
    const i=MOVE+y*64+(x>>2), shift=6-2*(x&3);
    bytes[i]=(bytes[i]&~(3<<shift))|(state<<shift);
  }
  const movable=new Set(project.doors.filter(d=>d[0]===51).flatMap(d=>d[1]));
  for(const id of project.edges) {
    const x=id%64*4,y=Math.floor(id%4096/64)*4;
    for(let i=-1;i<=4;i++) for(let j=-1;j<=0;j++){
      const u=x+(id<4096?j:i),v=y+(id<4096?i:j);
      if(i>=0&&i<4&&!movable.has(id))put(u,v,3);
      else if(!movement(bytes,u,v))put(u,v,1);
    }
  }
  // Also close the outside of the playfield.
  for(let i=0;i<256;i++){
    put(0,i,3);put(255,i,3);put(i,0,3);put(i,255,3);
  }
  function conditional(x,y,num) {
    const offset=NAV+(y>>2)*64+(x>>2);
    requireMap(!bytes[offset]||bytes[offset]===num,'Two passages overlap. Move one of them.');
    bytes[offset]=num;
    put(x,y,2);
  }
  project.doors.forEach(([kind,edges,pair],i)=>{
    if(kind===51){
      for(const id of edges) {
        const x=id%64*4,y=Math.floor(id%4096/64)*4;
        for(let a=0;a<4;a++)for(let b=-1;b<=0;b++){
          const u=x+(id<4096?b:a),v=y+(id<4096?a:b);
          // Vertical sliding sections retain solid tips on the disc.
          if(id<4096 && ((a===0&&!edges.includes(id-64))||(a===3&&!edges.includes(id+64))))
            put(u,v,3);
          else if(movement(bytes,u,v)!==3)conditional(u,v,i+1);
        }
      }
      return;
    }
    const [x,y,r,b]=gateBox(pair);
    for(let v=y*4+1;v<b*4-1;v++)for(let u=x*4+1;u<r*4-1;u++){
      requireMap(!movement(bytes,u,v),'Passage '+(i+1)+' crosses a wall. Clear it or relink the control.');
      conditional(u,v,i+1);
    }
  });
}
// Partition the playable cells into open rectangles. Fall back to coarse
// sectors for layouts exceeding the one-byte sector budget. Visibility is
// estimated from cell centres, including sightlines through opened passages.
function visibility(bytes,project) {
  const edges=bytes.slice(0,TEX);
  for(const [kind,ids] of project.doors)if(kind===51)for(const e of ids)edges[e]=0;
  const sector=bytes.subarray(SECTOR,VIS);
  let count=0;
  for(let y=1;y<63;y++)for(let x=1;x<63;x++){
    const start=64*y+x;
    if(sector[start])continue;
    let w=1;
    while(x+w<63&&!sector[start+w]&&!edges[start+w])w++;
    count++;
    for(let j=start;j<63*64;j+=64){
      let clear=true;
      for(let k=0;k<w;k++)if(sector[j+k]||(k&&edges[j+k])||
          (j!==start&&edges[4096+j+k])) {clear=false;break;}
      if(!clear)break;
      sector.fill(Math.min(count,255),j,j+w);
    }
  }
  if(count>255)for(let y=1;y<63;y++)for(let x=1;x<63;x++)
    sector[64*y+x]=1+Math.floor(x/5)+13*Math.floor(y/5);
  function visible(a,b){
    const dx=b%64-a%64,dy=(b>>6)-(a>>6),sx=dx>0?1:-1,span=dx*sx;
    let u=1,v=1;
    while(a!==b){
      if(u*dy<=v*span){
        if(edges[a+(sx>0?1:0)])return false;
        a+=sx;u+=2;
      }else{
        if(edges[4096+a+64])return false;
        a+=64;v+=2;
      }
    }
    return true;
  }
  function mark(a,b){bytes[VIS+32*a+(b>>3)]|=128>>(b&7);}
  // Sample the perimeter of each rectangle, where sightlines leave it.
  const samples=[];
  for(let i=65;i<4032;i++){
    const a=sector[i];
    if(a && (sector[i-1]!==a || sector[i+1]!==a || sector[i-64]!==a || sector[i+64]!==a))
      samples.push(i);
  }
  for(let u=0;u<samples.length;u++){
    const i=samples[u];
    const a=sector[i];if(!a)continue;
    mark(a,a);
    for(let v=u+1;v<samples.length;v++){
      const j=samples[v];
      const b=sector[j];
      if(!b||a===b||bytes[VIS+32*a+(b>>3)]&(128>>(b&7)))continue;
      if(visible(i,j)){mark(a,b);mark(b,a);}
    }
  }
}
function compileLayout(project) {
  const bytes=new Uint8Array(51200), reserved=new Set();
  const walls=new Set(project.edges);
  for(const id of blank().edges) requireMap(walls.has(id),'Restore the outside wall at '+centre(id).join(', ')+'.');
  let slot=0;
  function material(value) {bytes[TEX+(++slot)]=value;return slot;}
  const standard=material(34);
  for(const id of project.edges)bytes[id]=standard;
  function assign(ids,value) {
    const index=material(value);
    for(const id of ids){
      requireMap(!reserved.has(id),'A switch or passage shares another control’s wall.');
      reserved.add(id);bytes[id]=index;
    }
    return index;
  }
  const switches=project.doors.map(([kind,edges,pair],i)=>{
    const coords=edges.map(centre);
    const mid=axis=>Math.round(coords.reduce((sum,c)=>sum+c[axis],0)*64/edges.length);
    const main=assign(edges,materials[kind]);
    requireMap(kind===51||pair,'Use Link passage for control '+(i+1)+' at '+coords[0].join(', ')+'.');
    const sides=kind===51?[0,0]:pair.map(id=>assign([id],0));
    return [mid(0),mid(1),kind,i+1,main,...sides];
  });
  collision(bytes,project);
  visibility(bytes,project);
  // Common post-table marker followed by padding, not the original memory residue.
  tables(bytes,project.objects,switches,Uint8Array.of(7,0,73,78,71,83,0,0));
  return bytes;
}
function exportMap(project) {
  validate(project);
  requireMap(project.doors.length<=40,'The game allocates 40 switch records.');
  const sprites=project.objects.filter(o=>o[0]!==1&&o[0]!==8).length;
  requireMap(sprites<=100,'The game allocates 100 normal sprites. Remove some objects.');
  const index=templateIndex(project);
  let bytes;
  if(index>=0){
    // Use the original compiled geometry even after moving or adding sprites.
    bytes=originalBytes(index);
    const {switches,tail}=nativeTables(bytes);
    tables(bytes,project.objects,switches,tail);
  } else bytes=compileLayout(project);
  for(const [id,x,y] of project.objects) {
    requireMap(x>64&&y>64&&x<4032&&y<4032&&!movement(bytes,x>>4,y>>4),
      labels['o'+id]+' at '+[x/64,y/64].join(', ')+' is blocked or outside. Move it before exporting.');
  }
  return {bytes,index};
}
