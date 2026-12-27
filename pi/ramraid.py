"""Private Issue 02 UDP downloads for the built-in network example."""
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
ASSETS = Path(__file__).with_name('ramraid-data')
VICTORY_DIGEST = '2eb3c43c095c48bfde72b01cdcfdb8d616554362d2aaf847583f662828352a9e'
# Serve only the inspected Issue 02 files. In particular SBL is native game code.
DIGESTS = {
    'level000.map': 'de020d1ec4053bdabf1778a866593967e69cc378b06e7d16f928e0ba9028cf40',
    'chris.fce': 'cf13e57ab289aa37484cd11751131e67421a768b026f9389d6e29570725b58f9',
    'paulc.fce': 'f3d7b8a2182e93f62a62419ff9db785c00153f57f76f453a858225bd18264b73',
    'level02.cai': '43d6653b4e0c07e8bc4900e5f3cd5da10273bacb0463942bbd686c02fa738c39',
}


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


def load(directory=ASSETS):
    files = {}
    for name, digest in DIGESTS.items():
        raw = (directory / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Unexpected Issue 02 asset: ' + name)
        files[name] = raw
    maze = files['level000.map']
    ai = files['level02.cai']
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


def reply(request, assets):
    if len(request) < HEADER.size:
        return None
    packet, command, resource, index = HEADER.unpack_from(request)
    if command == MAP and resource == 100:
        label = 'map 0100'
    elif command == FACE and resource == 0:
        # The launcher builds cdo + owner ID. The other face is the caller.
        label = 'owner face' if request[HEADER.size:].rstrip(b'\0') == b'cdoab029' else 'player face'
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
        return peer == self.client_address and reply(packet, self.server.assets) is not None

    def handle(self):
        request, sock = self.request
        result = reply(request, self.server.assets)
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
    for label, blob in load().items():
        print('RAM RAID', label, len(blob)//BLOCK, 'fragments')
