# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Replay a complete Issue 02 report against temporary league databases."""
from concurrent.futures import ThreadPoolExecutor
from functools import reduce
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
import ramraid_web


def result(arg, score):
    # Reproduce cdi_maze's four report sections, including the short last check.
    query = ''
    for block, length in [(arg[6:8] + arg[11:15] + '4', 7), (arg[16:21] + '27', 15),
                          (arg[24:29] + '31', 23), ('9' + f'{score:03}' + arg[40:47], 31)]:
        query += block
        query += str(reduce(xor, query[:length].encode()) % 10)
    return query


class ScoringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'league.db'
        marker = patch.object(dial, 'REDIAL', self.path.with_name('next'))
        marker.start()
        self.addCleanup(marker.stop)
        self.library = ramraid.Library(dict.fromkeys(range(6), bytes(512)),
                                       {'Chris': b'C', 'Paul': b'P'}, bytes(40*512))
        self.s = self.login()
        self.s.render('/maze/join/'+self.s.token+'.htm','name=Kingaday',b'')

    def login(self, uid=b'first'):
        s = league.Session(self.path, self.library)
        s.identify(uid)
        return s

    def choose(self, maze=2, start=True):
        route = '/maze/raid.htm'
        page = self.s.render(route, f'id=zz001-{maze}-{self.s.token}', b'')
        arg = re.search(rb'script1[?]([0-9a-z]{48})"',page)[1].decode()
        if start:
            self.login().start(dial.take_redial(), SimpleNamespace())
        return arg

    def submit(self, query, uid=b'first'):
        return ramraid_web.report('/cgi-bin/gamend.pl', query, self.login(uid))

    def standings(self):
        with league.database(self.path) as db:
            return {r['id']:(r['power'],r['place'],r['owned']) for r in db.execute('SELECT * FROM standings')}

    def test_edited_maze_expires_started_raid(self):
        query = result(self.choose(),160)
        with league.database(self.path) as db:
            row = db.execute("""SELECT m.*,m.owner AS owner_id,title,stationary FROM active_mazes m
                                JOIN maps USING(layout) WHERE m.id=2""").fetchone()
            league.edit_maze(db,row,row['title'],'zz001',110,True)
        self.assertIn(b'Challenge expired', self.submit(query))
        self.assertEqual(self.standings()['ra001'][0],0)

    def test_deleted_challenger_cannot_redial(self):
        self.choose(start=False)
        with league.database(self.path) as db:
            league.delete_player(db,'ra001',None)
        with self.assertRaises(ValueError):
            self.s.start(dial.take_redial(),SimpleNamespace())

    def test_exact_target_transfer_and_replay(self):
        query = result(self.choose(),110)
        self.assertIn(b'Maze conquered!',self.submit(query))
        self.assertIn(b'Already reported',self.submit(query))
        rows = self.standings()
        self.assertEqual(rows['ra001'],(110,2,1))
        self.assertEqual(rows['zz001'],(120,1,1))
        with league.database(self.path) as db:
            self.assertEqual(db.execute('SELECT owner FROM mazes WHERE id=2').fetchone()[0],'ra001')
            self.assertEqual(db.execute('SELECT owner FROM mazes WHERE id=3').fetchone()[0],'zz002')
            self.assertEqual(tuple(db.execute('SELECT score,awarded FROM challenges').fetchone()),(110,110))

    def test_competing_reports_can_only_award_once(self):
        query = result(self.choose(),120)
        with ThreadPoolExecutor(4) as pool:
            pages = list(pool.map(self.submit,[query]*4))
        self.assertEqual(sum(b'Maze conquered!' in p for p in pages),1)
        self.assertEqual(self.standings()['ra001'][0],110)

    def test_below_target_is_final(self):
        arg = self.choose()
        self.assertIn(b'Power too low',self.submit(result(arg,100)))
        self.assertIn(b'Already reported',self.submit(result(arg,110)))
        self.assertEqual(self.standings()['ra001'][0],0)

    def test_stale_and_wrong_reports(self):
        self.assertIn(b'Unmatched',self.submit(result(self.choose(start=False),120)))
        old = self.choose()
        new = self.choose(1)
        query = result(new,110)
        self.assertIn(b'expired',self.submit(result(old,110)))
        self.assertIn(b'Unmatched',self.submit(query,b'other'))
        self.assertIn(b'Unmatched',self.submit(result(new[:40]+'0000101'+new[-1],110)))
        self.assertIn(b'No recognised',self.submit(query[:-1]+'X'))
        self.assertEqual(self.standings()['ra001'][0],0)
        with league.database(self.path) as db:
            db.execute("UPDATE mazes SET owner='zz002' WHERE id=1")
        self.assertIn(b'expired',self.submit(query))

    def test_legacy_rehearsal_cannot_transfer(self):
        before = self.standings()
        arg = self.choose()
        with league.database(self.path) as db:
            db.execute("UPDATE challenges SET rehearsal=1")
        self.assertIn(b'Unmatched', self.submit(result(arg,160)))
        self.assertIn(b'Local test only', self.submit(result(ramraid.ORIGINAL_LAUNCH.decode(),160)))
        self.assertEqual(self.standings(),before)

    def test_migrate_phase5c(self):
        before = self.standings()
        with league.database(self.path) as db:
            db.execute('DROP TABLE challenges')
            db.execute('CREATE TABLE challenges (ticket TEXT PRIMARY KEY)')
            db.execute("INSERT INTO challenges VALUES ('old-test')")
            db.execute('PRAGMA user_version=2')
        self.assertEqual(before,self.standings())
        with league.database(self.path) as db:
            self.assertEqual(db.execute('SELECT ticket FROM unranked_challenges').fetchone()[0],'old-test')
        self.assertIn(b'Maze conquered!',self.submit(result(self.choose(),120)))

    def victory_id(self):
        with league.database(self.path) as db:
            rows = db.execute('SELECT id FROM active_mazes WHERE layout=?', (league.VICTORY,)).fetchall()
            self.assertEqual(len(rows), 1)
            return rows[0][0]

    def reset_victory(self):
        with league.database(self.path) as db:
            league.ensure_victory(db, reset=True)

    def test_ranked_victory_upgrade_and_reset(self):
        self.library.victory = bytes(512)
        self.s.render('/ram.htm', '', b'')
        maze = self.victory_id()
        before = self.standings()
        self.assertEqual(self.standings()['zz001'], (340,1,3))
        profile = self.s.render('/maze/raider.htm', 'id=zz001', b'')
        self.assertIn(f'zz001-{maze}-{self.s.token}">Victory Lane'.encode(), profile)
        arg = self.choose(maze)
        self.assertEqual(arg[2:6], '0100')
        query = result(arg,160)
        receipt = self.submit(query)
        self.assertIn(b'Maze conquered!', receipt)
        self.assertIn(b'League gain +110', receipt)
        self.assertNotIn(b'Preview', receipt)
        self.login().render('/ram.htm', '', b'')
        self.assertEqual(self.victory_id(), maze)
        self.assertIn(b'Already reported', self.submit(query))
        self.assertEqual(self.standings()['zz001'], (230,1,2))
        self.assertEqual(self.standings()['ra001'], (110,2,1))
        self.assertIn(b'Victory Lane', self.login().render('/maze/raider.htm','id=ra001',b''))
        self.reset_victory()
        self.reset_victory()
        self.assertEqual(self.standings(), before)
        self.assertNotIn(b'Victory Lane', self.login().render('/maze/raider.htm','id=ra001',b''))
        self.assertIn(b'Already reported', self.submit(query))
        self.assertEqual(self.standings(), before)

    def test_reset_command_and_existing_owner(self):
        def run(*options):
            with patch.object(league, 'DATABASE', self.path), patch.object(ramraid, 'ASSETS', self.path.parent), \
                    patch('sys.argv', ['league.py', *options]), patch('ramraid.load'):
                league.main()

        with self.assertRaises(SystemExit), patch('sys.stderr'):
            run('--reset-victory')
        self.path.with_name('victory.map').touch()
        run()
        maze = self.victory_id()
        with league.database(self.path) as db:
            db.execute("UPDATE mazes SET owner='ra001' WHERE id=?", (maze,))
        run()
        self.assertEqual(self.victory_id(), maze)
        self.assertEqual(self.standings()['ra001'][0], 110)
        run('--reset-victory')
        self.assertNotEqual(self.victory_id(), maze)
        self.assertEqual(self.standings()['ra001'][0], 0)
        self.assertEqual(self.standings()['zz001'][0], 340)

    def test_reset_invalidates_pending_redial(self):
        self.library.victory = bytes(512)
        self.s.render('/ram.htm', '', b'')
        self.choose(self.victory_id(), start=False)
        self.reset_victory()
        with self.assertRaisesRegex(ValueError, 'expired'):
            self.login().start(dial.take_redial(), SimpleNamespace())

    def test_retired_victory_cannot_be_claimed(self):
        self.library.victory = bytes(512)
        self.s.render('/ram.htm', '', b'')
        maze = self.victory_id()
        self.library.victory = None
        self.assertIn(b'Victory Lane (offline)', self.s.render('/maze/raider.htm','id=zz001',b''))
        self.library.victory = bytes(512)
        old = result(self.choose(maze),160)
        self.reset_victory()
        self.assertNotEqual(maze, self.victory_id())
        self.assertIn(b'expired', self.submit(old))
        self.assertIn(b'Maze conquered!', self.submit(result(self.choose(),110)))
        self.reset_victory()
        self.assertEqual(self.standings()['ra001'], (110,2,1))
        self.assertEqual(self.standings()['zz001'], (230,1,2))

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_real_ranked_download(self):
        self.library = ramraid.load()
        self.s = self.login()
        self.s.render('/ram.htm', '', b'')
        arg = self.choose(self.victory_id(), start=False)
        server = SimpleNamespace()
        self.login().start(dial.take_redial(), server)
        self.assertEqual(len(server.assets['map 0100']), 7*512)
        self.assertEqual(server.assets['SBL 001'][0x1fab], 0)
        self.assertIn(b'Maze conquered!', self.submit(result(arg,160)))
        self.assertEqual(self.standings()['ra001'], (110,2,1))
