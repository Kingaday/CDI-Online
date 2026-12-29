"""Offline compiler checks. Requires the Issue 02 image and Node.js 18+."""
import base64
import json
from pathlib import Path
import subprocess
import unittest

from .mazes import decode, disc_data

HERE = Path(__file__).resolve().parents[1] / 'pi' / 'editor'


def run_js(source):
    scripts = [HERE.joinpath(n).read_text() for n in ('model.js', 'native.js')]
    program = '\n'.join(['const data = ' + json.dumps(disc_data()) + ';', *scripts, source])
    return subprocess.check_output(['node'], input=program, text=True)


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
