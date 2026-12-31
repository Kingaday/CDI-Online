# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Issue 02 challenge selection, cross-call handoff and private map replay."""
from functools import reduce
from io import StringIO
from operator import xor
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import dial
import league
import ramraid
from tests.test_ramraid import decode_map


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'league.db'
        marker = patch.object(dial, 'REDIAL', self.path.with_name('next'))
        marker.start()
        self.addCleanup(marker.stop)
        self.session = league.Session(self.path, SimpleNamespace(layouts=set(range(6)), victory=None))
        self.session.identify(b'first')
        self.join(self.session, 'Kingaday', 'Paul')

    def join(self, session, name, face):
        result = session.render('/maze/join/'+session.token+'.htm',
                                f'name={name}&face={face}', b'')
        self.assertIn(b'Welcome', result)

    def test_existing_league_upgrade(self):
        with league.database(self.path) as db:
            db.execute('DROP TABLE challenges')
            db.execute('PRAGMA user_version=1')
        with league.database(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 7)
            self.assertEqual(db.execute('SELECT count(*) FROM challenges').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM mazes').fetchone()[0], 6)
            self.assertEqual(db.execute("SELECT power FROM standings WHERE id='ra001'").fetchone()[0], 0)

    def test_invalid_selections_do_not_arm(self):
        s = self.session
        guest = league.Session(self.path, s.library)
        self.assertNotIn(b'raid.htm?', guest.render('/maze/raider.htm','id=zz001',b''))
        self.assertNotIn(b'raid.htm?', s.render('/maze/raider.htm','id=ra001',b''))
        self.assertNotIn(b'Start Raid', guest.render('/maze/raid.htm','id=zz001-1-'+guest.token,b''))
        for uid, number in [('zz001',90), ('zz002',1), ('ra001',12)]:
            self.assertNotIn(b'Start Raid', s.render('/maze/raid.htm', f'id={uid}-{number}-{s.token}', b''))
        self.assertNotIn(b'Start Raid', s.render('/maze/raid.htm','id=zz001-1-stale',b''))
        s.library.layouts.clear()
        self.assertIn(b'offline', s.render('/maze/raider.htm','id=zz001',b''))
        self.assertNotIn(b'Start Raid', s.render('/maze/raid.htm', 'id=zz001-1-'+s.token, b''))
        self.assertFalse(dial.take_redial())

    def test_challenge_log_omits_maze_title(self):
        s = self.session
        with league.database(self.path) as db:
            db.execute("UPDATE maps SET title='PrivateMaze' WHERE layout=(SELECT layout FROM mazes WHERE id=1)")
        with patch('sys.stdout', new_callable=StringIO) as log:
            page = s.render('/maze/raid.htm','id=zz001-1-'+s.token,b'')
        self.assertIn(b'PrivateMaze', page)
        self.assertIn('RAM RAID challenge armed', log.getvalue())
        self.assertNotIn('PrivateMaze', log.getvalue())

    def test_redial_cancel_and_expiry(self):
        s = self.session
        with patch('dial.time.monotonic',return_value=200):
            s.render('/maze/raid.htm','id=zz001-1-'+s.token,b'')
        with patch('dial.time.monotonic',return_value=381):
            self.assertFalse(dial.take_redial())
        s.render('/maze/raid.htm','id=zz001-1-'+s.token,b'')
        self.assertTrue(dial.take_redial())
        self.assertFalse(dial.take_redial())

    @unittest.skipUnless(ramraid.ASSETS.is_dir(),'requires private Issue 02 files')
    def test_all_holdings_after_redial(self):
        library = ramraid.load()
        self.assertEqual(set(library.layouts), set(range(6)))
        s = self.session
        s.library = library
        other = league.Session(self.path)
        other.identify(b'second')
        self.join(other, 'Other', 'Chris')
        with league.database(self.path) as db:
            holdings = db.execute("""SELECT m.*,p.face FROM mazes m JOIN players p ON p.id=m.owner
                                     WHERE owner!='ra001' AND layout>=0""").fetchall()
        self.assertEqual(len(holdings), 6)
        for maze in holdings:
            owner, layout = maze['owner'], maze['layout']
            body = s.render('/maze/raider.htm','id='+owner,b'').decode()
            query = re.search(r'/maze/raid.htm[?](id='+owner+'-'+str(maze['id'])+'-[a-f0-9]+)',body)[1]
            confirmation = s.render('/maze/raid.htm',query,b'')
            arg = re.search(rb'script1[?]([a-z0-9]{48})"',confirmation)[1]
            for i in (15,23,31,39,47):
                self.assertEqual(arg[i]-48, reduce(xor,arg[:i])%10)
            self.assertEqual((arg[16:21],arg[24:29],arg[40:47]),(b'ra001',owner.encode(),b'0000000'))
            resource = int(arg[2:6])
            self.assertEqual(resource,101+layout)
            ticket = dial.take_redial()
            self.assertTrue(ticket)
            self.assertFalse(dial.take_redial())
            new = league.Session(self.path, library)
            server = SimpleNamespace()
            owner_name = new.start(ticket, server)
            self.assertEqual(owner_name,b'cdo'+owner.encode())
            with self.assertRaises(ValueError):
                new.start(ticket, server)
            def fetch(cmd, number, name=b'test'):
                def block(i):
                    request = ramraid.HEADER.pack(i,cmd,number,i)+name
                    return ramraid.reply(request,server.assets,server.owner_name)
                count = block(0)[2]
                return b''.join(block(i)[3][6:] for i in range(count))
            files = ramraid.ASSETS
            self.assertEqual(decode_map(fetch(0x81,resource)),(files/f'level{layout:03}.map').read_bytes())
            self.assertIsNone(ramraid.reply(bytes.fromhex('008100640000'),server.assets,server.owner_name))
            self.assertEqual(fetch(0x83,0,b'cdo'+owner.encode()),(files/ramraid.FACES[maze['face']]).read_bytes())
            self.assertEqual(fetch(0x83,0),(files/'paulc.fce').read_bytes())
            self.assertEqual(fetch(0x82,1),(files/'level02.cai').read_bytes().ljust(40*512,b'\0'))
        with league.database(self.path) as db:
            self.assertEqual(db.execute("SELECT power FROM standings WHERE id='ra001'").fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM challenges').fetchone()[0],6)
