# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Inspect RAM RAID on Issue 02 without extracting files or contacting a server."""
from hashlib import sha256
from ipaddress import IPv4Address
import re
import sys

if __package__:
    from .disc import directory, read, root
else:
    from disc import directory, read, root


def folder(entry):
    return {name: (sector, size) for name, sector, size in directory(entry[0])}


def inspect():
    programs = folder(folder(root['game'])['programs'])
    modules = {}
    for name, digest in {
        'cdi_maze': 'd4a843acaf50a4d36f9894443004b5711ad6a3eb9e218eff9a58843b5932d8db',
        'cdi_game': '8d59bf79ff19ddfa0777d1fee30c1a7f2a94a523feaf94da66cfe50f99b541d8',
    }.items():
        modules[name] = read(*programs[name])
        if sha256(modules[name]).hexdigest() != digest:
            raise SystemExit(f'Unexpected {name} version. Offsets may differ.')

    if sys.argv[1:]:
        if len(sys.argv) != 4 or sys.argv[1] not in modules:
            raise SystemExit('ramraid.py [cdi_game|cdi_maze START_HEX END_HEX]')
        from capstone import Cs, CS_ARCH_M68K, CS_MODE_M68K_000, CS_MODE_BIG_ENDIAN
        md = Cs(CS_ARCH_M68K, CS_MODE_M68K_000 | CS_MODE_BIG_ENDIAN)
        start, end = (int(x, 16) for x in sys.argv[2:])
        for ins in md.disasm(modules[sys.argv[1]][start:end], start):
            print(f'{ins.address:05x} {ins.mnemonic:8} {ins.op_str}')
        return

    for name, data in [('GAME.HTM', read(*root['GAME.HTM'])),
                       ('RESULT.HTM', read(*root['RESULT.HTM'])),
                       ('cdi_maze', modules['cdi_maze'])]:
        for url in re.findall(rb'http://www[.]cd-online[.]co[.]uk/[^" <>\0]+', data):
            print(name, url.decode())

    game = modules['cdi_game']
    # OS-9 initialized data is addressed relative to A6 (data base + 0x8000).
    init = int.from_bytes(game[0x40:0x44], 'big')
    base = int.from_bytes(game[init:init+4], 'big')
    dest = init + 8 + 0x8000 + 0x68eb - base
    # Four immediate byte stores in TxUDP set the source and destination ports.
    ports = bytes(game[i+3] for i in (0x43ba8, 0x43bae, 0x43bb4, 0x43bba))
    print('UDP source', int.from_bytes(ports[:2], 'big'), 'destination', int.from_bytes(ports[2:], 'big'))
    for arg in re.findall(rb'file:/cgi-bin/script1[?]([a-z0-9]{48})', read(*root['cdi_app'])):
        level = int(arg[2:6])
        target = 'local' if level < 100 else IPv4Address(game[dest:dest+3] + bytes([int(arg[8:11])]))
        print('cdi_app example map', level, 'target', target)


if __name__ == '__main__':
    inspect()
