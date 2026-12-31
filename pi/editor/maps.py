# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Shared Issue 02 map decoder and editor renderer."""
import base64
import json
from pathlib import Path
from struct import Struct, unpack_from

RECORD = Struct('>5H')
SWITCH = Struct('>7H')
HERE = Path(__file__).parent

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


# Class 1 sprites with a forward step followed by the NavGrid callback.
PATROL_STEPS = {8: 8, 9: 4, 16: 8, 58: 4, 3002: 4, 3005: 16, 3006: 8}
PATROL_HOLD = (9, 58, 3002)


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
    if len(objects) > 102 or len(switches) > 40:
        raise ValueError("Too many objects or switches")
    edges = [i for i, texture in enumerate(data[:8192]) if texture]
    doors = []
    for x, y, kind, number, texture, left, right in switches:
        segments = [i for i in edges if data[i] == texture]
        if not segments:
            raise ValueError(f'Switch {number} has no wall')
        door = [kind, segments]
        if kind != 51:
            try:
                door.append([next(i for i in edges if data[i] == slot) for slot in (left, right)])
            except StopIteration:
                raise ValueError('Missing passage wall') from None
        doors.append(door)
    return dict(edges=edges, objects=objects, doors=doors)


def payload_for(maps):
    levels = [decode(raw) for raw in maps]
    payload = dict(levels=levels, patrolSteps=PATROL_STEPS, patrolHold=PATROL_HOLD, groups=OBJECTS, doors=DOORS, colours=COLOURS, icons=ICONS)
    payload["raw"] = [base64.b64encode(raw).decode("ascii") for raw in maps]
    return payload


def build(payload):
    template = (HERE / 'mazes.html').read_text(encoding='utf8')
    script = '\n'.join((HERE / n).read_text(encoding='utf8')
                       for n in ('model.js', 'native.js', 'patrol.js', 'mazes.js', 'league.js', 'play_ai.js', 'play.js', 'play_audio.js', 'play_view.js'))
    return template.replace('/*DATA*/', json.dumps(payload, separators=(',', ':')).replace('<', r'\u003c')).replace('/*EDITOR*/', script)
