"""Exercise the browser playtest against native editor output (Issue 02 + Node)."""
from pathlib import Path
import unittest

from .test_native import run_js
from .graphics import graphics
from .ramraid import folder, read, root

ROOT = Path(__file__).resolve().parents[1]


class PlayTests(unittest.TestCase):
    def test_disc_art(self):
        game = folder(root['game'])
        assets = folder(game['assets'])
        faces = {n: read(*assets[n]) for n in ('chris.fce', 'paulc.fce')}
        art = graphics(folder(game['rtfs']), faces)
        view = (ROOT / 'pi/editor/play_view.js').read_text().split('// Schematic fallback')[0]
        run_js(view + 'const bank=' + art.decode() + ';' + """
const assert=require('node:assert/strict');
const document={createElement(){
  return {getContext:()=>({
    createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
    putImageData:image=>assert.ok(image.data.some(value=>value>0))
  })};
}};
const art=discArt(bank);
assert.equal(Object.keys(bank.walls).length,29);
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
const play=()=>new MazeRun(maze,result.bytes,route,{stationary:true,power:110});
const g=play();
assert.equal(g.ray(1,0).t,20);
assert.equal(g.ray(1,0).material,34);
assert.equal(g.ray(0,-1).t,2);
for(let i=0;i<320;i++)g.tick(1/60,new Set(['KeyW']));
assert.equal(g.power,160);
assert.equal(g.sprites.find(o=>o.id===8).y,32);
g.fire();
assert.equal(g.outcome,'Target reached');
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
