# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Private Issue 02 UDP downloads for league challenges."""
from dataclasses import dataclass
import hashlib
from itertools import groupby
from pathlib import Path
import select
import socket
import socketserver
import struct

import dial
from editor import maps

HEADER = struct.Struct('!BBHH')
MAP, SBL, FACE = 0x81, 0x82, 0x83
BLOCK = 512
VICTORY = -1
ORIGINAL_LAUNCH = b'0101000303502050aa029676ab0292240012030012345670'


def slot(layout):
    # Victory Lane is layout -1, followed by the six disc layouts.
    return 101 + layout


def launch(number, player, owner, initial, *, stamp):
    """Use the verified Issue 02 example for all remaining fields."""
    if not (100 <= number <= 9999 and 0 <= initial <= 9999999):
        raise ValueError('Invalid launch parameters')
    if not all(len(uid) == 5 and uid.isascii() and uid.isalnum() for uid in (player, owner)):
        raise ValueError('Invalid raider ID')
    arg = bytearray(ORIGINAL_LAUNCH)
    arg[2:6] = f'{number:04}'.encode()
    if len(stamp) != 6 or not stamp.isascii() or not stamp.isdigit():
        raise ValueError('Invalid challenge stamp')
    arg[6:8] = stamp[:2].encode()
    arg[11:15] = stamp[2:].encode()
    arg[16:21] = player.encode()
    arg[24:29] = owner.encode()
    arg[40:47] = f'{initial:07}'.encode()
    check = 0
    for i in range(len(arg)):
        if i in (15, 23, 31, 39, 47):
            arg[i] = ord('0') + check % 10
        check ^= arg[i]
    return bytes(arg)


ASSETS = Path(__file__).with_name('ramraid-data')
VICTORY_DIGEST = '2eb3c43c095c48bfde72b01cdcfdb8d616554362d2aaf847583f662828352a9e'
# Serve only the inspected Issue 02 files. In particular SBL is native game code.
DIGESTS = {
    'level000.map': 'de020d1ec4053bdabf1778a866593967e69cc378b06e7d16f928e0ba9028cf40',
    'chris.fce': 'cf13e57ab289aa37484cd11751131e67421a768b026f9389d6e29570725b58f9',
    'paulc.fce': 'f3d7b8a2182e93f62a62419ff9db785c00153f57f76f453a858225bd18264b73',
    'level02.cai': '43d6653b4e0c07e8bc4900e5f3cd5da10273bacb0463942bbd686c02fa738c39',
}


MAP_DIGESTS = (
    DIGESTS['level000.map'],
    '5f1a5d54943b6443bd665c36e1c48b23f69b8c506013a77f239820378e4e162d',
    '3faa093d551d399fb673e5dca5f902e41afdc192d9cd350f91aed89c4b914c3e',
    '33c6c29eaea8e0f24fed5291950f81068d43d891192aac81f7c83c1d5b46e78d',
    '4a01dc179b641d87c22d781aba501713a3021c13ea8b659cb51247e38f4c3ed7',
    '527da3e56a253e11afe45ed057f66e74432da109089d13d145af6b9fc6dcd579',
)
FACES = {'Paul': 'paulc.fce', 'Chris': 'chris.fce'}


