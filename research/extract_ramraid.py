# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Extract private RAM RAID files from the raw Issue 02 ISO into pi/ramraid-data."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from pi.editor.maps import decode, payload_for

BASE = Path(__file__).resolve().parents[1]
PI = BASE / 'pi'

# Only replace earlier generated atlases with a known digest.
PREVIOUS_ATLASES = {
    '9e4557b6cdfa85519da7ede941c8a1b2dff7e957e9f32a1d9030f9645c08fe5b',
    '9c4a815c7f9cac71dca55473be4fdade2267130e1f1c5e5431379a6d25cf6f89',
    '872362fa4505e12d6daf7fc1ab2a1113086d96c0e8660f5ca78abe6066287842',
    'c438efc6f927a711c9a0da99cbbe856fccb55d88039d06a40b72857876754311',
    '2414703d556db0f2036a5a6bd37253feac467e6bc3f23eef8d73610ad7ca3ee9',
    '8481a92397d550898bf54a7ea4c2b8e97b71ea1e0f08e923d99d883039420e07',
}


def stage(path, raw):
    if path.exists():
        existing = path.read_bytes()
        if path.name == 'graphics.json' and sha256(existing).hexdigest() in PREVIOUS_ATLASES:
            path.write_bytes(raw)
        elif existing != raw:
            raise SystemExit(f'Existing file differs. Move it aside before extracting: {path}')
    else:
        path.write_bytes(raw)


# The disc reader opens the image at import time. Keep the editor compiler
# usable without an ISO by loading the reader only for extraction.
def disc_maps():
    from .ramraid import folder, read, root

    files = folder(folder(root['game'])['rtfs'])
    return {name: read(*files[name]) for name in (f'level{i:03}.map' for i in range(10))}


def run_compiler(maps, source):
    scripts = [(PI / 'editor' / name).read_text() for name in ('model.js', 'native.js')]
    data = json.dumps(payload_for(list(maps.values())))
    program = '\n'.join(['const data = ' + data + ';', *scripts, source])
    return subprocess.check_output(['node'], input=program, text=True)


def victory_lane(maps):
    source = (BASE / 'research/victory.js').read_text()
    project, encoded = json.loads(run_compiler(maps, source))
    raw = base64.b64decode(encoded)
    parsed = decode(raw)
    if (sorted(parsed['edges']) != sorted(project['edges']) or parsed['doors']
            or [list(o) for o in parsed['objects']] != project['objects']):
        raise ValueError('Victory Lane did not round-trip through the editor')
    return raw


def extract(target):
    from .audio import extract_audio
    from .graphics import graphics
    from .ramraid import folder, read, root

    maps = disc_maps()
    assets = folder(folder(root['game'])['assets'])
    files = {name: read(*assets[name]) for name in ('chris.fce', 'paulc.fce', 'level02.cai')}
    rtfs = folder(folder(root['game'])['rtfs'])
    files['graphics.json'] = graphics(rtfs, files)
    try:
        files['victory.map'] = victory_lane(maps)
    except FileNotFoundError as err:
        if err.filename != 'node':
            raise
        raise SystemExit('Install Node.js 18+ on this computer to compile Victory Lane.') from err
    target.mkdir(exist_ok=True)
    for name, raw in (maps | files).items():
        stage(target / name, raw)
    extract_audio(rtfs, target, stage)
    print('Staged Issue 02 assets, browser graphics and Victory Lane in', target)


if __name__ == '__main__':
    extract(PI / 'ramraid-data')
