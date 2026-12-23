"""Update an installed gateway without replacing modem or mail settings."""
from pathlib import Path
import os
import re
import tempfile
import tomllib


def update(text, local):
    original = tomllib.loads(text)
    if set(local) != {'user','password'} or not all(v.isascii() and v.isalnum() for v in local.values()):
        raise ValueError('Expected two alphanumeric local login fields')
    inside = False
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.lstrip().startswith('['):
            inside = line.partition('#')[0].strip() == '[local]'
        if inside:
            for field, value in local.items():
                lines[i] = re.sub(r'^(\s*'+field+r'\s*=\s*)"[^"\n]*"', lambda m: m[1]+'"'+value+'"', lines[i])
    result = ''.join(lines)
    original['local'].update(local)
    if tomllib.loads(result) != original:
        raise ValueError('Nonstandard config. Edit the [local] fields manually.')
    return result


if __name__ == '__main__':
    path = Path('/etc/cdi.toml')
    if not path.is_file() or path.is_symlink():
        raise SystemExit('Expected an installed /etc/cdi.toml regular file')
    from getpass import getpass
    local = tomllib.loads(Path(__file__).with_name('example.toml').read_text())['local']
    local['password'] = getpass('New local CD-i test password (letters and digits only): ')
    if local['password'] != getpass('Repeat local password: '):
        raise SystemExit('Passwords differ. No settings changed.')
    result = update(path.read_text(), local)
    st = path.stat()
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as out:
        out.write(result)
        os.fchown(out.fileno(), st.st_uid, st.st_gid)
        os.fchmod(out.fileno(), st.st_mode & 0o640)
    os.replace(out.name, path)
    print('Local login updated. Use cdi.service for Aberdeen.')