def encode_map(raw):
    """Inverse of cdi_game 0x42982. Counts are unsigned bytes."""
    if len(raw) != 51200:
        raise ValueError('Expected a 51200-byte map')
    out = bytearray()
    for value, group in groupby(raw):
        remaining = sum(1 for _ in group)
        while remaining:
            n = min(255, remaining)
            if value == 0:
                out.extend((1, n))
            elif value == 1 or n >= 3:
                out.extend((0, n, value))
            else:
                out.extend([value] * n)
            remaining -= n
    # The decoder consumes every byte of the final fragment. Use only
    # complete, zero-output instructions (2 or 3 bytes), never bare zeros.
    pad = -len(out) % BLOCK
    if pad == 1:
        pad += BLOCK
    if pad % 2:
        out.extend((0, 0, 0))
        pad -= 3
    out.extend(b'\x01\x00' * (pad // 2))
    if len(out) > 32768:
        raise ValueError('Compressed map exceeds the CD-i receive buffer')
    return bytes(out)


DIRECTIONS = {1:(1,0), 2:(1,1), 3:(0,1), 4:(-1,1),
              5:(-1,0), 6:(-1,-1), 7:(0,-1), 8:(1,-1)}


def open_step(raw, x, y, facing, step=8):
    """Check all sprite steps to the next grid point, including doors."""
    dx, dy = DIRECTIONS[facing]
    for _ in range(64 // step):
        x += dx * step
        y += dy * step
        if not (0 <= x < 4096 and 0 <= y < 4096):
            return False
        packed = raw[0x5100 + (y // 16)*64 + x // 64]
        if (packed >> (6 - 2*((x // 16) % 4))) & 3:
            return False
    return True


def nav_index(x, y):
    return 0x9100 + (y // 64)*64 + x // 64


def trace_patrol(raw, x, y, facing, step=8, cells=None):
    """Return grid corners through the first repeated state, or no safe route."""
    if facing not in DIRECTIONS or x % 64 or y % 64 or not (0 <= x < 4096 and 0 <= y < 4096):
        return []
    points = [[x // 64, y // 64]]
    seen = set()
    while (x, y, facing) not in seen:
        seen.add((x, y, facing))
        if not open_step(raw, x, y, facing, step):
            return []
        dx, dy = DIRECTIONS[facing]
        x += dx * 64
        y += dy * 64
        if cells is not None:
            cells.add((x,y))
        turn = raw[nav_index(x, y)]
        if 0 < turn < 16 and turn != facing:
            if turn not in DIRECTIONS:
                return []
            points.append([x // 64, y // 64])
            facing = turn
    if points[-1] != [x // 64, y // 64]:
        points.append([x // 64, y // 64])
    return points


def enemy_patrols(raw, objects, cells=None):
    """Trace normal movement. Reactions and combat may select other AI states."""
    routes = {}
    for kind, x, y, facing, flags in objects:
        if kind == 8 or kind not in maps.PATROL_STEPS or (kind in maps.PATROL_HOLD and flags & 8):
            continue
        visited = set()
        path = trace_patrol(raw, x, y, facing, maps.PATROL_STEPS[kind], visited)
        if path:
            routes[f'{x//64},{y//64}'] = path
            if cells is not None:
                cells.update(visited)
    return routes


def face_patrol(raw, *, objects=None, tracks=None):
    """Keep existing loops or add a short return path to a download copy."""
    if len(raw) != 51200:
        raise ValueError('Unexpected map length')
    if objects is None:
        objects, _ = maps.table(raw, 0xa100, maps.RECORD)
    occupied = {(obj[1], obj[2]) for obj in objects}
    index = next((i for i, obj in enumerate(objects) if obj[0] == 8), None)
    if index is None:
        raise ValueError('Missing face token')
    _, x, y, facing, _ = objects[index]
    if trace_patrol(raw, x, y, facing):
        return raw
    # A nonzero NavGrid byte can belong to a switch or another sprite.
    if raw[nav_index(x, y)]:
        return None
    # Automatic face turns must not redirect an enemy on a shared straight.
    if tracks is None:
        tracks = set()
        enemy_patrols(raw, objects, tracks)
    if (x, y) in tracks:
        return None
    ends = {}
    for direction in (1, 3, 5, 7):
        dx, dy = DIRECTIONS[direction]
        point = x + dx*64, y + dy*64
        back = (direction + 3) % 8 + 1
        if (point not in occupied and point not in tracks and open_step(raw, x, y, direction)
                and not raw[nav_index(*point)] and open_step(raw, *point, back)):
            ends[direction] = point
    if not ends:
        return None
    # Prefer two sides and a sideways path across the original line of sight.
    def priority(d):
        return ((d + 3) % 8 + 1 in ends, (d - facing) % 4 == 2, d == facing)
    first = max(ends, key=priority)
    reverse = (first + 3) % 8 + 1
    a, b = ends[first], ends.get(reverse, (x, y))
    result = bytearray(raw)
    struct.pack_into('>H', result, 0xa102 + index*maps.RECORD.size + 6, first)
    result[nav_index(*a)] = reverse
    result[nav_index(*b)] = first
    return bytes(result)


def encode_moving_map(raw):
    """Return None if the face cannot move safely within the download limit."""
    patrol = face_patrol(raw)
    if patrol is raw:
        return encode_map(raw)
    if patrol is not None:
        try:
            encoded = encode_map(patrol)
        except ValueError:
            # Added turns can push a near-limit layout over 32 KiB.
            pass
        else:
            dial.event('RAM RAID face patrol added')
            return encoded
    dial.event('RAM RAID no safe patrol, using stationary face')
    return None


def verified(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('Unexpected Issue 02 asset: ' + path.name)
    return raw


@dataclass
class Library:
    """One verified snapshot per gateway process. Only published edits change at redial."""
    layouts: dict
    faces: dict
    ai: bytes
    victory: bytes | None = None
    victory_raw: bytes | None = None

    @property
    def layout_count(self):
        return len(self.layouts) + int(self.victory is not None)

    def download(self, challenge, raw=None):
        layout = challenge['layout']
        stationary = challenge['stationary']
        ai = self.ai.ljust(40 * BLOCK, b'\0')
        if layout == VICTORY:
            if not self.victory:
                raise ValueError('Victory Lane unavailable')
            player, owner = 'Chris', 'Paul'
            if not stationary and raw is None:
                raw = self.victory_raw
        else:
            player, owner = challenge['player_face'], challenge['owner_face']
        if raw is None:
            encoded = self.victory if layout == VICTORY else self.layouts[layout]
        else:
            encoded = None if stationary else encode_moving_map(raw)
            if encoded is None:
                stationary = True
                encoded = encode_map(raw)
        if stationary:
            # Use a private copy for this download only.
            ai = ai[:0x1fab] + b'\x00' + ai[0x1fac:]
        return {f'map {slot(layout):04}': encoded, 'player face': self.faces[player],
                'owner face': self.faces[owner], 'SBL 001': ai}


def load(directory=ASSETS):
    files = {name: verified(directory / name, digest) for name, digest in DIGESTS.items()}
    layouts = {0: encode_map(files['level000.map'])}
    for layout, digest in enumerate(MAP_DIGESTS[1:], 1):
        path = directory / f'level{layout:03}.map'
        try:
            layouts[layout] = encode_map(verified(path, digest))
        except (OSError, ValueError):
            dial.event('RAM RAID layout unavailable', path.name)
    faces = {name: files[path] for name, path in FACES.items()}
    ai = files['level02.cai']
    if ai[0x1fa6:0x1fae] != bytes.fromhex('206d001c70084e90'):
        raise ValueError('Unexpected face movement instruction')
    victory = victory_raw = None
    if (directory / 'victory.map').exists():
        victory_raw = verified(directory / 'victory.map', VICTORY_DIGEST)
        victory = encode_map(victory_raw)
        dial.event('RAM RAID maze 0100 available')
    return Library(layouts, faces, ai, victory, victory_raw)


def reply(request, assets, owner_name):
    if not assets or len(request) < HEADER.size:
        return None
    packet, command, resource, index = HEADER.unpack_from(request)
    if command == MAP:
        label = f'map {resource:04}'
        if label not in assets:
            return None
    elif command == FACE and resource == 0:
        # The launcher builds cdo + owner ID. The other face is the caller.
        label = 'owner face' if request[HEADER.size:].rstrip(b'\0') == owner_name else 'player face'
    elif command == SBL and resource == 1:
        label = 'SBL 001'
    else:
        return None
    data = assets[label]
    count = len(data) // BLOCK
    if index >= count:
        return None
    header = HEADER.pack(packet, command, count, index)
    return label, index, count, header + data[index*BLOCK:(index+1)*BLOCK]


class Game(socketserver.BaseRequestHandler):
    def response(self, request):
        return reply(request, self.server.assets, self.server.owner_name)

    def newer_request_waiting(self, sock):
        # The client requests one fragment at a time but doesn't verify the
        # reply index. A stalled modem can release retries and the next
        # request together. Only delay a repeat, and leave the queue intact.
        if not select.select([sock], [], [], 0.15)[0]:
            return False
        try:
            packet, peer = sock.recvfrom(1024, socket.MSG_PEEK | socket.MSG_DONTWAIT)
        except BlockingIOError:
            return False
        return peer == self.client_address and self.response(packet) is not None

    def handle(self):
        request, sock = self.request
        result = self.response(request)
        if result is None:
            # Do not log request data. The trailing field can be a subscriber ID.
            if len(request) >= HEADER.size:
                _, command, resource, index = HEADER.unpack_from(request)
                dial.event('RAM RAID unsupported request', hex(command), resource, index)
            return
        label, index, count, payload = result
        key = self.client_address, label, index
        if getattr(self.server, 'last_sent', None) == key and self.newer_request_waiting(sock):
            dial.event('RAM RAID skipped queued retry', label, index+1)
            return
        sock.sendto(payload, self.client_address)
        self.server.last_sent = key
        dial.event('RAM RAID sent', label, 'fragment', f'{index+1}/{count}')


if __name__ == '__main__':
    library = load()
    print('RAM RAID league layouts ready', library.layout_count)
    if library.victory:
        print('Victory Lane 0100', len(library.victory)//BLOCK, 'fragments')
    for layout, data in library.layouts.items():
        print(f'RAM RAID map {slot(layout):04}', len(data)//BLOCK, 'fragments')
