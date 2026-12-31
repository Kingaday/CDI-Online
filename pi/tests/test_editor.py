# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Check the editor API using a temporary league without opening network ports."""
from io import BytesIO, StringIO
import json
import re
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
from tests.test_scoring import result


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
        editor_server.Handler(sock, (client,1), server)
        headers, content = out.getvalue().split(b'\r\n\r\n',1)
        return int(headers.split()[1]), content


class EditorTests(EditorAPI, unittest.TestCase):
    def test_request_log_privacy(self):
        self.lib = SimpleNamespace(create=lambda query, raw: {})
        path = '/slots?title=PrivateMaze&owner=ra023'
        with patch('sys.stderr', new_callable=StringIO) as errors, patch('sys.stdout', new_callable=StringIO) as log:
            self.assertEqual(self.api('POST', path, bytes(51200))[0], 200)
            self.assertEqual(log.getvalue(), '')
            self.assertEqual(self.api('POST', path, auth='Basic secret')[0], 400)
            self.assertEqual(self.api('UNKNOWN', path)[0], 501)
        self.assertEqual(errors.getvalue(), '')
        self.assertIn('Editor HTTP error 400', log.getvalue())
        for private in ('PrivateMaze', 'ra023', 'secret', '127.0.0.1', '/slots', 'UNKNOWN'):
            self.assertNotIn(private, log.getvalue())

    def test_preview_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.lib = SimpleNamespace(source=Path(tmp))
            self.assertEqual(self.api('GET', '/audio/track1.mp3')[0], 404)
            for name in ('effects.json', 'track1.mp3'):
                (Path(tmp)/name).write_bytes(b'test')
                self.assertEqual(self.api('GET', '/audio/'+name), (200, b'test'))
            for name in ('../graphics.json', 'track7.mp3', 'level02.cai'):
                self.assertNotEqual(self.api('GET', '/audio/'+name)[0], 200)

    def test_licence_and_notices(self):
        self.lib = SimpleNamespace()
        html = editor_server.maps.build({})
        for name in ('LICENSE', 'NOTICE.md'):
            self.assertIn(f'href="/{name}"', html)
            document = Path(name).read_bytes()
            self.assertEqual(self.api('GET', '/' + name), (200, document))
            # The Pi installer folder also works on its own.
            if Path('../RESEARCH.md').is_file():
                self.assertEqual(document, (Path('..') / name).read_bytes())

    def test_document_routes_reject_other_paths_without_reading_files(self):
        self.lib = SimpleNamespace()
        with patch.object(Path, 'read_bytes') as read:
            for path in ('/example.toml', '/LICENSE.bak', '/NOTICE.md?download',
                         '/../LICENSE', '/%2e%2e/NOTICE.md', '/LICENSE/../example.toml'):
                with self.subTest(path=path):
                    self.assertEqual(self.api('GET', path)[0], 404)
            read.assert_not_called()

    def test_graphics(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.lib = SimpleNamespace(source=Path(tmp))
            self.assertEqual(self.api('GET', '/graphics'), (200, b'null'))
            (Path(tmp)/'graphics.json').write_bytes(b'{"walls":{}}')
            self.assertEqual(self.api('GET', '/graphics'), (200, b'{"walls":{}}'))

    def test_lan(self):
        self.lib = SimpleNamespace(page=lambda: b'editor', slots={})
        lan = dict(address='10.0.9.126/24', host='10.0.9.126:8765',
                   origin='http://10.0.9.126:8765', client='10.0.9.25')
        for method in ('GET','POST','PUT','DELETE'):
            self.assertEqual(self.api(method,'/',**lan)[0],401)
        self.assertEqual(self.api('GET','/',auth='Basic wrong',**lan)[0],401)
        for path in ('/LICENSE', '/NOTICE.md', '/graphics', '/audio/track1.mp3', '/audio/effects.json'):
            self.assertEqual(self.api('GET',path,**lan)[0],401)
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
        self.lib = SimpleNamespace(slots={'101':None},templates={})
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
        self.lib = editor_server.Library(ramraid.ASSETS, self.root/'maps', self.root/'league.db')

    def state(self, key):
        with league.database(self.lib.database) as db:
            return self.lib.state(db, self.lib.catalog(db)[key])

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_patrol_preview_and_reopen(self):
        raw = (ramraid.ASSETS/'victory.map').read_bytes()
        expected = [[42,32],[42,33],[42,31],[42,32]]
        status, data = self.api('POST','/patrol',raw)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(data)['face'],expected)
        self.assertEqual(self.api('POST','/patrol',raw,origin='http://elsewhere')[0],403)
        self.assertEqual(self.api('POST','/patrol',bytes(51200))[0],400)
        manual = ramraid.face_patrol(raw)
        self.assertEqual(json.loads(self.api('POST','/decode',manual)[1])['patrol'],expected)
        self.lib.page()
        self.assertNotIn('patrol',self.state('100')['level'])
        self.lib.update('100',self.state('100')['revision'],manual)
        self.assertEqual(self.state('100')['level']['patrol'],expected)
        for key in range(101,107):
            original = (ramraid.ASSETS/f'level{key-101:03}.map').read_bytes()
            status, data = self.api('POST','/patrol',original)
            self.assertEqual(status,200)
            self.assertTrue(json.loads(data)['face'])
            self.assertNotIn('patrol',self.state(str(key))['level'])

    def test_page_reuses_only_exact_templates(self):
        def page():
            html = self.lib.page().decode()
            return json.JSONDecoder().raw_decode(html.split('const data = ', 1)[1])[0]

        data = page()
        for i in range(len(league.LAYOUTS)):
            key = str(ramraid.slot(i))
            slot = data['slots'][key]
            self.assertNotIn('level', slot)
            self.assertEqual(slot['template'], i)
            self.assertEqual(data['levels'][i], json.loads(json.dumps(self.state(key)['level'])))
        # A placement change keeps the same walls but needs its own design.
        raw = bytearray((ramraid.ASSETS/'level000.map').read_bytes())
        raw[0xa109] = 1 if raw[0xa109] != 1 else 2
        updated = self.lib.update('101', data['slots']['101']['revision'], bytes(raw))
        slot = page()['slots']['101']
        self.assertNotIn('template', slot)
        self.assertEqual(slot, json.loads(json.dumps(updated)))

    def test_face_only_preview(self):
        raw = (ramraid.ASSETS/'level001.map').read_bytes()
        expected = editor_server.preview_patrol(raw)['face']
        with patch.object(ramraid, 'enemy_patrols', side_effect=AssertionError('unexpected trace')), \
                patch.object(editor_server.maps, 'decode', wraps=editor_server.maps.decode) as decode:
            status, body = self.api('POST', '/patrol/face', raw)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {'face': expected})
        decode.assert_called_once_with(raw)
        self.assertEqual(self.api('POST', '/patrol/face', raw, origin='http://elsewhere')[0], 403)

    def test_enemy_previews_and_publish(self):
        raw = (ramraid.ASSETS/'level001.map').read_bytes()
        status, body = self.api('POST','/patrol',raw)
        self.assertEqual(status,200)
        routes = json.loads(body)
        self.assertIn('face',routes)
        self.assertIn('39,30',routes)  # Drone
        self.assertIn('40,12',routes)  # Surfer
        self.assertIn('32,36',routes)  # Bug
        self.assertNotIn('enemyPatrols',self.state('102')['level'])
        for kind,x,y,_,flags in editor_server.maps.decode(raw)['objects']:
            if kind==3001 or kind==9 and flags&8:
                self.assertNotIn(f'{x//64},{y//64}',routes)

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_multiple_enemy_routes_survive_redial(self):
        raw = bytearray((ramraid.ASSETS/'victory.map').read_bytes())
        maps = editor_server.maps
        count = int.from_bytes(raw[0xa100:0xa102],'big')
        offset = 0xa102+count*maps.RECORD.size
        raw[0xa100:0xa102]=(count+2).to_bytes(2,'big')
        expected = {}
        for x in (29,35):
            maps.RECORD.pack_into(raw,offset,9,x*64,31*64,3,7)
            offset += maps.RECORD.size
            raw[0x9100+31*64+x]=3
            raw[0x9100+33*64+x]=7
            expected[f'{x},31']=[[x,31],[x,33],[x,31]]
        raw[offset:offset+2]=bytes(2)
        raw=bytes(raw)
        with patch.object(ramraid, 'enemy_patrols', wraps=ramraid.enemy_patrols) as trace:
            routes = editor_server.preview_patrol(raw)
            trace.assert_called_once()
        self.assertEqual(editor_server.preview_patrol(raw, face_only=True), {'face':routes['face']})
        saved = self.lib.create('title=Bug+Lane&owner=zz001&power=100',raw)
        self.assertEqual(self.state(saved['key'])['level']['enemyPatrols'],expected)
        server = SimpleNamespace()
        session = league.Session(self.lib.database,ramraid.load(),edits=self.lib.edits)
        session.identify(b'first')
        session.render('/maze/join/'+session.token+'.htm','name=Raider',b'')
        with patch.object(dial,'REDIAL',self.root/'next'):
            session.render('/maze/raid.htm',f"id=zz001-{saved['slot']['id']}-"+session.token,b'')
            session.start(dial.take_redial(),server)
        moving=decode_map(server.assets['map 0107'])
        self.assertEqual(ramraid.enemy_patrols(moving,maps.decode(moving)['objects']),expected)
        self.assertEqual(json.loads(self.api('POST','/decode',raw)[1])['enemyPatrols'],expected)
        for obj in maps.decode(raw)['objects']:
            if obj[0] == 9:
                self.assertNotIn(f'{obj[1]//64},31',ramraid.enemy_patrols(raw,[(*obj[:4],15)]))

    def test_manage_players(self):
        self.lib.page()
        path = '/players'
        roster = json.loads(self.api('GET',path)[1])
        new = b'name=TestUser&face=Paul&kind=human&subscriber=56789'
        status, body = self.api('POST',path,new,roster['revision'])
        self.assertEqual(status,200,body)
        self.assertNotIn(b'56789',body)
        self.assertEqual(self.api('POST',path,new,roster['revision'])[0],409)
        user = json.loads(body)
        self.assertEqual(user['id'],'ra001')
        for invalid in [new.replace(b'TestUser',b'Other'),new.replace(b'56789',b'11111'),
                        new.replace(b'56789',b''),new.replace(b'Paul',b'invalid')]:
            self.assertEqual(self.api('POST',path,invalid,user['revision'])[0],400)
        session = league.Session(self.lib.database)
        session.identify(b'cdo56789')
        self.assertIn(b'TestUser',session.render('/ram.htm','',b'<!--league-->'))
        edit = b'name=Renamed&face=Chris&kind=human&subscriber='
        status, body = self.api('POST',path+'/ra001',edit,user['revision'])
        self.assertEqual(status,200,body)
        self.assertIn(b'Renamed',session.render('/ram.htm','',b'<!--league-->'))
        status, body = self.api('POST',path+'/ra001',edit+b'99999',json.loads(body)['revision'])
        self.assertEqual(status,200,body)
        self.assertNotIn(b'Renamed',session.render('/ram.htm','',b'<!--league-->'))
        session.identify(b'cdo99999')
        self.assertIn(b'Renamed',session.render('/ram.htm','',b'<!--league-->'))
        status, body = self.api('POST',path+'/ra001',b'successor=',json.loads(body)['revision'])
        self.assertEqual(status,200,body)
        self.assertNotIn(b'Renamed',body)
        self.assertIn(b'ra002',session.render('/maze/join/'+session.token+'.htm','name=Renamed',b''))

    def test_transfer_on_delete(self):
        self.lib.page()
        slot = self.state('102')
        self.lib.delete('102',slot['revision'])
        roster = self.lib.roster_page()
        bot = b'name=Receiver&face=Paul&kind=computer&subscriber='
        status, body = self.api('POST','/players',bot,roster['revision'])
        self.assertEqual(status,200,body)
        rev = json.loads(body)['revision']
        for target in [b'',b'zz001',b'ra999']:
            self.assertEqual(self.api('POST','/players/zz001',b'successor='+target,rev)[0],400)
        status, body = self.api('POST','/players/zz001',b'successor=ra001',rev)
        self.assertEqual(status,200,body)
        reply = json.loads(body)
        self.assertEqual(reply['deleted'][0]['owner'],'Receiver')
        self.assertEqual(self.state('104')['owner'],'Receiver')
        self.assertEqual(self.api('POST',f"/deleted/{slot['id']}/restore")[0],404)
        self.lib.recover(reply['deleted'][0]['id'])
        self.assertEqual(self.state('102')['owner'],'Receiver')
        with league.database(self.lib.database) as db:
            self.assertIsNone(league.standing(db,'zz001'))
            self.assertEqual(league.standing(db,'ra001')['power'],340 if '100' in self.lib.catalog(db) else 230)
            self.assertNotEqual(league.ensure_victory(db,reset=True),'zz001')
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_edit_settings_all_layout_types(self):
        self.lib.page()
        raw = (ramraid.ASSETS/'level001.map').read_bytes()
        self.lib.create('title=Test&owner=zz003&power=120',raw)
        s = league.Session(self.lib.database,ramraid.load(),edits=self.lib.edits)
        s.identify(b'first')
        s.render('/maze/join/'+s.token+'.htm','name=Raider',b'')
        for key in ['100','102','107']:
            slot = self.state(key)
            path = '/mazes/'+key+'/settings'
            flag = int(not slot['stationary'])
            form = f'title=Edited{key}&owner=zz002&power=156&stationary={flag}'.encode()
            for invalid in [form.replace(b'156',b'099'),form.replace(b'zz002',b'noone'),
                            form.replace(('Edited'+key).encode(),b'Silicon+Valley')]:
                self.assertEqual(self.api('POST',path,invalid,slot['revision'])[0],400)
            status, body = self.api('POST',path,form,slot['revision'])
            self.assertEqual(status,200,body)
            self.assertEqual(self.api('POST',path,form,slot['revision'])[0],409)
            edited = self.state(key)
            self.assertEqual(edited['level'],slot['level'])
            self.assertEqual((edited['owner_id'],edited['power'],edited['stationary']),('zz002',156,flag))
            self.assertEqual(edited['title'],'Edited'+key)
            server = SimpleNamespace()
            with patch.object(dial,'REDIAL',self.root/'next'):
                s.render('/maze/raid.htm',f"id=zz002-{edited['id']}-"+s.token,b'')
                s.start(dial.take_redial(),server)
            self.assertEqual(server.assets['SBL 001'][0x1fab],0 if flag else 8)

    def test_create_challenge_and_transfer(self):
        raw = (ramraid.ASSETS/'level000.map').read_bytes()
        session = league.Session(self.lib.database, ramraid.load(), edits=self.lib.edits)
        session.identify(b'first')
        session.render('/maze/join/'+session.token+'.htm','name=Raider',b'')
        status, page = self.api('GET','/')
        self.assertIn(b'Add to league', page)
        self.assertIn(b'Raider', page)
        status, payload = self.api('POST','/slots?title=Blue+Circuit&power=120&owner=zz003',raw)
        self.assertEqual(status, 200, payload)
        info = json.loads(payload)
        self.assertEqual(info['key'], '107')
        self.assertEqual(info['slot']['owner'], 'CYBERMAN')
        self.assertEqual(self.state('107')['power'], 120)
        profile = session.render('/maze/raider.htm','id=zz003',b'').decode()
        query = re.search(r'raid.htm[?](id=zz003-[0-9]+-[a-f0-9]+)">Blue Circuit', profile)[1]
        with patch.object(dial,'REDIAL',self.root/'next'):
            launch = session.render('/maze/raid.htm', query, b'')
            arg = re.search(rb'script1[?]([a-z0-9]{48})',launch)[1].decode()
            self.assertEqual((arg[2:6],arg[40:47]),('0107','0000000'))
            server = SimpleNamespace()
            league.Session(self.lib.database,ramraid.load(),edits=self.lib.edits).start(dial.take_redial(),server)
        self.assertEqual(decode_map(server.assets['map 0107']),raw)
        self.assertIn(b'Maze conquered',session.report(result(arg,120)))
        self.assertEqual(self.state('107')['owner'],'Raider')
        self.assertNotIn(b'Blue Circuit',session.render('/maze/raider.htm','id=zz003',b''))
        with league.database(self.lib.database) as db:
            self.assertEqual(league.standing(db,'ra001')['power'],120)
            self.assertEqual(league.standing(db,'zz003')['power'],110)
        other = (ramraid.ASSETS/'level001.map').read_bytes()
        self.assertEqual(self.api('DELETE','/mazes/107',revision=info['slot']['revision'])[0],409)
        owned = self.state('107')
        changed = self.lib.update('107', owned['revision'], other)
        self.assertTrue(changed['custom'])
        restored = self.lib.update('107', changed['revision'], None)
        self.assertEqual(restored['revision'], owned['revision'])
        self.assertEqual(restored['owner'], 'Raider')
        status, payload = self.api('POST','/slots?title=Second&owner=ra001&power=100',other)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(payload)['key'],'108')
        self.assertEqual(self.state('108')['owner'],'Raider')

    def test_stationary_and_deleted_raid(self):
        raw = (ramraid.ASSETS/'level000.map').read_bytes()
        path = '/slots?title=Demo&power=100&owner=zz001&stationary='
        self.assertEqual(self.api('POST',path+'yes',raw)[0],400)
        status, payload = self.api('POST',path+'1',raw)
        self.assertEqual(status,200)
        slot = json.loads(payload)['slot']
        self.assertTrue(slot['stationary'])
        edited = (ramraid.ASSETS/'level001.map').read_bytes()
        new = self.lib.update('107',slot['revision'],edited)
        s = league.Session(self.lib.database,ramraid.load(),edits=self.lib.edits)
        s.identify(b'first')
        s.render('/maze/join/'+s.token+'.htm','name=Raider',b'')
        server = SimpleNamespace()
        with patch.object(dial,'REDIAL',self.root/'next'):
            launch = s.render('/maze/raid.htm',f"id=zz001-{slot['id']}-"+s.token,b'')
            arg = re.search(rb'script1[?]([a-z0-9]{48})',launch)[1].decode()
            s.start(dial.take_redial(),server)
        self.assertEqual(decode_map(server.assets['map 0107']),edited)
        self.assertEqual(server.assets['SBL 001'][0x1fab],0)
        self.assertEqual(s.library.ai[0x1fab],8)
        with league.database(self.lib.database) as db:
            power = league.standing(db,'zz001')['power']
        self.assertEqual(self.api('DELETE','/mazes/107',revision=new['revision'])[0],200)
        with league.database(self.lib.database) as db:
            self.assertNotIn('107',self.lib.catalog(db))
            self.assertEqual(league.standing(db,'zz001')['power'],power-100)
        restore = f"/deleted/{slot['id']}/restore"
        self.assertEqual(self.api('POST',restore)[0],200)
        self.assertEqual(self.api('POST',restore)[0],404)
        self.assertIn(b'Challenge expired',s.report(result(arg,160)))
        restored = self.state('107')
        self.assertTrue(restored['stationary'])
        self.assertEqual(restored['level'],new['level'])
        self.assertNotEqual(restored['revision'],new['revision'])
        with league.database(self.lib.database) as db:
            self.assertEqual(league.standing(db,'zz001')['power'],power)

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_deleted_victory_stays_deleted_until_reset(self):
        self.lib.page()
        slot = self.state('100')
        self.assertEqual(self.api('DELETE','/mazes/100',revision=slot['revision'])[0],200)
        self.lib.page()
        with league.database(self.lib.database) as db:
            self.assertIsNone(league.ensure_victory(db))
            self.assertNotIn('100',self.lib.catalog(db))
            self.assertEqual(league.ensure_victory(db,reset=True),'zz001')
            self.assertEqual(db.execute('SELECT count(*) FROM deleted_mazes').fetchone()[0],0)

    def test_invalid_creations_are_atomic(self):
        raw = (ramraid.ASSETS/'level000.map').read_bytes()
        path = '/slots?title=New&power=110&owner=zz001'
        for invalid in ['digital+FORTRESS','Victory+Lane','%3Cbad%3E','', 'a'*33]:
            self.assertEqual(self.api('POST',path.replace('New',invalid),raw)[0],400)
        for invalid in ['099','1000','abc','0.5']:
            self.assertEqual(self.api('POST',path.replace('110',invalid),raw)[0],400)
        self.assertEqual(self.api('POST',path.replace('zz001','ra009'),raw)[0],400)
        self.assertEqual(self.api('POST',path,bytes(51200))[0],400)
        self.assertEqual(self.api('POST',path,raw,origin='http://elsewhere')[0],403)
        with league.database(self.lib.database) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM custom_maps').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT max(layout) FROM maps').fetchone()[0],5)

    def test_publish_restore_all(self):
        status, html = self.api('GET','/')
        self.assertEqual(status,200)
        self.assertIn(b'Save league changes',html)
        with league.database(self.lib.database) as db:
            keys = list(self.lib.catalog(db))
        for key in keys:
            old = self.state(key)
            raw = (ramraid.ASSETS/('level001.map' if key=='101' else 'level000.map')).read_bytes()
            status, new = self.api('PUT','/slots/'+key,raw,old['revision'])
            self.assertEqual(status,200,new)
            self.assertTrue(json.loads(new)['custom'])
            self.assertEqual(self.api('DELETE','/slots/'+key,revision=old['revision'])[0],409)
            self.assertEqual(self.api('DELETE','/slots/'+key,revision=json.loads(new)['revision'])[0],200)
            self.assertEqual(self.state(key),old)

    def test_redial_uses_published_map(self):
        s = league.Session(self.root/'league.db',ramraid.load(),edits=self.lib.edits)
        s.identify(b'first')
        s.render('/maze/join/'+s.token+'.htm','name=Raider',b'')
        raw = (ramraid.ASSETS/'level000.map').read_bytes()
        self.lib.update('102',self.state('102')['revision'],raw)
        self.assertEqual(json.loads(self.api('POST','/decode',raw)[1])['edges'],
                         self.state('102')['level']['edges'])
        with self.assertRaises(ValueError):
            self.lib.update('102',self.state('102')['revision'],bytes(51200))
        with patch.object(dial,'REDIAL',self.root/'next'):
            s.render('/maze/raid.htm','id=zz001-2-'+s.token,b'')
            server = SimpleNamespace()
            s.start(dial.take_redial(),server)
        self.assertEqual(decode_map(server.assets['map 0102']),raw)
        self.assertNotEqual(decode_map(s.library.layouts[1]),raw)
