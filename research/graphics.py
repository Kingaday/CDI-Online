# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Decode the supplied Issue 02 level banks for private browser playtests."""
from base64 import b64encode
from hashlib import sha256
import json
import re
import struct

from .ramraid import read

# Map object IDs by sprite (class, subtype), from cdi_game's ParseMap.
OBJECT = {
    (1, 1): 3001, (1, 2): 3006, (1, 3): 9, (1, 4): 16, (1, 5): 3004,
    (1, 6): 3002, (1, 7): 58, (1, 8): 3005, (1, 9): 2013, (1, 10): 2023,
    (2, 1): 2048, (2, 2): 2012, (2, 3): 2046, (2, 4): 13,
    (2, 5): 5, (2, 6): 6, (2, 7): 2007,
}
PROJECTILES = {(4, 1): 'grenade', (4, 2): 'missile', (4, 3): 'girlShot', (4, 7): 'crashShot'}
BANKS = {
    'level02.aud': '13d28c6c42339228bc9f288a5fe73632dae818f8f714c74dd131ae34db882770',
    'level02.tex': '452b2f843f483170dcc1da819491063b3e2ce85f3f56a683341d75a705726910',
    'level02.spr': '003741512a869bfb995eceb14a04ea89332ee14c89b352122ef057ee99b14069',
}


def encode(raw):
    return b64encode(raw).decode('ascii')


def backdrop(raw):
    """Decode the Issue 02 skyline and five changing CLUT entries."""
    # cdi_game 0xb582 draws twenty 2080-byte rows from the horizon upwards.
    sky = raw[0x188:0xa408]
    # PLF contains five four-byte instructions per line. Each group repeats
    # four times. No-ops retain the preceding RGB values, including at the end.
    commands = raw[0xa40c:0xc3ec]
    colours = [bytes(3)] * 5
    rows = bytearray()
    for line in range(0, 432, 4):  # Extend the last colour to a symmetric 90 rows.
        for op, r, g, b in struct.iter_unpack('4B', commands[line*20:line*20+20]):
            if 0x81 <= op <= 0x85:
                colours[op-0x81] = bytes((r, g, b))
        if line >= 72:
            rows.extend(b''.join(colours))
    return dict(sky=encode(sky), colours=encode(rows))


def cockpit(raw):
    """Keep the PIC indices used by cdi_game's display routines."""
    pictures = {}
    for index, marker in enumerate(re.finditer(rb'PIC\x00', raw)):
        if index > 20 and index != 36:
            continue
        words, height = struct.unpack_from('>HH', raw, marker.end())
        width = words * 4
        start = marker.end() + 4
        pixels = raw[start:start + width*height]
        # PIC data is row-major. Use the same column format as sprite tiles.
        columns = b''.join(pixels[x::width] for x in range(width))
        pictures[index] = [width, height, encode(columns)]
    return pictures


def graphics(rtfs, faces):
    walls, sprites = {}, {}
    output = dict(walls=walls, sprites=sprites)
    for name, digest in BANKS.items():
        raw = read(*rtfs[name])
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f'Unexpected Issue 02 graphics bank: {name}')
        if name == 'level02.tex':
            output['hud'] = cockpit(raw)
            output['backdrop'] = backdrop(raw)
        # The mixed .aud bank starts with passage and switch textures.
        if name == 'level02.aud':
            raw = raw[1028:40358]
        else:
            output[raw[:3].decode()] = encode(raw[4:388])
        # The banks mix wall and sprite records. Keep the bright half-panel
        # and reflect it at draw time. A column includes two guard samples.
        for marker in re.finditer(rb'TEX\x00', raw):
            start = marker.end()
            material = raw[start]
            pos = start + 6
            frames = []
            while raw[pos-4] == 0:
                frames.append(encode(b''.join(raw[i+1:i+65] for i in range(pos, pos+2112, 66))))
                pos += (2112 if raw[pos-3] == 128 else 4224) + 4
            walls[material] = frames
        for marker in re.finditer(rb'SPR\x00', raw):
            start = marker.end()
            identity = tuple(raw[start:start+2])
            obj = OBJECT.get(identity) or PROJECTILES.get(identity)
            if identity[0] == 3 or identity in ((1, 12), (1, 13)):
                obj = f'cai{identity[0]}{identity[1]:02x}'
            if not obj:
                continue
            frames = sprites[obj] = {}
            pos = start + 2
            # Five view angles per cycle. Later cycles include attack poses.
            for index in range(80):
                height, shift = raw[pos+2:pos+4]
                pos += 6
                if height:
                    width = 64 >> shift
                    end = pos + width * height
                    frames[index] = [width, height, encode(raw[pos:end])]
                    pos = end
    for player, name in [('Paul', 'paulc.fce'), ('Chris', 'chris.fce')]:
        sprites[player] = {0: [32, 32, encode(faces[name])]}
    return json.dumps(output, separators=(',', ':')).encode()
