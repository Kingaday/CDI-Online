// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

// Issue 02 level02.cai uses a small subset of 68000 instructions. Only the
// verified disc module is supplied. Registers can address one sprite and the
// shared counters below, never the DOM, arbitrary memory or native code.
const enemyTypes={3001:1,3006:2,9:3,16:4,3004:5,3002:6,58:7,3005:8};
const leagueStats=[20,20,10,20,20,40,2,80,10,80,10,80,10,50,80,10,50,80,5,10,250,40,20,100,30,10,40,80];
const turnUnits=1920/(2*Math.PI);
const heading=angle=>Math.round(angle*turnUnits+1920)%1920;

function bindEnemy(o,flags){
  const b=o.ai=new Uint8Array(128);
  const w=o.words=new DataView(b.buffer);
  w.setUint16(0,o.id===8?0x10b:0x100+enemyTypes[o.id]);
  w.setUint16(6,1+Math.round(o.angle*4/Math.PI)%8);
  w.setUint16(0x70,heading(o.angle));
  w.setUint16(0x7a,o.x*64);w.setUint16(0x7c,o.y*64);
  b[0x7e]=w.getUint16(6);
  w.setUint16(2,o.x*64);w.setUint16(4,o.y*64);
  b[0x69]=flags&8;b[0x6a]=b[0x6d]=o.hp;
  b[12]=1;
}

// The Pi returns corners from the actual download route, including any
// automatic turns absent from the draft. Keep these local to the face.
function bindFace(o,route){
  o.turns=new Map();
  for(let i=1;i<(route?.length||0);i++){
    const [x,y]=route[i-1],[u,v]=route[i];
    const dir=headingSteps.findIndex(([a,b])=>a===Math.sign(u-x)&&b===Math.sign(v-y));
    if(i===1)o.angle=(dir-1)*Math.PI/4;
    o.turns.set(y*64+x,dir);
  }
  bindEnemy(o,0);
}

// Entry at the per-sprite dispatch. The outer loop, linked list and delay
// countdown are handled by EnemyAI. A branch to $0a records previous health.
function runEnemy(code,o,shared,call){
  const b=o.ai,w=o.words;
  let pc=0x3a,d0=0,d1=0,slot=0,result=0,carry=false;
  function word(){
    const n=code.getUint16(pc);pc+=2;return n;
  }
  function signed(n){return (n<<16)>>16;}
  for(let budget=0;budget<512;budget++){
    if(pc===10){b[0x6d]=b[0x6a];return;}
    if(pc===16||pc===26)return;
    const op=word();
    if((op&0xf000)===0x6000){
      const base=pc;
      const delta=op&255?(op<<24)>>24:signed(word());
      const cond=(op>>8)&15;
      if(![0,4,5,6,7,13,14].includes(cond))throw Error('Unsupported CAI branch at '+(base-2).toString(16));
      if(cond===0||cond===4&&!carry||cond===5&&carry||cond===6&&result!==0||
         cond===7&&result===0||cond===13&&result<0||cond===14&&result>0)pc=base+delta;
      continue;
    }
    if((op>>8)===0x70){result=d0=(op<<24)>>24;continue;}
    if((op>>8)===0x72){result=d1=(op<<24)>>24;continue;}
    switch(op){
      case 0x206d:slot=word();break;
      case 0x4e90:carry=!!call(slot,d0,d1);if(o.gone||!o.ai)return;break;
      case 0x4efb:{const base=pc;pc=base+word()+signed(d0);break;}
      case 0xe548:result=d0=(d0<<2)&65535;break;
      case 0x1014:result=d0=b[0];break;
      case 0x1010:result=d0=shared[slot]&255;break;
      case 0x102c:result=d0=b[word()];break;
      case 0x122c:result=d1=b[word()];break;
      case 0x1200:result=d1=d0&255;break;
      case 0x1940:result=b[word()]=d0&255;break;
      case 0x1941:result=b[word()]=d1&255;break;
      case 0x197c:{const n=word();result=b[word()]=n&255;break;}
      case 0x396c:{const n=w.getUint16(word());w.setUint16(word(),n);result=n;break;}
      case 0x3940:w.setUint16(word(),d0);result=d0;break;
      case 0x302c:result=d0=w.getUint16(word());break;
      case 0x303c:result=d0=word();break;
      case 0x323c:result=d1=word();break;
      case 0x3010:result=d0=shared[slot];break;
      case 0x10bc:case 0x30bc:result=shared[slot]=word();break;
      case 0x4210:result=shared[slot]=0;break;
      case 0x422c:result=b[word()]=0;break;
      case 0x426c:w.setUint16(word(),0);result=0;break;
      case 0x4a2c:result=b[word()];break;
      case 0x4a10:result=shared[slot];break;
      case 0x0c00:result=(d0&255)-word();break;
      case 0x0c10:result=(shared[slot]&255)-word();break;
      case 0x0c40:result=signed(d0)-signed(word());break;
      case 0xb02c:result=(d0&255)-b[word()];break;
      case 0xb041:result=signed(d0)-signed(d1);break;
      case 0x0201:result=d1=d1&word();break;
      case 0x5201:result=d1=(d1+1)&255;break;
      case 0x5210:result=shared[slot]=(shared[slot]+1)&255;break;
      case 0x5310:result=shared[slot]=(shared[slot]-1)&255;break;
      case 0x5250:result=++shared[slot];break;
      case 0x5350:result=--shared[slot];break;
      case 0x532c:{const i=word();result=b[i]=(b[i]-1)&255;break;}
      case 0x5340:result=d0=(d0-1)&65535;break;
      case 0x0640:result=d0=(d0+word())&65535;break;
      case 0x0440:result=d0=(d0-word())&65535;break;
      case 0x9041:result=d0=(d0-d1)&65535;break;
      default:throw Error('Unsupported CAI instruction at '+(pc-2).toString(16));
    }
  }
  throw Error('CAI instruction budget exceeded');
}

