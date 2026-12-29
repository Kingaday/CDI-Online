"""Exercise the browser playtest against native editor output (Issue 02 + Node)."""
from pathlib import Path
import unittest

from .test_native import run_js

ROOT = Path(__file__).resolve().parents[1]


class PlayTests(unittest.TestCase):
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
