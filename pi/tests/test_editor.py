"""Check the editor API without opening network ports or writing to the league."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import dial
import editor_server
import league
import ramraid
from tests.test_ramraid import decode_map


class Request(editor_server.Handler):
    def log_message(self, *args):
        pass


class EditorAPI:
    def api(self, method, path, body=b'', revision='', host='127.0.0.1:8765',
            origin='http://127.0.0.1:8765', client='127.0.0.1', auth='',
            address='127.0.0.1/32'):
        raw = (f'{method} {path} HTTP/1.0\r\nHost: {host}\r\nOrigin: {origin}\r\n'
               f'Authorization: {auth}\r\nIf-Match: {revision}\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        out = BytesIO()
        sock = SimpleNamespace(settimeout=lambda t: None, makefile=lambda *a: BytesIO(raw+body), sendall=out.write)
        addr = editor_server.IPv4Interface(address)
        server = SimpleNamespace(server_address=(str(addr.ip),8765), library=self.lib,
                                 network=addr.network, auth=None if addr.ip.is_loopback else
                                 editor_server.authorization(b'test'))
        Request(sock, (client,1), server)
        headers, content = out.getvalue().split(b'\r\n\r\n',1)
        return int(headers.split()[1]), content


class EditorTests(EditorAPI, unittest.TestCase):
    def test_lan(self):
        self.lib = SimpleNamespace(page=lambda: b'editor', slots={})
        lan = dict(address='10.0.9.126/24', host='10.0.9.126:8765',
                   origin='http://10.0.9.126:8765', client='10.0.9.25')
        for method in ('GET','POST','PUT','DELETE'):
            self.assertEqual(self.api(method,'/',**lan)[0],401)
        self.assertEqual(self.api('GET','/',auth='Basic wrong',**lan)[0],401)
        lan['auth'] = 'Basic ZWRpdG9yOnRlc3Q='
        self.assertEqual(self.api('GET','/',**lan),(200,b'editor'))
        self.assertEqual(self.api('PUT','/slots/101',**lan)[0],400)
        for override in [dict(client='10.77.0.2'),dict(client='10.0.8.25'),
                         dict(host='other:8765'),dict(origin='http://example.org')]:
            self.assertEqual(self.api('DELETE','/slots/101',**(lan|override))[0],403)

    def test_binding(self):
        def link(name, ip):
            return dict(ifname=name, flags=['UP'], addr_info=[
                dict(family='inet',local=ip,prefixlen=24,scope='global')])
        devices = [link('cdi0','10.77.0.1'),link('eth0','192.168.1.12'),link('wlan0','10.0.9.126')]
        self.assertEqual(str(editor_server.lan_address(devices,None)), '192.168.1.12/24')
        self.assertEqual(str(editor_server.lan_address(devices,'10.0.9.126')), '10.0.9.126/24')
        for requested in ('10.77.0.1','0.0.0.0','10.0.9.123'):
            with self.assertRaises(RuntimeError):
                editor_server.lan_address(devices,requested)
        with self.assertRaises(ValueError):
            editor_server.authorization(b'')

    def test_isolation(self):
        self.lib = SimpleNamespace(slots={'101':None})
        self.assertEqual(self.api('GET','/',host='10.77.0.1:8765')[0],403)
        self.assertEqual(self.api('DELETE','/slots/101',origin='http://other')[0],403)
        self.assertEqual(self.api('DELETE','/slots/../ramraid.db')[0],404)
        self.assertEqual(self.api('PUT','/slots/101',b'short')[0],400)
        self.assertEqual(self.api('POST','/decode',bytes(51200))[0],400)


@unittest.skipUnless((ramraid.ASSETS/'level009.map').is_file(), 'requires extracted Issue 02 maps')
class DiscEditorTests(EditorAPI, unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = editor_server.Library(ramraid.ASSETS, self.root/'maps')

    def test_publish_restore_all(self):
        status, html = self.api('GET','/')
        self.assertEqual(status,200)
        self.assertIn(b'Publish to Pi',html)
        for key in self.lib.slots:
            old = self.lib.state(key)
            raw = (ramraid.ASSETS/('level001.map' if key=='101' else 'level000.map')).read_bytes()
            status, new = self.api('PUT','/slots/'+key,raw,old['revision'])
            self.assertEqual(status,200,new)
            self.assertTrue(json.loads(new)['custom'])
            self.assertEqual(self.api('DELETE','/slots/'+key,revision=old['revision'])[0],409)
            self.assertEqual(self.api('DELETE','/slots/'+key,revision=json.loads(new)['revision'])[0],200)
            self.assertEqual(self.lib.state(key),old)

    def test_redial_uses_published_map(self):
        s = league.Session(self.root/'league.db',ramraid.layouts(),edits=self.lib.edits)
        s.identify(b'first')
        s.render('/maze/join/'+s.token+'.htm','name=Raider',b'')
        raw = (ramraid.ASSETS/'level000.map').read_bytes()
        self.lib.update('102',self.lib.state('102')['revision'],raw)
        self.assertEqual(json.loads(self.api('POST','/decode',raw)[1])['edges'],
                         self.lib.state('102')['level']['edges'])
        with self.assertRaises(ValueError):
            self.lib.update('102',self.lib.state('102')['revision'],bytes(51200))
        with patch.object(dial,'REDIAL',self.root/'next'):
            s.render('/maze/raid.htm','id=zz001-2-'+s.token,b'')
            server = SimpleNamespace()
            s.start(dial.take_redial(),server)
        self.assertEqual(decode_map(server.assets['map 0102']),raw)
        self.assertNotEqual(decode_map(s.layouts[1]),raw)
