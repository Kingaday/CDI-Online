// A local first-person inspection of a compiled map. No league writes.
// Timing assumption shared with the patrol preview. Native delays are tick counts.
const PLAY_HZ=12;
// [starting health, close attack damage, reach]. See RESEARCH.md for row 0.
const combatStats={
  3001:[20,20,2],3006:[80,10,.5],9:[40,2,1],16:[250,20,2],
  3004:[80,10,2],3002:[80,50,2],58:[80,50,2],3005:[80,10,1],
  8:[100,30,.5],2013:[20,0,0],2023:[20,0,0]
};
class MazeRun {
  constructor(project,bytes,routes,slot,sound=()=>{}){
    this.sound=sound;
    this.bytes=bytes;
    this.face=data.players?.find(p=>p.id===slot?.owner_id)?.face||'Chris';
    this.target=slot?.power||100;
    this.controls=new Map();this.sliding=new Map();
    this.open=new Set();
    this.keys=new Set();
    this.sprites=[];this.projectiles=[];this.bursts=[];
    this.power=0;this.health=100;
    this.weapon=1;this.ammo=[50,0,0];this.shots=0;this.fired=0;
    this.time=this.cooldown=this.flash=this.hurt=this.messageUntil=0;
    this.outcome='';
    const {objects,switches}=nativeTables(bytes);
    project.doors.forEach(([kind,edges],i)=>{
      const control={kind,number:switches[i][3]};
      if(kind===51)this.sliding.set(control.number,control);
      for(const edge of edges)this.controls.set(edge,control);
    });
    for(const obj of objects){
      const [id,x,y,facing]=obj;
      if(id===1){
        this.x=x/64;this.y=y/64;this.angle=(facing-1)*Math.PI/4;
        continue;
      }
      const route=id===8 && slot?.stationary?null:routes[patrolKey(obj)];
      // Trace individual grid steps to handle routes with an entry leg.
      const track=[];
      if(route?.length){
        let [a,b]=route[0];
        track.push([a,b]);
        for(const [u,v] of route.slice(1)){
          const count=Math.max(Math.abs(u-a),Math.abs(v-b));
          for(let j=0;j<count;j++){
            a+=Math.sign(u-a);b+=Math.sign(v-b);track.push([a,b]);
          }
        }
      }
      const end=track.at(-1);
      const loop=track.length?track.findIndex(p=>samePoint(p,end)):0;
      const [hp,damage,reach]=combatStats[id]||[0,0,0];
      this.sprites.push({id,hp,damage,reach,angle:(facing-1)*Math.PI/4,x:x/64,y:y/64,track,loop,leg:0,dist:0,
        hostile:Object.hasOwn(data.groups['Enemies and hazards'],id)});
    }
    this.hasFace=this.sprites.some(o=>o.id===8);
    this.say(this.hasFace?'Collect power, then shoot the face':'Explore mode · No face placed');
  }
  say(text){this.message=text;this.messageUntil=this.time+2;}
  // State 2 is a conditional movement sample controlled by a switch number.
  gate(u,v){
    if(movement(this.bytes,u,v)!==2)return 0;
    const number=this.bytes[NAV+(v>>2)*64+(u>>2)];
    return this.open.has(number)?0:number;
  }
  free(x,y){
    if(x<0||y<0||x>=64||y>=64)return false;
    const u=Math.floor(x*4),v=Math.floor(y*4),state=movement(this.bytes,u,v);
    return state===0 || (state===2 && !this.gate(u,v));
  }
  // Traverse quarter cells to see the same conditional passages as MoveGrid.
  ray(dx,dy,ox=this.x,oy=this.y){
    let u=Math.floor(ox*4),v=Math.floor(oy*4);
    const sx=dx<0?-1:1,sy=dy<0?-1:1;
    const du=dx ? .25/Math.abs(dx):Infinity,dv=dy ? .25/Math.abs(dy):Infinity;
    let tx=dx?((u+(sx>0))*.25-ox)/dx:Infinity;
    let ty=dy?((v+(sy>0))*.25-oy)/dy:Infinity;
    for(let i=0;i<514;i++){
      const vertical=tx<ty, t=vertical?tx:ty;
      let edge=-1;
      if(vertical){
        const boundary=u+(sx>0);
        if(boundary%4===0)edge=(v>>2)*64+(boundary>>2);
        u+=sx;tx+=du;
      }else{
        const boundary=v+(sy>0);
        if(boundary%4===0)edge=4096+(boundary>>2)*64+(u>>2);
        v+=sy;ty+=dv;
      }
      const pos=vertical?oy+dy*t:ox+dx*t;
      if(u<0||v<0||u>=256||v>=256)return {t,vertical,pos};
      const gate=this.gate(u,v);
      if(gate){
        const control=this.sliding.get(gate);
        return {t,vertical,pos,gate,control,material:control?materials[control.kind]:0};
      }
      if(edge>=0 && this.bytes[edge]){
        const control=this.controls.get(edge);
        if(control?.kind===51 && this.open.has(control.number))continue;
        return {t,vertical,pos,control,material:this.bytes[TEX+this.bytes[edge]]};
      }
    }
    return {t:96,pos:0};
  }
  use(){
    const hit=this.ray(Math.cos(this.angle),Math.sin(this.angle));
    if(!hit.control||hit.t>1.8)return this.say('Face a nearby switch');
    const {kind,number}=hit.control;
    if(this.open.has(number))return this.say('Already open');
    const key={26:5,27:6,28:13}[kind];
    if(key && !this.keys.has(key))return this.say('Need '+labels['o'+key]);
    if(kind===52&&this.power<100)return this.say('Need 100 power');
    this.open.add(number);this.sound(kind===51?54:1);this.say('Passage '+number+' open');
  }
  // Distances in the AI module are axis-aligned checks, in 64ths of a tile.
  near(a,b,range){
    return Math.max(Math.abs(a.x-b.x),Math.abs(a.y-b.y))<=range;
  }
  clear(a,b){
    const dx=b.x-a.x,dy=b.y-a.y;
    return (!dx&&!dy)||this.ray(dx,dy,a.x,a.y).t>=1;
  }
  hurtPlayer(amount){
    if(this.outcome)return;
    this.health=Math.max(0,this.health-amount);
    this.hurt=.8;this.sound(7);
    if(!this.health)this.outcome='Out of health';
  }
  hit(o,amount){
    if(o.gone||!o.hp)return;
    o.hp=Math.max(0,o.hp-amount);
    o.hitUntil=this.time+.12;
    if(o.hp){
      if(o.id===8)this.sound(41);
      this.say(labels['o'+o.id]+' · '+o.hp+' HP');
      return;
    }
    o.gone=true;
    if(o.id===8){
      this.sound(45);
      if(!this.outcome)this.outcome=this.power>=this.target?'Target reached':'Below target';
    }else if(o.id===3001){
      this.blast(o,1);
    }else{
      this.sound(9);this.say(labels['o'+o.id]+' cleared');
    }
  }
  blast(center,kind){
    // Mine, grenade and missile damage rows from miscdata.rtf, launch index 0.
    const [range,amount]=[[1.5,20],[8,80],[1.5,40]][kind-1];
    this.sound(8);
    this.bursts.push({id:'blast',x:center.x,y:center.y,until:this.time+.24});
    if(this.near(center,this,4)&&this.clear(center,this))this.hurtPlayer(amount);
    for(const o of this.sprites){
      if(o.gone||!o.hp||!this.near(center,o,range)||!this.clear(center,o))continue;
      this.hit(o,amount);
    }
  }
  fire(){
    if(this.cooldown>1e-8||this.outcome||this.health<=0)return;
    const slot=this.weapon-1;
    if(!this.ammo[slot]){
      this.cooldown=(slot?8:10)/PLAY_HZ;
      this.sound([28,26,30][slot]);
      this.say(['Out of ammo','Out of grenades','Out of missiles'][slot]);
      return;
    }
    this.cooldown=(slot?8:2)/PLAY_HZ;
    this.flash=.08;this.shots++;this.fired=this.weapon;
    this.ammo[slot]--;this.sound(this.weapon+2);
    const dx=Math.cos(this.angle),dy=Math.sin(this.angle);
    if(slot){
      this.projectiles.push({id:slot===1?'grenade':'missile',x:this.x,y:this.y,
        dx:dx/4,dy:dy/4,angle:this.angle,age:0,ticks:0,stopped:false});
      return;
    }
    let limit=this.ray(dx,dy).t,hit;
    for(const o of this.sprites){
      if(o.gone||!o.hp)continue;
      const a=o.x-this.x,b=o.y-this.y,t=a*dx+b*dy;
      if(t>=0&&t<limit&&Math.abs(a*dy-b*dx)<.34){hit=o;limit=t;}
    }
    if(hit)this.hit(hit,10);
  }
  enemyFire(o){
    // CAI types 0x403 and 0x407. Wind-up and repeat timing are estimates.
    const crash=o.id===16;
    if(!crash&&o.id!==3002)return;
    if(this.near(o,this,o.reach)||!this.near(o,this,12)||!this.clear(o,this)){
      o.ready=null;
      return;
    }
    o.ready??=this.time+(crash?40:18)/PLAY_HZ;
    if(this.time<o.ready)return;
    o.ready=null;
    const angle=Math.atan2(this.y-o.y,this.x-o.x);
    this.projectiles.push({id:crash?'crashShot':'girlShot',x:o.x,y:o.y,
      dx:Math.cos(angle)/4,dy:Math.sin(angle)/4,angle,age:0,ticks:0,
      damage:10,reach:crash ? .75 : 1});
    if(crash)this.sound(15);
  }
  projectileStep(p){
    if(p.damage){
      const steps=p.ticks===0?(p.id==='crashShot'?8:1):3;
      for(let i=0;i<steps;i++){
        p.x+=p.dx;p.y+=p.dy;
        if(!this.free(p.x,p.y))return false;
        if(this.near(p,this,p.reach)&&this.clear(p,this)){
          this.hurtPlayer(p.damage);this.sound(8);return false;
        }
      }
      return true;
    }
    const grenade=p.id==='grenade';
    if(grenade&&p.ticks>=25){this.blast(p,2);return false;}
    const steps=p.ticks===0?8:grenade?2:3;
    if(!grenade&&this.sprites.some(o=>o.hp&&this.near(p,o,.75)&&this.clear(p,o))){
      this.blast(p,3);return false;
    }
    for(let i=0;i<steps&&!p.stopped;i++){
      const x=p.x+p.dx,y=p.y+p.dy;
      if(!this.free(x,y)){
        if(!grenade){this.blast(p,3);return false;}
        const blockX=!this.free(x,p.y),blockY=!this.free(p.x,y);
        if(blockX||!blockY)p.dx=-p.dx;
        if(blockY||!blockX)p.dy=-p.dy;
        continue;
      }
      p.x=x;p.y=y;
      if(this.sprites.some(o=>o.hp&&this.near(p,o,grenade ? .25 : .75)&&this.clear(p,o))){
        if(!grenade){this.blast(p,3);return false;}
        p.stopped=true;
      }
    }
    return true;
  }
  updateProjectiles(dt){
    this.bursts=this.bursts.filter(o=>o.until>this.time);
    this.projectiles=this.projectiles.filter(p=>{
      p.age+=dt;
      while(p.ticks<=p.age*PLAY_HZ+1e-8){
        if(!this.projectileStep(p))return false;
        p.ticks++;
      }
      return true;
    });
  }
  advance(o,dt){
    if(o.track.length<2)return;
    o.dist+=dt*data.patrolSteps[o.id]*PLAY_HZ/64;
    while(o.dist>=1){
      o.dist--;
      if(++o.leg===o.track.length-1)o.leg=o.loop;
    }
    const a=o.track[o.leg],b=o.track[o.leg+1]||a;
    o.angle=Math.atan2(b[1]-a[1],b[0]-a[0]);
    o.x=a[0]+(b[0]-a[0])*o.dist;o.y=a[1]+(b[1]-a[1])*o.dist;
  }
  tick(dt,keys){
    if(this.outcome)return;
    this.time+=dt;
    this.cooldown-=dt;this.hurt=Math.max(0,this.hurt-dt);this.flash=Math.max(0,this.flash-dt);
    const axis=(a,b)=>Number(keys.has(a))-Number(keys.has(b));
    this.angle+=axis('ArrowRight','ArrowLeft')*dt*2.35;
    const f=axis('KeyW','KeyS')||axis('ArrowUp','ArrowDown'),s=axis('KeyD','KeyA');
    const speed=(keys.has('ShiftLeft')||keys.has('ShiftRight')?5:3)*dt/Math.max(1,Math.hypot(f,s));
    const dx=Math.cos(this.angle),dy=Math.sin(this.angle);
    const x=this.x+speed*(dx*f-dy*s),y=this.y+speed*(dy*f+dx*s);
    if(this.free(x,this.y))this.x=x;
    if(this.free(this.x,y))this.y=y;
    for(const o of this.sprites){
      if(o.gone)continue;
      this.advance(o,dt);
      if(o.damage){
        this.enemyFire(o);
        if(this.near(this,o,o.reach)&&this.clear(this,o)){
          if(o.id===3001)this.hit(o,o.hp);
          else if(!this.hurt)this.hurtPlayer(o.damage);
          if(this.outcome)return;
        }
        continue;
      }
      if(!this.near(this,o,1.5)||!this.clear(this,o))continue;
      o.gone=true;
      if(o.id===2013)this.power+=10;
      else if(o.id===2023){
        if(this.power<10)this.hurtPlayer(10);
        this.power=Math.max(0,this.power-10);
      }
      else if(o.id===2012)this.health=Math.min(100,this.health+30);
      else if(o.id===2007)this.ammo[0]+=20;
      else if(o.id===2048)this.ammo[1]+=3;
      else if(o.id===2046)this.ammo[2]+=10;
      else if([5,6,13].includes(o.id))this.keys.add(o.id);
      // Class 1 and 2 pickup callbacks in level02.cai.
      this.sound(({2013:35,2023:36,5:33,6:33,13:33,2007:29,2046:31,2048:27,2012:53})[o.id]);
      this.say(labels['o'+o.id]);
      if(this.outcome)return;
    }
    if(keys.has('Space'))this.fire();
    this.updateProjectiles(dt);
  }
}
