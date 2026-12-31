# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Disassemble a cdi_app range or find word-aligned byte patterns."""
import sys
import re
from hashlib import sha256
if __package__:
    from .disc import read, root
else:
    from disc import read, root

a = read(*root['cdi_app'])
if sha256(a).hexdigest() != '50cf5b11f21859ab3f3aa270604f82f68ce8d17993061cb34977b9dd69e5c049':
    raise SystemExit('Unexpected cdi_app version. Offsets may differ.')

def raw(i):
    return (root['cdi_app'][0] + i//2048)*2352 + 24 + i%2048

if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit('trace.py START_HEX END_HEX   or   trace.py refs HEX [HEX ...]')
    if sys.argv[1] == 'refs':
        for h in sys.argv[2:]:
            for m in re.finditer(re.escape(bytes.fromhex(h)), a):
                i = m.start()
                if not i%2:
                    print(f'{h}  module 0x{i:05x}  raw 0x{raw(i):x}')
    else:
        from capstone import Cs, CS_ARCH_M68K, CS_MODE_M68K_000, CS_MODE_BIG_ENDIAN
        md = Cs(CS_ARCH_M68K, CS_MODE_M68K_000 | CS_MODE_BIG_ENDIAN)
        md.skipdata = True
        i,j = [int(x,16) for x in sys.argv[1:]]
        for ins in md.disasm(a[i:j],i):
            print(f'{ins.address:05x} {ins.mnemonic:8} {ins.op_str}')
