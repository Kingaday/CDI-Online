"""Extract private RAM RAID files from the raw Issue 02 ISO into pi/ramraid-data."""
import base64
import json
from pathlib import Path
import subprocess

from pi.editor.maps import decode, payload_for
from .ramraid import folder, read, root

BASE = Path(__file__).resolve().parents[1]
PI = BASE / 'pi'


def stage(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise SystemExit(f'Existing file differs. Move it aside before extracting: {path}')
    else:
        path.write_bytes(raw)


def disc_maps():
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
    maps = disc_maps()
    assets = folder(folder(root['game'])['assets'])
    files = {name: read(*assets[name]) for name in ('chris.fce', 'paulc.fce', 'level02.cai')}
    try:
        files['victory.map'] = victory_lane(maps)
    except FileNotFoundError as err:
        if err.filename != 'node':
            raise
        raise SystemExit('Install Node.js 18+ on this computer to compile Victory Lane.') from err
    target.mkdir(exist_ok=True)
    for name, raw in (maps | files).items():
        stage(target / name, raw)
    print('Staged Issue 02 assets and Victory Lane in', target)


if __name__ == '__main__':
    extract(PI / 'ramraid-data')
