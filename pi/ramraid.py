"""Private Issue 02 UDP downloads for test and league games."""
import hashlib
from itertools import groupby
from pathlib import Path
import select
import socket
import socketserver
import struct

import dial

HEADER = struct.Struct('!BBHH')
MAP, SBL, FACE = 0x81, 0x82, 0x83
BLOCK = 512
ORIGINAL_LAUNCH = b'0101000303502050aa029676ab0292240012030012345670'


def launch(number, player, owner, initial, increment=20, stamp='030205'):
    """Use the verified Issue 02 example for all remaining fields."""
    if not (100 <= number <= 106 and 0 <= initial <= 9999999 and 0 <= increment <= 99):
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
    arg[35:37] = f'{increment:02}'.encode()
    arg[40:47] = f'{initial:07}'.encode()
    check = 0
    for i in range(len(arg)):
        if i in (15, 23, 31, 39, 47):
            arg[i] = ord('0') + check % 10
        check ^= arg[i]
    return bytes(arg)


POWER_TEST = launch(100, 'aa001', 'aa002', 500, 5)
OWNER_NAMES = {b'cdo' + arg[24:29] for arg in (ORIGINAL_LAUNCH, POWER_TEST)}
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


def layouts(directory=ASSETS):
    """A missing or damaged optional layout must not disable Victory Lane."""
    maps = {}
    for layout, digest in enumerate(MAP_DIGESTS):
        path = directory / f'level{layout:03}.map'
        try:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError('Incorrect disc map')
            maps[layout] = encode_map(raw)
        except (OSError, ValueError):
            dial.event('RAM RAID layout unavailable', path.name)
    return maps


def load(directory=ASSETS, *, challenge=None, maps=None):
    files = {}
    for name, digest in DIGESTS.items():
        raw = (directory / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Unexpected Issue 02 asset: ' + name)
        files[name] = raw
    maze = files['level000.map']
    ai = files['level02.cai']
    if challenge is not None:
        layout = challenge['layout']
        return {
            f'map {101 + layout:04}': maps[layout],
            'player face': files[FACES[challenge['player_face']]],
            'owner face': files[FACES[challenge['owner_face']]],
            'SBL 001': ai.ljust(40 * BLOCK, b'\0'),
        }
    if (directory / 'victory.map').exists():
        maze = (directory / 'victory.map').read_bytes()
        if hashlib.sha256(maze).hexdigest() != VICTORY_DIGEST:
            raise ValueError('Unexpected Victory Lane asset: victory.map')
        # Face state 1 calls SBL_Forward with MOVEQ #8,D0 at 0x1faa.
        # Change only its step size in the verified, in-memory download.
        if ai[0x1fa6:0x1fae] != bytes.fromhex('206d001c70084e90'):
            raise ValueError('Unexpected face movement instruction')
        ai = ai[:0x1fab] + b'\x00' + ai[0x1fac:]
        dial.event('RAM RAID maze 0100 - Victory Lane - stationary face')
    return {
        'map 0100': encode_map(maze),
        'player face': files['chris.fce'],
        'owner face': files['paulc.fce'],
        'SBL 001': ai.ljust(40 * BLOCK, b'\0'),
    }


def reply(request, assets, owners=OWNER_NAMES):
    if len(request) < HEADER.size:
        return None
    packet, command, resource, index = HEADER.unpack_from(request)
    if command == MAP:
        label = f'map {resource:04}'
        if label not in assets:
            return None
    elif command == FACE and resource == 0:
        # The launcher builds cdo + owner ID. The other face is the caller.
        label = 'owner face' if request[HEADER.size:].rstrip(b'\0') in owners else 'player face'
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
        return reply(request, self.server.assets, getattr(self.server, 'owners', OWNER_NAMES))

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
    maps = layouts()
    print('RAM RAID league layouts ready', len(maps))
    for label, blob in load().items():
        print('RAM RAID', label, len(blob)//BLOCK, 'fragments')
