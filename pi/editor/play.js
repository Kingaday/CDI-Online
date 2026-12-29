// A local first-person inspection of a compiled map. No league writes.
// Timing assumption shared with the patrol preview. Native delays are tick counts.
const PLAY_HZ=12;
// Health indices into the league launch parameter row.
const healthIndex={3001:3,3006:7,9:5,16:20,3004:9,3002:11,58:14,3005:17,8:23,2013:0,2023:1};
class MazeRun {
  constructor(project,bytes,routes,slot,sound=()=>{}){
    this.sound=sound;
    this.enemies=new EnemyAI(this);
    this.bytes=bytes;
    this.face=data.players?.find(p=>p.id===slot?.owner_id)?.face||'Chris';
    this.target=slot?.power||100;
    this.textures=bytes.slice(TEX,SECTOR);
    this.open=new Set();
    this.keys=new Set();
    this.sprites=[];this.projectiles=[];this.bursts=[];
    this.power=0;this.health=100;
    this.weapon=1;this.ammo=[50,0,0];this.shots=0;this.fired=0;
    this.time=this.cooldown=this.flash=this.hurt=this.messageUntil=0;
    this.outcome='';
    const {objects,switches}=nativeTables(bytes);
    // The loader prepends each switch to the active list (cdi_game 0x4134).
    this.switches=switches.reverse().map(([x,y,kind,number,slot,left,right])=>
      ({x:x/64,y:y/64,kind,number,slot,left,right}));
    this.bySlot=new Map(this.switches.map(c=>[c.slot,c]));
    this.byNumber=new Map(this.switches.map(c=>[c.number,c]));
    for(const obj of objects){
      const [id,x,y,facing]=obj;
      if(id===1){
        this.x=x/64;this.y=y/64;this.angle=(facing-1)*Math.PI/4;
        continue;
      }
      const route=id===8&&!slot?.stationary?routes.face:null;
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
      const hp=leagueStats[healthIndex[id]]||0;
      this.sprites.push({id,hp,angle:(facing-1)*Math.PI/4,x:x/64,y:y/64,track,loop,leg:0,dist:0,
        hostile:Object.hasOwn(data.groups['Enemies and hazards'],id)});
      if(enemyTypes[id])bindEnemy(this.sprites.at(-1),obj[4]);
    }
    this.hasFace=this.sprites.some(o=>o.id===8);
    this.say(this.hasFace?'Collect power, then shoot the face':'Explore mode · No face placed');
  }
  say(text){this.message=text;this.messageUntil=this.time+2;}
  // State 2 is a conditional movement sample controlled by a switch number.
  gate(u,v){
    if(movement(this.bytes,u,v)!==2)return 0;
    const number=this.bytes[NAV+(v>>2)*64+(u>>2)];
    return this.open.has(number)?0:number||-1;
  }
  free(x,y){
    if(x<0||y<0||x>=64||y>=64)return false;
    const u=Math.floor(x*4),v=Math.floor(y*4),state=movement(this.bytes,u,v);
    return state===0 || (state===2 && !this.gate(u,v));
  }
  walk(x,y){
    if(this.free(x,y)){this.x=x;this.y=y;return;}
    if(x<0||y<0||x>=64||y>=64)return;
    const c=this.byNumber.get(this.gate(Math.floor(x*4),Math.floor(y*4)));
    if(c&&c.kind!==51&&this.time>=(this.bumpUntil||0)){
      this.sound(0);this.bumpUntil=this.time+.5;
      this.say('Passage '+c.number+' closed');
    }
  }
  // View rays see wall textures. Collision rays also check conditional samples
  // and can cross an activated type 51 surface.
  ray(dx,dy,ox=this.x,oy=this.y,view=false){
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
      if(!view&&this.gate(u,v))return {t,vertical,pos};
      if(edge>=0 && this.bytes[edge]){
        const slot=this.bytes[edge],control=this.bySlot.get(slot);
        const active=control&&this.open.has(control.number);
        if(!view&&control?.kind===51&&active)continue;
        return {t,vertical,pos,control,active,material:this.textures[slot]};
      }
    }
    return {t:96,pos:0};
  }
  nearbySwitch(){
    // Strict 64-unit bounds on both axes, independent of heading (0x2efc).
    return this.switches.find(c=>Math.abs(c.x-this.x)<1&&Math.abs(c.y-this.y)<1);
  }
  use(){
    const c=this.nearbySwitch();
    if(!c)return this.say('Move closer to the switch');
    const {kind,number,slot,left,right}=c;
    if(this.open.has(number))return this.say('Already open');
    const key={26:5,27:6,28:13}[kind];
    if(key&&!this.keys.has(key)){this.sound(2);return this.say('Need '+labels['o'+key]);}
    if(kind===52&&this.power<100){this.sound(2);return this.say('Need 100 power');}
    // Only the private texture table changes. A restart restores the map.
    this.textures[slot]=kind===51?74:kind===52?78:60;
    if(kind!==51)this.textures[left]=this.textures[right]=2;
    this.open.add(number);
    this.sound(kind===51?54:1);
    this.say(kind===51?'Walk through the wall':'Passage '+number+' open');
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
    if(o.ai)o.ai[0x77]=amount===10?2:6;
    if(o.hp){
      if(o.id===8)this.sound(41);
      this.say(labels['o'+o.id]+' · '+o.hp+' HP');
      return;
    }
    if(o.ai){o.ai[11]=0;return;}
    o.gone=true;
    if(o.id===8){
      this.sound(45);
      if(!this.outcome)this.outcome=this.power>=this.target?'Target reached':'Below target';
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
    if(x!==this.x)this.walk(x,this.y);
    if(y!==this.y)this.walk(this.x,y);
    this.enemies.tick(dt);
    if(this.outcome)return;
    for(const o of this.sprites){
      if(o.gone||o.ai)continue;
      this.advance(o,dt);
      if(o.id===8){
        if(!this.hurt&&this.near(this,o,.5)&&this.clear(this,o))this.hurtPlayer(leagueStats[24]);
        if(this.outcome)return;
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
