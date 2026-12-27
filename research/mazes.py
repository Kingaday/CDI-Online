"""Generate a private, offline RAM RAID map editor from the Issue 02 disc."""
import base64
import json
from pathlib import Path
from struct import Struct, unpack_from

if __package__:
    from .ramraid import folder, read, root
else:
    from ramraid import folder, read, root

RECORD = Struct('>5H')
SWITCH = Struct('>7H')
OUTPUT = Path(__file__).resolve().parents[1] / 'ramraid-maps.html'

# cdi_game ParseMap allocation branches and their diagnostic strings.
OBJECTS = {
    'Player and token': {1: 'Player start', 8: 'Face token'},
    'Enemies and hazards': {9: 'Bug', 16: 'Crash', 58: 'Boy', 3001: 'Mine',
                            3002: 'Girl', 3004: 'Virus', 3005: 'Surfer', 3006: 'Drone'},
    'Ammunition': {2007: 'Gun ammo', 2046: 'Missiles', 2048: 'Grenades'},
    'Keys': {5: 'Blue key', 6: 'Yellow key', 13: 'Red key'},
    'Health and power': {2012: 'Medikit', 2013: 'Power up', 2023: 'Power down'},
}
# Door type numbers share a namespace with each other, not with object IDs.
DOORS = {1: 'Regular door', 26: 'Blue door', 27: 'Yellow door', 28: 'Red door',
         51: 'Switch 51', 52: 'Power door (100+)'}
COLOURS = {5: '#54afff', 6: '#ffdc47', 13: '#ff5467', 26: '#54afff',
           27: '#ffdc47', 28: '#ff5467', 1: '#ffffff', 51: '#b892ff', 52: '#58efbc'}
ICONS = {1: 'S', 8: 'F', 9: 'B', 16: 'C', 58: 'b', 3001: 'M', 3002: 'G',
         3004: 'V', 3005: 'S', 3006: 'D', 2007: 'G', 2046: 'M', 2048: 'X',
         2012: '+', 2013: '↑', 2023: '↓'}


def table(data, offset, record):
    count, = unpack_from('>H', data, offset)
    start = offset + 2
    end = start + count * record.size
    if end > len(data):
        raise ValueError('Truncated map table')
    return list(record.iter_unpack(data[start:end])), end


def decode(data):
    if len(data) != 51200:
        raise ValueError('Unexpected Issue 02 map size')
    objects, offset = table(data, 0xa100, RECORD)
    switches, _ = table(data, offset, SWITCH)
    if sum(t == 1 for t, *_ in objects) != 1:
        raise ValueError('Expected one player start')
    edges = [i for i, texture in enumerate(data[:8192]) if texture]
    doors = []
    for x, y, kind, number, texture, left, right in switches:
        segments = [i for i in edges if data[i] == texture]
        if not segments:
            raise ValueError(f'Switch {number} has no wall')
        door = [kind, segments]
        if kind != 51:
            door.append([next(i for i in edges if data[i] == slot) for slot in (left, right)])
        doors.append(door)
    return dict(edges=edges, objects=objects, doors=doors)


def disc_data():
    files = folder(folder(root['game'])['rtfs'])
    maps = [read(*files[f'level{i:03}.map']) for i in range(10)]
    levels = [decode(raw) for raw in maps]
    payload = dict(levels=levels, groups=OBJECTS, doors=DOORS, colours=COLOURS, icons=ICONS)
    payload["raw"] = [base64.b64encode(raw).decode("ascii") for raw in maps]
    return payload


def build():
    payload = disc_data()
    template = Path(__file__).with_name('mazes.html').read_text(encoding='utf8')
    script = '\n'.join(Path(__file__).with_name(n).read_text(encoding='utf8')
                       for n in ('model.js', 'native.js', 'mazes.js'))
    return template.replace('/*DATA*/', json.dumps(payload)).replace('/*EDITOR*/', script)


if __name__ == '__main__':
    OUTPUT.write_text(build(), encoding='utf8')
    print(OUTPUT)
