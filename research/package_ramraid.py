"""Build the private RAM RAID upgrade archive from the user's raw Issue 02 ISO."""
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


def extract(target):
    game = folder(root['game'])
    for subdir, names in [('rtfs', [f'level{i:03}.map' for i in range(6)]),
                          ('assets', ['chris.fce', 'paulc.fce', 'level02.cai'])]:
        entries = folder(game[subdir])
        for name in names:
            (target / name).write_bytes(read(*entries[name]))


def victory_lane():
    from .mazes import decode, disc_data
    scripts = [Path(__file__).with_name(name).read_text()
               for name in ('model.js', 'native.js', 'victory.js')]
    program = '\n'.join(['const data = ' + json.dumps(disc_data()) + ';', *scripts])
    project, encoded = json.loads(subprocess.check_output(['node'], input=program, text=True))
    raw = base64.b64decode(encoded)
    parsed = decode(raw)
    if (sorted(parsed['edges']) != sorted(project['edges']) or parsed['doors']
            or [list(o) for o in parsed['objects']] != project['objects']):
        raise ValueError('Victory Lane did not round-trip through the editor')
    return project, raw


def build(victory=False):
    output = BASE / ('cdi-ramraid-victory.zip' if victory else 'cdi-ramraid-phase3.zip')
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
    build(parser.parse_args().victory)