// Host services installed by cdi_game at 0x1c84. One shared block per maze.
class EnemyAI {
  constructor(game){
    this.game=game;
    this.code=new DataView(Uint8Array.from(atob(data.cai),c=>c.charCodeAt(0)).buffer);
    this.shared=new Uint16Array(140);
    this.clock=0;
    this.pending=0;
    this.pushTicks=0;
    this.faceFrames=[];
  }
  tick(dt){
    this.pending+=dt*PLAY_HZ;
    while(this.pending>=1-1e-8){
      this.pending--;
      if(this.pushTicks)this.knockback();
      this.shared[0x28]=++this.clock&255;
      const sprites=this.game.sprites;
      for(let i=sprites.length-1;i>=0;i--){
        const o=sprites[i];
        if(!o.ai||o.gone)continue;
        // Record the two defeat states at the AI clock, including delay ticks.
        if(o.id===8&&o.ai[0x6b]>=2)this.faceFrames.push({cycle:o.ai[12],captured:this.captured});
        if(o.ai[11]){o.ai[11]--;continue;}
        o.ai[0x6a]=o.hp;
        runEnemy(this.code,o,this.shared,(slot,a,b)=>this.call(o,slot,a,b));
        if(o.ai){
          o.hp=o.ai[0x6a];
          o.x=o.words.getUint16(2)/64;o.y=o.words.getUint16(4)/64;
          o.angle=o.words.getUint16(0x70)/turnUnits;
        }
        if(this.shared[0x84]&&!this.game.outcome){
          this.game.replay=0;
          this.game.outcome=this.game.power>=this.game.target?'Target reached':'Below target';
        }
        if(this.game.outcome)return;
      }
    }
  }
  // The movement loop at 0x275a applies several short impulses per tick.
  knockback(){
    const g=this.game,t=this.pushTicks--;
    for(const units of t>10?[5,8,8,8]:t>2?[5,8]:t===2?[8]:[4]){
      const x=g.x+Math.cos(this.pushAngle)*units/64,y=g.y+Math.sin(this.pushAngle)*units/64;
      if(g.free(x,y)){g.x=x;g.y=y;}
    }
  }
  // The sector bitset is a coarse rejection test. Direct sight also checks walls.
  hidden(o){
    const g=this.game;
    const sector=p=>g.bytes[SECTOR+Math.floor(p.y)*64+Math.floor(p.x)];
    const from=sector(g),to=sector(o);
    return !!(from&&to&&!(g.bytes[VIS+from*32+(to>>3)]&(128>>(to&7))));
  }
  move(o,dx,dy){
    const x=o.x+dx/64,y=o.y+dy/64;
    if(!this.game.free(x,y))return false;
    o.x=x;o.y=y;
    o.words.setUint16(2,x*64);o.words.setUint16(4,y*64);
    return true;
  }
  forward(o,steps,speed){
    const w=o.words;
    this.shared[0x30]=0;
    for(let i=0;i<steps;i++){
      const angle=w.getUint16(0x70)/turnUnits;
      const dx=Math.round(speed*Math.cos(angle)),dy=Math.round(speed*Math.sin(angle));
      if(this.move(o,dx,dy))continue;
      const blockX=!this.game.free(o.x+dx/64,o.y),blockY=!this.game.free(o.x,o.y+dy/64);
      w.setUint16(0x70,heading(Math.atan2(blockY||!blockX?-dy:dy,blockX||!blockY?-dx:dx)));
      this.shared[0x30]=2;
    }
  }
  split(o){
    const sprites=this.game.sprites;
    for(let i=0;i<4&&sprites.length<100;i++){
      const child={...o,hp:100,angle:o.words.getUint16(0x70)/turnUnits+Math.PI*(.25+i/2)};
      bindEnemy(child,0);
      child.ai[0x6f]=this.clock&255;
      sprites.push(child);
      this.shared[0x44]++;
    }
  }
  change(o,type){
    const g=this.game;
    if(type===0x405){
      o.gone=true;g.blast(o,1);return;
    }
    if(type===0x109||type===0x207){
      o.id=type===0x109?2013:2007;o.hp=type===0x109?20:0;
      o.ai=null;o.hostile=false;
      return;
    }
    o.words.setUint16(0,type);
    o.ai[12]=1;o.ai[0x6b]=o.ai[0x6c]=0;
  }
  call(o,slot,a,b){
    const g=this.game,w=o.words,r=o.ai,s=this.shared;
    const target=()=>heading(Math.atan2(g.y-o.y,g.x-o.x));
    switch(slot){
      case 0x04:return this.hidden(o);
      case 0x08:return g.near(o,g,a/64)&&g.clear(o,g);
      case 0x0c:if(!this.hidden(o))g.sound(a);break;
      case 0x10:{
        const direction=(p,q)=>Math.sign(Math.floor(p*4)-Math.floor(q*4));
        this.pushAngle=Math.atan2(direction(g.y,o.y),direction(g.x,o.x));
        this.pushTicks=a;
        break;
      }
      case 0x14:g.hurtPlayer(leagueStats[a]);break;
      case 0x18:return !(this.clock&1);
      case 0x1c:{
        if(o.id===8&&!o.turns.size)break; // Stationary download has a zero step.
        const dir=w.getUint16(6)-1;
        if(dir>=0&&dir<8){
          const angle=dir*Math.PI/4;
          w.setUint16(0x70,dir*240);
          this.move(o,Math.round(Math.cos(angle))*a,Math.round(Math.sin(angle))*a);
        }
        break;
      }
      case 0x20:{
        s[0x30]=0;
        if(!Number.isInteger(o.x)||!Number.isInteger(o.y))break;
        const cell=o.y*64+o.x;
        const turn=o.turns?.get(cell)??g.bytes[NAV+cell];
        if(!turn)break;
        r[0x6e]=turn&0xf0;
        if(!r[0x6e]||(turn&a)){
          w.setUint16(6,turn&15);s[0x30]=2;
        }
        break;
      }
      case 0x24:o.gone=true;break;
      case 0x3c:return g.clear(o,g);
      case 0x40:this.split(o);break;
      case 0x48:{
        const other=g.sprites.find(item=>item!==o&&!item.gone&&item.hp&&item.ai?.[0]===1&&g.near(o,item,a/64));
        if(other?.id===3001)g.hit(other,other.hp);
        return !!other;
      }
      case 0x4c:w.setUint16(6,1+Math.round(w.getUint16(0x70)/240)%8);break;
      case 0x50:{
        const aim=target();w.setUint16(0x78,aim);
        const delta=Math.abs(aim-w.getUint16(0x70));
        return (delta<=480||delta>=1440)&&g.clear(o,g);
      }
      case 0x2c:case 0x54:case 0x7c:this.forward(o,a,2*b);break;
      case 0x58:w.setUint16(0x70,(w.getUint16(6)-1)*240);break;
      case 0x5c:{
        const delta=heading(g.angle)-w.getUint16(0x70);
        r[0x7f]=Number(delta>=0?delta>=960:delta>=-960);
        break;
      }
      case 0x60:{
        w.setUint16(0x78,target());
        const crash=a===0x407,angle=w.getUint16(0x78)/turnUnits;
        g.projectiles.push({id:crash?'crashShot':'girlShot',x:o.x,y:o.y,
          dx:Math.cos(angle)/4,dy:Math.sin(angle)/4,angle,age:0,ticks:0,
          damage:leagueStats[crash?25:12],reach:crash ? .75 : 1});
        break;
      }
      case 0x70:this.change(o,a);break;
      case 0x80:this.captured=true;g.face=g.challenger;break; // Rebuild portrait from the second face buffer.
      default:throw Error('Unsupported CAI callback '+slot.toString(16));
    }
  }
}
