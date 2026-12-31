// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

// Run after model.js and native.js with the editor data loaded.
const maze = blank();
maze.name = 'Victory Lane';
for (const [a,b] of [[[22,30],[44,30]],[[44,30],[44,34]],
                     [[44,34],[22,34]],[[22,34],[22,30]]]) {
  edit(maze,'wall',a,b);
}
edit(maze,'o1',null,[24,32],1);
for (let x=25;x<=40;x++) edit(maze,'o2013',null,[x,32],7);
edit(maze,'o8',null,[42,32],1);
const result = exportMap(maze);
if (result.index !== -1) throw Error('Expected a custom layout');
for (let x=24*4;x<=42*4;x++) {
  if (movement(result.bytes,x,32*4)) throw Error('Blocked victory lane');
}
console.log(JSON.stringify([maze,Buffer.from(result.bytes).toString('base64')]));
