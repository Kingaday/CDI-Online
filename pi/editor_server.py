"""RAM RAID editor. Loopback for development, private IPv4 LAN under systemd."""
import argparse
import base64
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

import league
import ramraid
from editor import maps


PRIVATE = tuple(map(IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
MODEM = IPv4Network('10.77.0.0/30')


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


def check_map(raw):
    level = maps.decode(raw)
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


class Library:
    def __init__(self, source, edits):
        self.edits = edits
        self.lock = threading.Lock()
        self.slots = {str(101+i): (title, source/f'level{i:03}.map')
                      for i, title in enumerate(league.LAYOUTS)}
        if (source/'victory.map').is_file():
            self.slots['100'] = ('Victory Lane', source/'victory.map')
        self.originals = maps.payload_for([(source/f'level{i:03}.map').read_bytes()
                                           for i in range(10)])

    def state(self, key):
        title, original = self.slots[key]
        path = self.edits / original.name
        custom = path.is_file()
        raw = (path if custom else original).read_bytes()
        return dict(title=title, custom=custom, level=maps.decode(raw),
                    revision=hashlib.sha256(raw).hexdigest())

    def page(self):
        with self.lock:
            slots = {key: self.state(key) for key in self.slots}
        return maps.build(dict(self.originals, slots=slots)).encode()

    def update(self, key, revision, raw):
        if raw is not None:
            check_map(raw)
        with self.lock:
            if self.state(key)['revision'] != revision:
                return None
            self.edits.mkdir(mode=0o700, parents=True, exist_ok=True)
            dest = self.edits / self.slots[key][1].name
            if raw is None:
                dest.unlink(missing_ok=True)
            else:
                with tempfile.TemporaryDirectory(dir=self.edits) as work:
                    tmp = Path(work)/dest.name
                    tmp.write_bytes(raw)
                    tmp.replace(dest)
            return self.state(key)


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def send(self, code, body, mime='text/plain'):
        self.send_response(code)
        if code == 401:
            self.send_header('WWW-Authenticate', 'Basic realm="RAM RAID editor"')
        self.send_header('Content-Type', mime+'; charset=utf-8')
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
            if self.headers.get('Origin') != 'http://' + host:
                return self.send(403, b'Open the editor at its LAN address.')
            raw = None
            if self.command in ('POST', 'PUT'):
                if self.headers.get('Content-Length') != '51200':
                    return self.send(400, b'Expected a 51,200 byte map.')
                raw = self.rfile.read(51200)
            key = self.path.removeprefix('/slots/')
            if self.command == 'POST' and self.path == '/decode':
                result = maps.decode(raw)
            elif self.command in ('PUT','DELETE') and self.path.startswith('/slots/') and key in lib.slots:
                result = lib.update(key, self.headers.get('If-Match'), raw)
                if result is None:
                    return self.send(409, b'Layout changed. Save JSON and reload the editor.')
            else:
                return self.send(404, b'Unknown editor route.')
            self.send(200, json.dumps(result).encode(), 'application/json')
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
    ramraid.load()
    with ThreadingHTTPServer((str(address.ip), 8765), Handler) as server:
        server.network = address.network
        server.auth = auth
        server.library = Library(ramraid.ASSETS, league.EDITS)
        print(f'RAM RAID editor http://{address.ip}:8765/')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
