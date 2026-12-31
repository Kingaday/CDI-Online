# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""RAM RAID editor. Loopback for development, private IPv4 LAN under systemd."""
import argparse
import base64
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import sqlite3
from urllib.parse import parse_qs, urlsplit

import dial
import league
import ramraid
from editor import maps


PRIVATE = tuple(map(IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
MODEM = IPv4Network('10.77.0.0/30')
DOCUMENTS = {
    '/LICENSE': Path(__file__).with_name('LICENSE'),
    '/NOTICE.md': Path(__file__).with_name('NOTICE.md'),
}


def lan_address(devices, requested):
    for device in devices:
        if device['ifname'] == 'cdi0' or 'POINTOPOINT' in device['flags'] or 'UP' not in device['flags']:
            continue
        for item in device['addr_info']:
            if item['family'] != 'inet' or item['scope'] != 'global':
                continue
            address = IPv4Interface(f"{item['local']}/{item['prefixlen']}")
            if (not requested or str(address.ip) == requested) and address.ip not in MODEM:
                if any(address.network.subnet_of(block) for block in PRIVATE):
                    return address
    raise RuntimeError('No matching private LAN address. Check /etc/cdi-editor.env and ip -4 addr.')


def authorization(password):
    if not password:
        raise ValueError('Missing editor password')
    return 'Basic ' + base64.b64encode(b'editor:' + password).decode('ascii')


def check_map(raw, level):
    objects = level['objects']
    if sum(o[0] == 8 for o in objects) != 1:
        raise ValueError('Place exactly one face token.')
    types = {k for group in maps.OBJECTS.values() for k in group}
    positions = set()
    for kind, x, y, facing, _mask in objects:
        if (kind not in types or not 1 <= facing <= 8 or (x,y) in positions
                or any(n % 64 or not 64 < n < 4032 for n in (x,y))):
            raise ValueError('Unsupported object or position.')
        positions.add((x,y))
        # Grid-aligned objects use the top two bits of a packed collision byte.
        if raw[0x5100 + (y//16)*64 + x//64] & 0xC0:
            raise ValueError('Object on a blocked tile.')
    if any(d[0] not in maps.DOORS for d in level['doors']):
        raise ValueError('Unsupported door type.')
    ramraid.encode_map(raw)


def design(raw, templates=None):
    level = maps.decode(raw)
    # Compare each route with the disc geometry independently. An edit to one
    # sprite must not turn every original route into a custom one on reload.
    original = (templates or {}).get(raw[:0x2100])
    if original and original[0x9100:0xa100] == raw[0x9100:0xa100]:
        return level
    for kind, x, y, heading, flags in level['objects']:
        if kind not in maps.PATROL_STEPS or (kind in maps.PATROL_HOLD and flags & 8):
            continue
        args = x, y, heading, maps.PATROL_STEPS[kind]
        points = ramraid.trace_patrol(raw, *args)
        if not points or points[0] != points[-1]:
            continue
        if original and points == ramraid.trace_patrol(original, *args):
            continue
        if kind == 8:
            level['patrol'] = points
        else:
            level.setdefault('enemyPatrols', {})[f'{x//64},{y//64}'] = points
    return level


def preview_patrol(raw, *, face_only=False):
    level = maps.decode(raw)
    objects = level['objects']
    tracks = None if face_only else set()
    routes = {} if face_only else ramraid.enemy_patrols(raw, objects, tracks)
    if not any(o[0] == 8 for o in objects):
        return routes
    check_map(raw, level)
    moving = ramraid.face_patrol(raw, objects=objects, tracks=tracks)
    if moving is None:
        return routes
    if moving is not raw:
        try:
            ramraid.encode_map(moving)
        except ValueError:
            return routes
        objects, _ = maps.table(moving, 0xa100, maps.RECORD)
    face = next(o for o in objects if o[0] == 8)
    routes['face'] = ramraid.trace_patrol(moving, *face[1:4])
    return routes


class Library:
    def __init__(self, source, edits, database):
        self.source = source
        self.edits = edits
        self.database = database
        originals = [(source/f'level{i:03}.map').read_bytes() for i in range(10)]
        self.originals = maps.payload_for(originals)
        cai = ramraid.load(source).ai
        self.originals['cai'] = base64.b64encode(cai).decode('ascii')
        self.originals['audio'] = dict(effects=(source/'effects.json').is_file(),
                                       tracks=[i for i in (1, 2, 3, 4, 0, 5, 6)
                                               if (source/f'track{i}.mp3').is_file()])
        self.disc_index = {raw:i for i,raw in enumerate(originals)}
        self.templates = {raw[:0x2100]:raw for raw in originals}

    def catalog(self, db):
        rows = db.execute("""SELECT m.id, m.layout, maps.title, m.power, p.name AS owner,
                             m.owner AS owner_id, maps.stationary
                             FROM active_mazes m JOIN maps USING(layout)
                             JOIN players p ON p.id=m.owner ORDER BY m.layout""")
        return {str(ramraid.slot(r['layout'])): dict(r) for r in rows
                if r['layout'] != league.VICTORY or (self.source/'victory.map').is_file()}

    def snapshot(self, db, row):
        layout = row['layout']
        name = league.map_filename(layout)
        path = self.edits / name
        custom = path.is_file()
        if custom:
            raw = path.read_bytes()
        elif layout >= len(league.LAYOUTS):
            raw = db.execute('SELECT original FROM custom_maps WHERE layout=?', (layout,)).fetchone()[0]
        else:
            raw = (self.source/name).read_bytes()
        metadata = json.dumps([row, custom], sort_keys=True).encode()
        revision = hashlib.sha256(raw + metadata).hexdigest()
        return dict(row, custom=custom, revision=revision), raw

    def state(self, db, row, *, for_page=False):
        state, raw = self.snapshot(db, row)
        # Only the initial page already carries the complete disc templates.
        if for_page and raw in self.disc_index:
            state['template'] = self.disc_index[raw]
        else:
            state['level'] = design(raw, self.templates)
        return state

    def current_row(self, db, key, revision):
        row = self.catalog(db)[key]
        state, _ = self.snapshot(db, row)
        return row if state['revision'] == revision else None

    def roster(self, db):
        rows = db.execute("""SELECT s.id,s.name,s.face,s.computer,s.power,s.owned,p.revision,
                             (SELECT count(*) FROM deleted_mazes d JOIN mazes m ON m.id=d.holding
                              WHERE m.owner=s.id) AS archived
                             FROM standings s JOIN players p USING(id) ORDER BY s.name""")
        players = [dict(p) for p in rows]
        holdings = [tuple(r) for r in db.execute("""SELECT m.id,m.owner FROM mazes m
                    LEFT JOIN deleted_mazes d ON d.holding=m.id
                    WHERE m.active=1 OR d.holding IS NOT NULL ORDER BY m.id""")]
        revision = hashlib.sha256(json.dumps([players, holdings]).encode()).hexdigest()
        return dict(players=players, revision=revision)

    def roster_page(self):
        with league.database(self.database) as db:
            return self.roster(db)

    def archived(self, db):
        return [dict(r) for r in db.execute("""SELECT m.id, maps.title, p.name AS owner, m.power
                FROM deleted_mazes d JOIN mazes m ON m.id=d.holding
                JOIN players p ON p.id=m.owner JOIN maps ON maps.layout=d.layout ORDER BY maps.title""")]

    def page(self):
        with league.database(self.database) as db:
            if (self.source/'victory.map').is_file():
                league.ensure_victory(db)
            slots = {key: self.state(db, row, for_page=True) for key, row in self.catalog(db).items()}
            payload = dict(self.originals, slots=slots, deleted=self.archived(db), **self.roster(db))
        return maps.build(payload).encode()

    def player(self, rid, revision, fields):
        with league.database(self.database) as db:
            if revision != self.roster(db)['revision']:
                return None
            before = {k:self.snapshot(db,r)[0]['revision'] for k,r in self.catalog(db).items()
                      if r['owner_id'] == rid}
            if set(fields) == {'successor'} and rid:
                league.delete_player(db, rid, fields['successor'])
            elif set(fields) == {'name','face','kind','subscriber'}:
                rid = league.save_player(db, rid, **fields)
            else:
                raise ValueError('Invalid player settings.')
            catalog = self.catalog(db)
            changed = {k:dict(previous=rev, slot=self.state(db, catalog[k])) for k,rev in before.items()}
            return dict(id=rid, changed=changed, deleted=self.archived(db), **self.roster(db))

    def settings(self, key, revision, fields):
        options = self.options(fields)
        with league.database(self.database) as db:
            row = self.current_row(db, key, revision)
            if row is None:
                return None
            league.edit_maze(db, row, **options)
            return dict(key=key, slot=self.state(db, self.catalog(db)[key]))

    def delete(self, key, revision):
        with league.database(self.database) as db:
            row = self.current_row(db, key, revision)
            if row is None:
                return None
            league.delete_maze(db, row['id'])
            return row

    def recover(self, holding):
        with league.database(self.database) as db:
            key = str(ramraid.slot(league.restore_maze(db, holding)))
            return dict(key=key, slot=self.state(db, self.catalog(db)[key]))

    @staticmethod
    def options(fields):
        stationary = fields.pop('stationary', '0')
        if set(fields) != {'title','owner','power'} or stationary not in ('0','1'):
            raise ValueError('Invalid maze options.')
        if not re.fullmatch('[1-9][0-9]{2}', fields['power']):
            raise ValueError('Enter power from 100 to 999.')
        return dict(fields, power=int(fields['power']), stationary=stationary == '1')

    def create(self, query, raw):
        options = self.options(form_fields(query))
        check_map(raw, maps.decode(raw))
        with league.database(self.database) as db:
            layout = league.add_maze(db, raw=raw, **options)
            key = str(ramraid.slot(layout))
            return dict(key=key, slot=self.state(db, self.catalog(db)[key]))

    def update(self, key, revision, raw):
        if raw is not None:
            check_map(raw, maps.decode(raw))
        with league.database(self.database) as db:
            row = self.current_row(db, key, revision)
            if row is None:
                return None
            self.edits.mkdir(mode=0o700, parents=True, exist_ok=True)
            dest = self.edits / league.map_filename(row['layout'])
            if raw is None:
                dest.unlink(missing_ok=True)
            else:
                with tempfile.TemporaryDirectory(dir=self.edits) as work:
                    tmp = Path(work)/dest.name
                    tmp.write_bytes(raw)
                    tmp.replace(dest)
            return self.state(db, row)


def form_fields(query):
    params = parse_qs(query, keep_blank_values=True, max_num_fields=4, strict_parsing=True)
    if any(len(values) != 1 for values in params.values()):
        raise ValueError('Duplicate field.')
    return {key:values[0] for key,values in params.items()}


class EditorServer(dial.PrivateRequestErrors, ThreadingHTTPServer):
    pass


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        # Even parser errors can contain the raw request line.
        pass

    def log_request(self, code='-', size='-'):
        if isinstance(code, int) and code >= 400:
            dial.event('Editor HTTP error', int(code))

    def send(self, code, body, mime='text/plain'):
        self.send_response(code)
        if code == 401:
            self.send_header('WWW-Authenticate', 'Basic realm="RAM RAID editor"')
        self.send_header('Content-Type', mime if mime == 'audio/mpeg' else mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.end_headers()
        self.wfile.write(body)

    def request_editor(self):
        host = '%s:%d' % self.server.server_address
        client = IPv4Address(self.client_address[0])
        if (self.headers.get('Host') != host or client in MODEM
                or client not in self.server.network):
            return self.send(403, b'Use the editor address on the local network.')
        if self.server.auth is not None:
            supplied = self.headers.get('Authorization', '').encode('latin1')
            if not hmac.compare_digest(supplied, self.server.auth.encode('ascii')):
                return self.send(401, b'Editor login required.')
        lib = self.server.library
        try:
            if self.command == 'GET' and self.path == '/':
                return self.send(200, lib.page(), 'text/html')
            if self.command == 'GET' and re.fullmatch(r'/audio/(effects[.]json|track[0-6][.]mp3)', self.path):
                path = lib.source / self.path.split('/')[-1]
                if not path.is_file():
                    return self.send(404, b'Audio unavailable.')
                return self.send(200, path.read_bytes(), 'audio/mpeg' if path.suffix == '.mp3' else 'application/json')
            if self.command == 'GET' and self.path in DOCUMENTS:
                return self.send(200, DOCUMENTS[self.path].read_bytes())
            if self.command == 'GET' and self.path == '/graphics':
                path = lib.source / 'graphics.json'
                return self.send(200, path.read_bytes() if path.is_file() else b'null', 'application/json')
            if self.command == 'GET' and self.path == '/players':
                return self.send(200, json.dumps(lib.roster_page()).encode(), 'application/json')
            if self.headers.get('Origin') != 'http://' + host:
                return self.send(403, b'Open the editor at its LAN address.')
            raw = None
            recover = self.command == 'POST' and re.fullmatch(r'/deleted/([0-9]{1,18})/restore', self.path)
            settings = self.command == 'POST' and re.fullmatch(r'/mazes/([0-9]{3,4})/settings', self.path)
            player = self.command == 'POST' and re.fullmatch(r'/players(?:/([a-z]{2}[0-9]{3}))?', self.path)
            if settings or player:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024:
                    return self.send(400, b'Invalid settings size.')
                fields = form_fields(self.rfile.read(length).decode('ascii'))
            elif self.command in ('POST', 'PUT') and not recover:
                if self.headers.get('Content-Length') != '51200':
                    return self.send(400, b'Expected a 51,200 byte map.')
                raw = self.rfile.read(51200)
            key = self.path.removeprefix('/slots/')
            if settings:
                result = lib.settings(settings[1], self.headers.get('If-Match'), fields)
            elif player:
                result = lib.player(player[1], self.headers.get('If-Match'), fields)
            elif recover:
                result = lib.recover(int(recover[1]))
            elif self.command == 'DELETE' and re.fullmatch(r'/mazes/[0-9]{3,4}', self.path):
                result = lib.delete(self.path.split('/')[-1], self.headers.get('If-Match'))
            elif self.command == 'POST' and self.path == '/decode':
                result = design(raw, lib.templates)
            elif self.command == 'POST' and self.path in ('/patrol', '/patrol/face'):
                result = preview_patrol(raw, face_only=self.path == '/patrol/face')
            elif self.command == 'POST' and self.path.startswith('/slots?'):
                result = lib.create(urlsplit(self.path).query, raw)
            elif self.command in ('PUT','DELETE') and self.path.startswith('/slots/') and key.isdigit():
                result = lib.update(key, self.headers.get('If-Match'), raw)
            else:
                return self.send(404, b'Unknown editor route.')
            if result is None:
                return self.send(409, b'League changed. Reload the editor after saving any draft.')
            self.send(200, json.dumps(result).encode(), 'application/json')
        except KeyError:
            self.send(404, b'Unknown maze or player.')
        except sqlite3.Error:
            self.send(503, b'League database unavailable. Try again.')
        except ValueError as err:
            self.send(400, str(err).encode())
        except OSError:
            self.send(500, b'Cannot access the map files on the Pi.')

    do_GET = do_POST = do_PUT = do_DELETE = request_editor


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lan', action='store_true', help='Use the systemd editor credential')
    args = parser.parse_args()
    address = IPv4Interface('127.0.0.1/32')
    auth = None
    if args.lan:
        password = Path(os.environ['CREDENTIALS_DIRECTORY']) / 'password'
        auth = authorization(password.read_bytes().strip())
        devices = json.loads(subprocess.check_output(['ip', '-j', '-4', 'addr', 'show']))
        address = lan_address(devices, os.environ.get('CDI_EDITOR_IP'))
    with EditorServer((str(address.ip), 8765), Handler) as server:
        server.network = address.network
        server.auth = auth
        server.library = Library(ramraid.ASSETS, league.EDITS, league.DATABASE)
        print(f'RAM RAID editor http://{address.ip}:8765/')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
