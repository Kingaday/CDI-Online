"""Stage private Pi assets or build a RAM RAID upgrade from a raw Issue 02 ISO."""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from .ramraid import folder, read, root

BASE = Path(__file__).resolve().parents[1]
PI = BASE / 'pi'


def stage(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise SystemExit(f'Existing file differs. Move it aside before extracting: {path}')
    else:
        path.write_bytes(raw)


def extract(target):
    game = folder(root['game'])
    for subdir, names in [('rtfs', [f'level{i:03}.map' for i in range(10)]),
                          ('assets', ['chris.fce', 'paulc.fce', 'level02.cai'])]:
        entries = folder(game[subdir])
        for name in names:
            stage(target / name, read(*entries[name]))


def victory_lane():
    from .mazes import decode, disc_data
    scripts = [path.read_text()
               for path in (PI/'editor/model.js', PI/'editor/native.js', BASE/'research/victory.js')]
    program = '\n'.join(['const data = ' + json.dumps(disc_data()) + ';', *scripts])
    project, encoded = json.loads(subprocess.check_output(['node'], input=program, text=True))
    raw = base64.b64decode(encoded)
    parsed = decode(raw)
    if (sorted(parsed['edges']) != sorted(project['edges']) or parsed['doors']
            or [list(o) for o in parsed['objects']] != project['objects']):
        raise ValueError('Victory Lane did not round-trip through the editor')
    return project, raw


def build(victory=False):
    output = BASE / 'dist' / ('cdi-ramraid-victory.zip' if victory else 'cdi-ramraid.zip')
    output.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        staging = Path(work)
        assets = staging / 'ramraid-data'
        assets.mkdir()
        extract(assets)
        if victory:
            project, raw = victory_lane()
            (assets / 'victory.map').write_bytes(raw)
            (staging / 'victory.ramraid.json').write_text(json.dumps(project, indent=2))
        with ZipFile(staging / output.name, 'w', ZIP_DEFLATED) as archive:
            for path in [*PI.glob('*.py'), *PI.glob('tests/*.py'), PI/'example.toml',
                         *PI.glob('editor/*.js'), *PI.glob('editor/*.html'),
                         *PI.glob('editor/*.py'), PI/'install-ramraid.sh', PI/'cdi-editor.service',
                         PI/'network', PI/'upgrade-ramraid.sh', PI/'README.md']:
                archive.write(path, str(path.relative_to(PI)))
            if victory:
                archive.write(staging / 'victory.ramraid.json', 'victory.ramraid.json')
            for path in assets.iterdir():
                archive.write(path, str(path.relative_to(staging)))
        check = staging / 'check'
        with ZipFile(staging / output.name) as archive:
            archive.extractall(check)
        subprocess.run([sys.executable, 'ramraid.py'], check=True, cwd=check)
        subprocess.run([sys.executable, '-m', 'unittest'], check=True, cwd=check,
                       stdout=subprocess.DEVNULL)
        output.write_bytes((staging / output.name).read_bytes())
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--victory', action='store_true', help='Serve Victory Lane as maze 0100')
    parser.add_argument('--extract', action='store_true', help='Stage assets directly under pi/ramraid-data')
    args = parser.parse_args()
    if args.extract:
        target = PI / 'ramraid-data'
        target.mkdir(exist_ok=True)
        extract(target)
        if args.victory:
            _, raw = victory_lane()
            stage(target / 'victory.map', raw)
        print('Staged Issue 02 assets in', target)
        if (target / 'victory.map').exists():
            print('Victory Lane installed in slot 0100')
    else:
        build(args.victory)
