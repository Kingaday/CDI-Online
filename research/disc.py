# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Read the root directory of the raw Issue 02 CD-i disc, in read-only mode."""
from pathlib import Path
import sys

def read(lba, size=2048):
    with image.open('rb') as iso:
        iso.seek(lba * 2352)
        data = b''.join(iso.read(2352)[24:2072] for _ in range((size+2047)//2048))
    if len(data) < size:
        raise ValueError('Truncated image')
    return data[:size]

def directory(lba):
    data = read(lba, int.from_bytes(read(lba)[14:18], 'big'))
    i = 0
    while i < len(data):
        if not data[i]:
            i += 2048 - i % 2048
            continue
        r = data[i:i+data[i]]
        i += len(r)
        name = r[33:33+r[32]].decode()
        if name not in ('\0', '\1'):
            yield name, int.from_bytes(r[6:10], 'big'), int.from_bytes(r[14:18], 'big')

images = list(Path(__file__).resolve().parents[1].glob('CD-Online - Issue 02*.iso'))
if len(images) != 1:
    raise SystemExit('Place one Issue 02 ISO in the repository root')
image = images[0]
if read(16, 8) != b'\x01CD-I \x01\x00' or read(2270, 2) != b',\0':
    raise SystemExit('Unexpected disc layout')
root = {n:(l,s) for n,l,s in directory(2270)}

if __name__ == '__main__':
    if sys.argv[1:] == ['--extract']:
        with open('cdi_app.bin', 'xb') as out:
            out.write(read(*root['cdi_app']))
    else:
        for name,(lba,size) in root.items():
            print(f'{name:24} {lba:7} {size:9}')
