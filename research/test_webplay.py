# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Exercise the browser playtest against native editor output (Issue 02 + Node)."""
import base64
from io import BytesIO
import json
from pathlib import Path
import wave
import unittest

from .test_native import run_js
from .graphics import graphics
from .audio import effects, tracks
from .ramraid import folder, read, root

ROOT = Path(__file__).resolve().parents[1]


def play_model():
    cai = read(*folder(folder(root['game'])['assets'])['level02.cai'])
    return ("data.cai='" + base64.b64encode(cai).decode() + "';\n" +
            (ROOT / 'pi/editor/play_ai.js').read_text() + (ROOT / 'pi/editor/play.js').read_text())


class PlayTests(unittest.TestCase):
    def test_disc_audio(self):
        rtfs = folder(folder(root['game'])['rtfs'])
        bank = json.loads(effects(read(*rtfs['level02.aud'])))
        self.assertEqual(len(bank), 55)
        for index, encoded in enumerate(bank):
            with wave.open(BytesIO(base64.b64decode(encoded))) as wav:
                self.assertEqual(wav.getframerate(), 37800 if index == 3 else 18900)
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 2)
                self.assertGreater(wav.getnframes(), 0)
                self.assertEqual(wav.getnframes() % (18*224), 0)
        for name, sizes in [('music.rtf', [905, 3676, 4087, 3165, 3489]), ('music2.rtf', [362, 71])]:
            self.assertEqual([len(t) for t in tracks(rtfs[name], len(sizes))], [n*2304 for n in sizes])

    def test_disc_art(self):
        game = folder(root['game'])
        assets = folder(game['assets'])
        faces = {n: read(*assets[n]) for n in ('chris.fce', 'paulc.fce')}
        art = graphics(folder(game['rtfs']), faces)
        view = (ROOT / 'pi/editor/play_view.js').read_text().split('\n{\n  const dialog=')[0]
        run_js(play_model() + view + 'const bank=' + art.decode() + ';' + """
const assert=require('node:assert/strict');
const draws=[];
let panorama;
const document={createElement(){
  return {getContext:()=>({
    drawImage:(tile,...coords)=>draws.push([tile.width,tile.height,...coords]),
    clearRect(){},fillRect(){},strokeRect(){},fillText(){},save(){},restore(){},translate(){},scale(){},
    createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
    putImageData:image=>{
      assert.ok(image.data.some(value=>value>0));
      if(image.data.length===2112*90*4)panorama=image.data;
    }
  })};
}};
const art=discArt(bank);
assert.equal(discArt({...bank,backdrop:null}).backdrop,null);
const sky=atob(bank.backdrop.sky);
assert.equal(sky.length,2080*20);
const pixel=(x,y)=>Array.from(panorama.slice((2112*y+x)*4,(2112*y+x)*4+4));
assert.deepEqual(pixel(16,0),[54,16,80,255]);
assert.deepEqual(pixel(16,40),[72,16,134,255]);
assert.deepEqual(pixel(256,40),[16,16,55,255]);
assert.deepEqual(pixel(16,45),[16,16,16,255]);
assert.deepEqual(pixel(16,89),[16,54,16,255]);
for(let y=21;y<=40;y++){
  for(let x=0;x<192;x++)assert.deepEqual(pixel(x,y),pixel(x+1920,y));
}
for(const [angle,column] of [[0,0],[Math.PI/2,480],[-Math.PI/2,1440],[2*Math.PI,0]]){
  art.backdrop(document.createElement().getContext(),angle,true);
  assert.deepEqual(draws.at(-1),[2112,90,column,0,192,90,0,25,640,309]);
}
assert.equal(Object.keys(bank.walls).length,33);
assert.equal(Object.keys(bank.hud).length,22);
for(const [w,h,b] of Object.values(bank.hud))assert.equal(atob(b).length,w*h);
assert.equal(discArt({...bank,hud:null}).cockpit,null);
for(const weapon of [1,2,3]){
  draws.length=0;
  art.cockpit(document.createElement().getContext(),{
    weapon,health:100,power:160,ammo:[49,2,10],keys:new Set([13,5,6]),
    fired:weapon,flash:.05,cooldown:.18,shots:1
  });
  assert.deepEqual(draws.slice(0,4),[[384,40,0,1],[32,178,352,40],[384,65,0,214],[28,178,0,40]]);
  assert.deepEqual(draws[10],[28,16,248,226]);
  assert.deepEqual(draws[13],[12,16,302,226]);
  assert.deepEqual(draws[16],[12,16,340,226]);
  if(weapon===1)assert.equal(draws[17][0],32);
  assert.deepEqual(draws.at(-1),[384,280,0,0,640,480]);
}
for(const [id,frames] of Object.entries(bank.walls)){
  for(const [i,pixels] of frames.entries()){
    assert.equal(atob(pixels).length,2048);
    assert.equal(art.wall(id,(i+.1)/6).width,64);
  }
}
const state={x:1,y:0,time:0,face:'Chris'};
const token={id:8,x:0,y:0,angle:0};
const chris=art.sprite(state,token);
assert.equal(chris.width,32);
state.face='Paul';
assert.notEqual(chris,art.sprite(state,token));
for(const id of [...Object.keys(data.groups['Enemies and hazards']),2013,2023,5,6,13,2007,2046,2048,2012]){
  const sprite={...token,id};
  const tile=art.sprite(state,sprite);
  assert.ok(tile.width);
  if([2007,2046,2048,2012].includes(id))assert.deepEqual([tile.width,tile.height],[16,32]);
  for(const [w,h,b] of Object.values(bank.sprites[id]))assert.equal(atob(b).length,w*h);
}
const crash={...token,id:16,ai:new Uint8Array(128),words:new DataView(new ArrayBuffer(128))};
crash.words.setUint16(0,0x104);
crash.ai[12]=1;
const walk=art.sprite(state,crash);
crash.ai[12]=16;
assert.notEqual(art.sprite(state,crash),walk);
crash.words.setUint16(0,0x303);
crash.ai[12]=1;
assert.notEqual(art.sprite(state,crash),walk);
state.time=1;
assert.notEqual(art.sprite(state,{...token,id:2013}),art.sprite({...state,time:0},{...token,id:2013}));

// Silicon Valley: keep redrawing the cockpit during a distant Drone death.
const game=new MazeRun(data.levels[0],originalBytes(0),{});
const drone=game.sprites.find(o=>o.id===3006);
game.sprites=[drone];
game.x=9;game.y=40;
const stack=[],markers=[];
let y=0;
const ctx=new Proxy({
  createLinearGradient:()=>({addColorStop(){}}),
  fillRect(x,y,w,h){
    if(this.fillStyle==='#ebce14')markers.push('arrow');
    if(x===319&&y===169&&w===2&&h===6)markers.push('crosshair');
  },
  save(){stack.push(y);},restore(){y=stack.pop();},translate(x,dy){y+=dy;}
},{get:(target,key)=>target[key]??(()=>{})});
const render=playView({height:480,getContext:()=>ctx});
render(game,false,false,art);
assert.deepEqual(markers.splice(0),Array(8).fill('arrow'));
render(game,false,false,null);
assert.deepEqual(markers.splice(0),['crosshair']);
render(game,false,true,art);
assert.deepEqual(markers,[]);
const fire=new Set(['Space']);
for(let i=0;i<80&&drone.ai[0]!==3;i++){
  game.angle=Math.atan2(drone.y-game.y,drone.x-game.x);
  game.tick(1/12,fire);
}
assert.equal(drone.ai[0],3);
assert.ok(Math.hypot(drone.x-game.x,drone.y-game.y)>5);
assert.ok(art.sprite(game,drone));
const oldArt=discArt({...bank,sprites:{...bank.sprites,cai301:undefined}});
assert.equal(oldArt.sprite(game,drone),undefined);
render(game,false,false,oldArt);
assert.throws(()=>render(game,false,false,{...art,sprite(){throw Error('test failure');}}),/test failure/);
assert.equal(y,0);assert.equal(stack.length,0);
for(let i=0;i<15;i++){
  render(game,false,false,art);
  assert.equal(y,0);assert.equal(stack.length,0);
  game.tick(1/12,fire);
}
assert.equal(game.health,100);
""")

    def test_turn_speed(self):
        run_js(play_model() + """
const assert=require('node:assert/strict');
const level=blank(),bytes=exportMap(level).bytes;
for(const fps of [30,60,120]){
  const g=new MazeRun(level,bytes,{});
  const right=new Set(['ArrowRight']),left=new Set(['ArrowLeft']);
  const check=angle=>assert.ok(Math.abs(g.angle-angle)<1e-8);
  g.turn(1);g.turn(0);check(Math.PI/180);
  for(let i=0;i<fps/10;i++)g.tick(1/fps,left);
  check(0);
  g.turn(0);
  g.turnSpeed=.1;
  g.turn(1);g.turn(0);check(Math.PI/900);
  g.turnSpeed=1;
  for(let i=0;i<fps;i++)g.tick(1/fps,right);
  const end=Math.PI/900+Math.PI/90+.9*2.35;
  check(end);
  g.tick(1/fps,new Set());check(end);
  g.tick(1/fps,left);check(end-Math.PI/90);
}
""")

    def test_combat(self):
        # Compare the preview against the parameter row selected by league launches.
        rtfs = folder(folder(root['game'])['rtfs'])
        row = read(*rtfs['miscdata.rtf'])[0xd400:0xd420]
        model = play_model()
        run_js(model + 'const row=' + json.dumps(list(row)) + ';' + """
const assert=require('node:assert/strict');
const slots={3001:3,3006:7,9:5,16:20,3004:9,3002:11,58:14,3005:17,8:23,2013:0,2023:1};
assert.deepEqual(healthIndex,slots);
assert.deepEqual(leagueStats,row.slice(0,28));
function arena(objects=[],wall=0){
  const level=blank();
  if(wall)edit(level,'wall',[wall,1],[wall,63]);
  for(const [id,x,y=3,dir=1] of objects)edit(level,'o'+id,null,[x,y],dir);
  return new MazeRun(level,exportMap(level).bytes,{});
}
function wait(g,frames,key){
  const keys=new Set(key?[key]:[]);
  for(let i=0;i<frames;i++)g.tick(1/60,keys);
}
for(const weapon of [1,2,3]){
  const g=arena([[9,10]]);
  g.weapon=weapon;g.ammo.fill(0);g.fire();
  assert.equal(g.shots,0);assert.equal(g.projectiles.length,0);
  assert.equal(g.sprites[0].hp,40);assert.match(g.message,/Out of/);
}
const gun=arena([[9,9],[9,12]]);
gun.ammo[0]=4;wait(gun,60,'Space');
assert.equal(gun.shots,4);assert.equal(gun.ammo[0],0);
assert.equal(gun.sprites[0].hp,0);assert.equal(gun.sprites[1].hp,40);
const wall=arena([[9,7]],6);
wall.fire();assert.equal(wall.sprites[0].hp,40);
wall.weapon=3;wall.ammo[2]=1;wait(wall,11);wall.fire();wait(wall,30);
assert.equal(wall.sprites[0].hp,40);
assert.equal(wall.health,100-row[26]);
const rocket=arena([[8,11],[9,11,4],[9,11,6]]);
rocket.weapon=3;rocket.ammo[2]=1;rocket.fire();
wait(rocket,1);assert.equal(rocket.projectiles.length,1);assert.equal(rocket.sprites[0].hp,100);
wait(rocket,60);assert.equal(rocket.projectiles.length,0);
assert.equal(rocket.sprites[0].hp,100-row[26]);
assert.equal(rocket.sprites[1].hp,0);assert.equal(rocket.sprites[2].hp,40);
assert.equal(rocket.health,100);
const grenade=arena([[8,10],[9,15]]);
grenade.weapon=2;grenade.ammo[1]=1;grenade.fire();wait(grenade,120);
assert.ok(grenade.projectiles[0].stopped);assert.equal(grenade.sprites[0].hp,100);
wait(grenade,10);assert.equal(grenade.sprites[0].hp,100-row[27]);
assert.equal(grenade.sprites[1].hp,0);assert.equal(grenade.health,100);
const bounce=arena([],7);
bounce.weapon=2;bounce.ammo[1]=1;bounce.fire();wait(bounce,23);
assert.ok(bounce.projectiles[0].dx<0);
wait(bounce,110);assert.equal(bounce.health,100-row[27]);
const mine=arena([[3001,5]]);wait(mine,5);assert.equal(mine.health,100);wait(mine,5);
assert.equal(mine.health,100-row[4]);assert.ok(mine.sprites[0].gone);
const heal=arena([[2012,4]]);heal.health=55;wait(heal,1);assert.equal(heal.health,85);
const skull=arena([[2023,4]]);wait(skull,1);assert.equal(skull.health,100-row[2]);
for(const [enemy,x,index] of [[16,18,21],[3002,10,12]]){
  const g=arena([[enemy,x,3,5]]);
  wait(g,50);assert.equal(g.projectiles.length,0);
  let fired=false;
  for(let i=0;i<600&&g.health===100;i++){
    wait(g,1);if(g.projectiles.length)fired=true;
  }
  assert.ok(fired);assert.equal(g.health,100-row[index]);
  if(enemy===16){wait(g,10);assert.ok(g.x<3);}
  const protectedRun=arena([[enemy,x,3,5]],7);wait(protectedRun,700);
  assert.equal(protectedRun.health,100);
}
""")

    def test_switches(self):
        run_js(play_model() + """
const assert=require('node:assert/strict');
let count=0;
for(const [i,level] of data.levels.entries()){
  const bytes=originalBytes(i),before=bytes.slice();
  for(const [x,y,kind,number,slot,left,right] of nativeTables(bytes).switches){
    const sounds=[],g=new MazeRun(level,bytes,{},null,id=>sounds.push(id));
    // Approach from a reachable side, with the control behind the player.
    const side=[[0,.5],[0,-.5],[.5,0],[-.5,0]].find(([dx,dy])=>g.free(x/64+dx,y/64+dy));
    assert.ok(side);
    g.x=x/64+side[0];g.y=y/64+side[1];g.angle=Math.atan2(side[1],side[0]);
    assert.equal(g.nearbySwitch().number,number);
    const key={26:5,27:6,28:13}[kind];
    if(key||kind===52){
      g.power=99;
      g.use();assert.deepEqual(sounds,[2]);assert.equal(g.open.size,0);
      assert.equal(g.textures[slot],bytes[TEX+slot]);
      if(key)g.keys.add(key);else g.power=100;
    }
    g.use();assert.deepEqual([...g.open],[number]);
    assert.equal(g.textures[slot],kind===51?74:kind===52?78:60);
    assert.equal(sounds.at(-1),kind===51?54:1);
    if(key)assert.ok(g.keys.has(key));
    if(kind===52)assert.equal(g.power,100);
    if(kind!==51){assert.equal(g.textures[left],2);assert.equal(g.textures[right],2);}
    const n=sounds.length;g.use();assert.equal(sounds.length,n);
    let unlocked=0;
    for(let v=0;v<256;v++)for(let u=0;u<256;u++){
      if(movement(bytes,u,v)!==2)continue;
      const match=bytes[NAV+(v>>2)*64+(u>>2)]===number;
      assert.equal(g.free(u/4,v/4),match);
      if(match)unlocked++;
    }
    assert.ok(unlocked);count++;
  }
  assert.deepEqual(bytes,before);
}
assert.equal(count,30);
const p=blank();
edit(p,'wall',[1,8],[63,8]);edit(p,'d51',null,[9.5,8]);
const b=exportMap(p).bytes,g=new MazeRun(p,b,{});
g.x=9.5;g.y=7;g.angle=Math.PI/2;
g.use();assert.equal(g.open.size,0);
assert.ok(!g.clear(g,{x:9.5,y:9}));
g.y+=1/64;g.use();
assert.equal(g.ray(0,1,g.x,g.y,true).material,74);
assert.ok(g.clear(g,{x:9.5,y:9}));
for(let i=0;i<40;i++)g.tick(1/60,new Set(['KeyW']));
assert.ok(g.y>8);
assert.equal(new MazeRun(p,b,{}).free(9.5,8),false);
""")

    def test_enemy_states(self):
        run_js(play_model() + """
const assert=require('node:assert/strict');
function encounter(id){
  const level=blank();
  edit(level,'o'+id,null,[12,3],1);
  return new MazeRun(level,exportMap(level).bytes,{});
}
const virus=encounter(3004);
for(let i=0;i<110&&virus.sprites.length===1;i++)virus.tick(1/12,new Set());
assert.equal(virus.sprites.length,5);
assert.equal(new Set(virus.sprites.map(o=>o.ai)).size,5);
for(const [id,reward] of [[3002,2013],[58,2007]]){
  const g=encounter(id),o=g.sprites[0];
  g.tick(1/12,new Set());
  g.hit(o,o.hp);
  for(let i=0;i<200;i++)g.tick(1/12,new Set());
  assert.equal(o.id,reward);assert.equal(o.hostile,false);
}
const seen=new Set();
for(const level of data.levels){
  const p=clone({format:'ramraid-1',name:'test',...level});
  const g=new MazeRun(p,exportMap(p).bytes,{});
  for(let i=0;i<600;i++){
    const live=g.sprites.filter(o=>o.ai&&!o.gone);
    if(!live.length)break;
    const target=live[Math.floor(i/40)%live.length];
    if(i%40===0){g.x=target.x+2;g.y=target.y;g.angle=i*.02;}
    g.health=100;g.outcome='';
    if(i%30===0)g.hit(target,i>280?255:10);
    g.tick(1/12,new Set());
    for(const o of live){
      seen.add(String(o.id));
      assert.ok(g.free(o.x,o.y));
    }
  }
}
for(const id of Object.keys(enemyTypes))assert.ok(seen.has(id));
""")

    def test_face_states(self):
        run_js(play_model() + """
const assert=require('node:assert/strict');
const p=blank();
edit(p,'o8',null,[8,3],1);
p.patrol=[[8,3],[8,5],[10,3],[8,3]];
const bytes=exportMap(p).bytes,before=bytes.slice();
const route={face:p.patrol},sounds=[];
const moving=new MazeRun(p,bytes,route),face=moving.sprites[0];
function ticks(g,n){for(let i=0;i<n;i++)g.tick(1/12,new Set());}
ticks(moving,1);
assert.deepEqual([face.x,face.y],[8,3]);
ticks(moving,1);
assert.deepEqual([face.x,face.y],[8,3.125]);
moving.hit(face,10);ticks(moving,15);
assert.deepEqual([face.x,face.y],[8,5]);
ticks(moving,16);
assert.deepEqual([face.x,face.y],[10,3]);
ticks(moving,16);
assert.deepEqual([face.x,face.y],[8,3]);
data.players=[{id:'owner',face:'Paul'}];
const g=new MazeRun(p,bytes,route,{stationary:true,owner_id:'owner'},id=>sounds.push(id));
const target=g.sprites[0];
ticks(g,10);
assert.deepEqual([target.x,target.y,g.face],[8,3,'Paul']);
g.x=7.5;ticks(g,1);
assert.equal(g.health,70);assert.equal(g.enemies.pushTicks,5);
ticks(g,1);assert.ok(g.x<7.5);
g.x=5;g.hit(target,100);ticks(g,1);
assert.equal(target.ai[0x6b],2);assert.equal(sounds.at(-1),45);
g.x=7.5;g.enemies.pushTicks=0;ticks(g,1);
assert.equal(g.health,40);g.x=5;
for(let i=1;i<=8;i++){
  assert.equal(target.ai[12],i);assert.equal(g.face,'Paul');ticks(g,3);
}
assert.equal(g.face,'Chris');assert.equal(g.outcome,'');
g.setChallenger('Paul');assert.equal(g.face,'Paul');
g.setChallenger('');assert.equal(g.face,'Chris');
for(let i=8;i>=1;i--){
  ticks(g,3);assert.equal(target.ai[12],i);assert.equal(g.outcome,'');
}
ticks(g,3);assert.equal(g.outcome,'Below target');
assert.equal(g.replay,0);
assert.equal(g.enemies.faceFrames.length,52);
assert.ok(g.enemies.faceFrames.at(-1).captured);
assert.equal(g.enemies.faceFrames.at(-1).cycle,1);
assert.deepEqual(bytes,before);
const fallback=new MazeRun(p,bytes,{});
ticks(fallback,25);assert.equal(fallback.sprites[0].y,3);
""")

    def test_playtest(self):
        model = play_model()
        lane = (ROOT / 'research/victory.js').read_text().split('console.log')[0]
        run_js(model + lane + """
const assert=require('node:assert/strict');
const route={face:[[42,32],[42,33],[42,31],[42,32]]};
const before=JSON.stringify(maze);
const sounds=[];
const play=()=>new MazeRun(maze,result.bytes,route,{stationary:true,power:110},id=>sounds.push(id));
const g=play();
assert.equal(g.ray(1,0).t,20);
assert.equal(g.ray(1,0).material,34);
assert.equal(g.ray(0,-1).t,2);
for(let i=0;i<320;i++)g.tick(1/60,new Set(['KeyW']));
assert.equal(g.power,160);
assert.equal(g.sprites.find(o=>o.id===8).y,32);
g.fire();
assert.equal(g.outcome,'');
assert.equal(g.sprites.find(o=>o.id===8).hp,90);
for(let i=0;i<90;i++)g.tick(1/60,new Set(['Space']));
assert.equal(g.outcome,'');
assert.equal(g.face,'Chris');
for(let i=0;i<270;i++)g.tick(1/60,new Set());
assert.equal(g.face,'Paul');
assert.equal(g.outcome,'Target reached');
assert.deepEqual(g.ammo,[40,0,0]);
const supplies=blank();
for(const [i,id] of [2007,2048,2046].entries())edit(supplies,'o'+id,null,[4+i,3],1);
const inventory=new MazeRun(supplies,exportMap(supplies).bytes,{});
for(let i=0;i<60;i++)inventory.tick(1/60,new Set(['KeyW']));
assert.deepEqual(inventory.ammo,[70,3,10]);
inventory.weapon=2;inventory.fire();assert.deepEqual(inventory.ammo,[70,2,10]);
inventory.cooldown=0;inventory.weapon=3;inventory.fire();assert.deepEqual(inventory.ammo,[70,2,9]);
assert.deepEqual(sounds,[...Array(16).fill(35),...Array(9).fill([3,41]).flat(),3,45]);
assert.equal(JSON.stringify(maze),before);
const early=play();
early.fire();
assert.equal(early.sprites.find(o=>o.x===25).hp,10);
assert.equal(early.outcome,'');
early.x=40;
for(let i=0;i<120;i++)early.tick(1/60,new Set(['Space']));
for(let i=0;i<270;i++)early.tick(1/60,new Set());
assert.equal(early.outcome,'Below target');
const moving=new MazeRun(maze,result.bytes,route);
for(let i=0;i<100;i++)moving.tick(1/60,new Set(['KeyA']));
assert.ok(moving.y>30&&moving.y<31);
assert.notEqual(moving.sprites.find(o=>o.id===8).y,32);
const p=blank();
edit(p,'wall',[1,22],[63,22]);
edit(p,'d26',null,[14.5,22]);
linkPassage(p,0,[25,22],[27,22]);
edit(p,'o3006',null,[14,24],1);
p.enemyPatrols={'14,24':[[14,24],[16,24],[14,24]]};
const h=new MazeRun(p,exportMap(p).bytes,{});
assert.equal(h.hasFace,false);
h.x=14.5;h.y=21.5;h.angle=Math.PI/2;
h.fire();assert.ok(!h.sprites[0].gone);
h.use();assert.equal(h.free(26,22.25),false);
h.keys.add(5);h.use();assert.equal(h.free(26,22.25),true);
for(let i=0;i<33;i++)h.tick(1/12,new Set());
assert.equal(h.sprites[0].x,16);
for(let i=0;i<32;i++)h.tick(1/12,new Set());
assert.equal(h.sprites[0].x,14);
""")
