"""Generate a private, offline RAM RAID map editor from the Issue 02 disc."""
from pathlib import Path

if __package__:
    from .ramraid import folder, read, root
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from research.ramraid import folder, read, root

from pi.editor.maps import build, decode, payload_for

OUTPUT = Path(__file__).resolve().parents[1] / 'ramraid-maps.html'


def disc_data():
    files = folder(folder(root['game'])['rtfs'])
    return payload_for([read(*files[f'level{i:03}.map']) for i in range(10)])


if __name__ == '__main__':
    OUTPUT.write_text(build(disc_data()), encoding='utf8')
    print(OUTPUT)
