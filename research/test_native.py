# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Offline compiler checks. Requires the Issue 02 image and Node.js 18+."""
import base64
import json
import unittest

from pi.editor.maps import decode
from .extract_ramraid import disc_maps, run_compiler


def run_js(source):
    return run_compiler(disc_maps(), source)


class NativeMapTests(unittest.TestCase):
    def test_disc_geometry(self):
        run_js("""
const assert = require('node:assert/strict');
data.levels.forEach((level,i)=>{
  const p=clone({format:'ramraid-1',name:'test',...level});
  const original=originalBytes(i);
  assert.deepEqual(exportMap(p).bytes,original);
  const legacy=clone(p);
  for(const d of legacy.doors)d.length=2;
  assert.deepEqual(exportMap(legacy).bytes,original);
  const rebuilt=compileLayout(p);
  for(let y=5;y<251;y++)for(let x=5;x<251;x++){
    const state=movement(rebuilt,x,y);
    assert.equal(state,movement(original,x,y),'level '+i+' at '+x+','+y);
    if(state===2){
      const offset=NAV+(y>>2)*64+(x>>2);
      const oldSwitch=nativeTables(original).switches[rebuilt[offset]-1];
      assert.equal(original[offset],oldSwitch[3]);
    }
  }
  for(const num of new Set(rebuilt.subarray(SECTOR,VIS))){
    if(num)assert.ok(rebuilt[VIS+num*32+(num>>3)]&(128>>(num&7)));
  }
  p.objects[0][3]=p.objects[0][3]%8+1;
  const edited=exportMap(p).bytes;
  assert.deepEqual(edited.slice(0,RECORDS),original.slice(0,RECORDS));
  assert.deepEqual(nativeTables(edited).objects,p.objects);
  assert.deepEqual(nativeTables(edited).switches,nativeTables(original).switches);
});
""")

    def test_custom_map(self):
        output = run_js("""
const assert=require('node:assert/strict');
const p=blank();
edit(p,'wall',[1,22],[63,22]);
edit(p,'d26',null,[14.5,22]);
assert.throws(()=>exportMap(p),/Link passage/);
assert.equal(linkPassage(p,0,[25,22],[27,22]),undefined);
edit(p,'o5',null,[8,10],1);
edit(p,'o8',null,[44,39],3);
const {bytes,index}=exportMap(p);
assert.equal(index,-1);
assert.equal(movement(bytes,20*4,22*4),3);
assert.equal(movement(bytes,26*4,22*4+1),2);
assert.equal(bytes[NAV+22*64+26],1);
assert.equal(bytes[TEX+bytes[4096+22*64+14]],70);
console.log(JSON.stringify([p,Buffer.from(bytes).toString('base64')]));
""")
        project, encoded = json.loads(output)
        raw = base64.b64decode(encoded)
        self.assertEqual(len(raw), 51200)
        parsed = decode(raw)
        for key in ('objects', 'doors', 'edges'):
            expected = project[key]
            actual = json.loads(json.dumps(parsed[key]))
            if key == 'edges':
                self.assertCountEqual(expected, actual)
            else:
                self.assertEqual(expected, actual)

    def test_face_patrol(self):
        run_js("""
const assert=require('node:assert/strict');
const maze=blank();
edit(maze,'o8',null,[20,20],1);
const route=patrol=>exportMap({...maze,patrol}).bytes;
const start=[20,20];
const shuttle=route([start,[20,22],[20,18],start]);
assert.equal(nativeTables(shuttle).objects[1][3],3);
assert.equal(shuttle[NAV+20*64+20],0);
assert.equal(shuttle[NAV+22*64+20],7);
assert.equal(shuttle[NAV+18*64+20],3);
const square=route([start,[22,20],[22,22],[20,22],start]);
assert.equal(square[NAV+20*64+20],1);
assert.equal(square[NAV+20*64+22],3);
assert.equal(square[NAV+22*64+22],5);
assert.equal(square[NAV+22*64+20],7);
const diagonal=route([start,[22,22],start]);
assert.equal(diagonal[NAV+22*64+22],6);
assert.throws(()=>route([start,[22,21],start]),/diagonal/);
assert.throws(()=>route([start,[22,20]]),/close the patrol/);
assert.throws(()=>route([start,[22,20],[21,20],[21,22],[20,22],start]),/Conflicting/);
edit(maze,'wall',[21,18],[21,23]);
assert.throws(()=>route([start,[22,20],start]),/Wall or door/);
edit(maze,'d26',null,[21,18.5]);
linkPassage(maze,0,[21,19],[21,21]);
assert.throws(()=>route([start,[22,20],start]),/Wall or door/);
""")

    def test_enemy_routes(self):
        run_js("""
const assert=require('node:assert/strict');
const maze=blank();
edit(maze,'o8',null,[40,40],1);
maze.patrol=[[40,40],[42,40],[40,40]];
maze.enemyPatrols={};
const kinds=[9,16,58,3002,3005,3006,9];
kinds.forEach((kind,i)=>{
  const x=6+5*i;
  edit(maze,'o'+kind,null,[x,10],1);
  if(data.patrolHold.includes(kind))maze.objects.at(-1)[4]=15;
  maze.enemyPatrols[x+',10']=[[x,10],[x,14],[x+2,14],[x+2,10],[x,10]];
});
const {bytes}=exportMap(maze);
const {objects}=nativeTables(bytes);
kinds.forEach((kind,i)=>{
  const x=6+5*i;
  assert.deepEqual(objects[i+2],[kind,x*64,640,3,7]);
  assert.equal(bytes[NAV+10*64+x],3);
  assert.equal(bytes[NAV+14*64+x],1);
  assert.equal(bytes[NAV+14*64+x+2],7);
  assert.equal(bytes[NAV+10*64+x+2],5);
});
assert.equal(bytes[NAV+40*64+40],1);
assert.deepEqual(exportMap(clone(maze)).bytes,bytes);
assert.match(edit(maze,'move',[6,10],[5,10]),/Reset/);
edit(maze,'erase',null,[6,10]);
assert.ok(!maze.enemyPatrols['6,10']);
assert.deepEqual(nativeTables(exportMap(maze).bytes).objects[2],[16,704,640,3,7]);
const clash=blank();
edit(clash,'o8',null,[10,10],1);
edit(clash,'o9',null,[12,12],1);
clash.patrol=[[10,10],[14,10],[10,10]];
clash.enemyPatrols={'12,12':[[12,12],[12,10],[12,12]]};
assert.throws(()=>exportMap(clash),/Patrol conflict/);
clash.enemyPatrols['12,12']=[[12,12],[12,8],[12,12]];
assert.equal(exportMap(clash).bytes[NAV+10*64+12],0);
for(const id of [3001,3004]){
  clash.objects[2][0]=id;
  assert.throws(()=>exportMap(clash),/Invalid RAM RAID project/);
}
""")

    def test_invalid_export(self):
        run_js("""
const assert=require('node:assert/strict');
let p=blank();
p.edges.pop();
assert.throws(()=>exportMap(p),/outside wall/);
p=blank();
edit(p,'wall',[3,2],[3,4]);
assert.throws(()=>exportMap(p),/Player start/);
p=blank();
for(let i=0;i<41;i++)edit(p,'d51',null,[i+5.5,12]);
assert.throws(()=>exportMap(p),/40 switch/);
p=blank();
for(let i=0;i<101;i++)edit(p,'o9',null,[5+i%20,10+Math.floor(i/20)],1);
assert.throws(()=>exportMap(p),/100 normal/);
""")
