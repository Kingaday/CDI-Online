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
        view = (ROOT / 'pi/editor/play_view.js').read_text().split('// Schematic fallback')[0]
        run_js(view + 'const bank=' + art.decode() + ';' + """
const assert=require('node:assert/strict');
const draws=[];
const document={createElement(){
  return {getContext:()=>({
    drawImage:(tile,...coords)=>draws.push([tile.width,tile.height,...coords]),
    clearRect(){},save(){},restore(){},translate(){},scale(){},
    createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
    putImageData:image=>assert.ok(image.data.some(value=>value>0))
  })};
}};
const art=discArt(bank);
assert.equal(Object.keys(bank.walls).length,29);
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
  assert.equal(draws[17][0],weapon===1?32:16);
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
state.time=1;
assert.notEqual(art.sprite(state,{...token,id:2013}),art.sprite({...state,time:0},{...token,id:2013}));
""")

    def test_playtest(self):
        model = (ROOT / 'pi/editor/play.js').read_text()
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
assert.equal(g.outcome,'Target reached');
assert.deepEqual(g.ammo,[49,0,0]);
const supplies=blank();
for(const [i,id] of [2007,2048,2046].entries())edit(supplies,'o'+id,null,[4+i,3],1);
const inventory=new MazeRun(supplies,exportMap(supplies).bytes,{});
for(let i=0;i<60;i++)inventory.tick(1/60,new Set(['KeyW']));
assert.deepEqual(inventory.ammo,[70,3,10]);
inventory.weapon=2;inventory.fire();assert.deepEqual(inventory.ammo,[70,2,10]);
inventory.cooldown=0;inventory.weapon=3;inventory.fire();assert.deepEqual(inventory.ammo,[70,2,9]);
assert.deepEqual(sounds,[...Array(16).fill(35),3,45]);
assert.equal(JSON.stringify(maze),before);
const early=play();
early.fire();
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
const h=new MazeRun(p,exportMap(p).bytes,{'14,24':[[14,24],[16,24],[14,24]]});
assert.equal(h.hasFace,false);
h.x=14.5;h.y=21;h.angle=Math.PI/2;
h.fire();assert.ok(!h.sprites[0].gone);
h.use();assert.equal(h.free(26,22.25),false);
h.keys.add(5);h.use();assert.equal(h.free(26,22.25),true);
h.tick(.02,new Set());assert.ok(h.sprites[0].x>14);
""")
