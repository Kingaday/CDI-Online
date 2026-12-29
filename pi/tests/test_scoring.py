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
import web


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
        self.maps = {i: b'fixture' for i in range(6)}
        self.s = self.login()
        self.s.render('/maze/join/'+self.s.token+'.htm','name=Kingaday',b'')

    def login(self, uid=b'first'):
        s = league.Session(self.path, self.maps, victory=True)
        s.identify(uid)
        return s

    def choose(self, maze=2, preview=False, start=True):
        route = '/maze/preview.htm' if preview else '/maze/raid.htm'
        page = self.s.render(route, f'id=zz001-{maze}-{self.s.token}', b'')
        arg = re.search(rb'script1[?]([0-9a-z]{48})"',page)[1].decode()
        if start:
            with patch('ramraid.load',return_value={'map '+arg[2:6]: bytes(512)}), \
                 patch.object(Path, 'is_file',return_value=True):
                self.login().start(dial.take_redial(), SimpleNamespace())
        return arg

    def submit(self, query, uid=b'first'):
        return web.ramraid_report('/cgi-bin/gamend.pl', query, self.login(uid))

    def standings(self):
        with league.database(self.path) as db:
            return {r['id']:(r['power'],r['place'],r['owned']) for r in db.execute('SELECT * FROM standings')}

    def test_exact_target_transfer_and_replay(self):
        query = result(self.choose(),110)
        self.assertIn(b'Maze conquered!',self.submit(query))
        self.assertIn(b'Already reported',self.submit(query))
        rows = self.standings()
        self.assertEqual(rows['ra001'],(210,4,2))
        self.assertEqual(rows['zz001'],(340,1,3))
        with league.database(self.path) as db:
            self.assertEqual(db.execute('SELECT owner FROM mazes WHERE id=2').fetchone()[0],'ra001')
            self.assertEqual(db.execute('SELECT owner FROM mazes WHERE id=5').fetchone()[0],'zz002')
            self.assertEqual(tuple(db.execute('SELECT score,awarded FROM challenges').fetchone()),(110,110))

    def test_competing_reports_can_only_award_once(self):
        query = result(self.choose(),120)
        with ThreadPoolExecutor(4) as pool:
            pages = list(pool.map(self.submit,[query]*4))
        self.assertEqual(sum(b'Maze conquered!' in p for p in pages),1)
        self.assertEqual(self.standings()['ra001'][0],210)

    def test_below_target_is_final(self):
        arg = self.choose()
        self.assertIn(b'Power too low',self.submit(result(arg,100)))
        self.assertIn(b'Already reported',self.submit(result(arg,110)))
        self.assertEqual(self.standings()['ra001'][0],100)

    def test_stale_and_wrong_reports(self):
        self.assertIn(b'Unmatched',self.submit(result(self.choose(start=False),120)))
        old = self.choose()
        new = self.choose(3)
        query = result(new,110)
        self.assertIn(b'expired',self.submit(result(old,110)))
        self.assertIn(b'Unmatched',self.submit(query,b'other'))
        self.assertIn(b'Unmatched',self.submit(result(new[:40]+'0000101'+new[-1],110)))
        self.assertIn(b'No recognised',self.submit(query[:-1]+'X'))
        self.assertEqual(self.standings()['ra001'][0],100)
        with league.database(self.path) as db:
            db.execute("UPDATE mazes SET owner='zz002' WHERE id=3")
        self.assertIn(b'expired',self.submit(query))

    def test_rehearsal_and_normal_victory_lane_do_not_award(self):
        old = self.choose(start=False)
        arg = self.choose(preview=True)
        self.assertEqual(arg[2:6],'0100')
        before = self.standings()
        self.assertIn(b'Unmatched',self.submit(result(old,120)))
        self.assertIn(b'Local test only',self.submit(result(ramraid.POWER_TEST.decode(),160)))
        page = self.submit(result(arg,160))
        self.assertIn(b'Preview only',page)
        self.assertIn(b'100 to 210',page)
        self.assertIn(b'450 to 340',page)
        self.assertEqual(before,self.standings())
        self.assertIn(b'Already reported',self.submit(result(arg,160)))
        with league.database(self.path) as db:
            self.assertEqual(db.execute('SELECT sum(awarded) FROM challenges').fetchone()[0],0)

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

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_real_rehearsal_download(self):
        self.maps = ramraid.layouts()
        arg = self.choose(preview=True,start=False)
        server = SimpleNamespace()
        self.login().start(dial.take_redial(), server)
        self.assertEqual(server.owners,{b'cdozz001'})
        self.assertEqual(len(server.assets['map 0100']),7*512)
        self.assertEqual(server.assets['SBL 001'][0x1fab],0)
        self.assertIn(b'Preview only',self.submit(result(arg,160)))

    def toggle(self, enabled):
        with league.database(self.path) as db:
            league.ranked_victory(db, enabled)
            if enabled:
                return db.execute('SELECT id FROM active_mazes WHERE layout=?',
                                  (league.VICTORY,)).fetchone()[0]

    def test_temporary_ranked_victory(self):
        before = self.standings()
        maze = self.toggle(True)
        self.assertEqual(self.standings()['zz001'], (560,1,5))
        profile = self.s.render('/maze/raider.htm', 'id=zz001', b'')
        self.assertIn(f'zz001-{maze}-{self.s.token}">Victory Lane'.encode(), profile)
        arg = self.choose(maze)
        self.assertEqual(arg[2:6], '0100')
        query = result(arg,160)
        receipt = self.submit(query)
        self.assertIn(b'Maze conquered!', receipt)
        self.assertIn(b'League gain +110', receipt)
        self.assertNotIn(b'Preview', receipt)
        self.assertEqual(self.toggle(True), maze)
        self.assertIn(b'Already reported', self.submit(query))
        self.assertEqual(self.standings()['zz001'], (450,1,4))
        self.assertEqual(self.standings()['ra001'], (210,4,2))
        self.assertIn(b'Victory Lane', self.login().render('/maze/raider.htm','id=ra001',b''))
        self.toggle(False)
        self.toggle(False)
        self.assertEqual(self.standings(), before)
        self.assertNotIn(b'Victory Lane', self.login().render('/maze/raider.htm','id=ra001',b''))
        self.assertIn(b'Already reported', self.submit(query))
        self.assertEqual(self.standings(), before)

    def test_retired_victory_cannot_be_claimed(self):
        maze = self.toggle(True)
        self.s.victory = False
        self.assertIn(b'Victory Lane (offline)', self.s.render('/maze/raider.htm','id=zz001',b''))
        self.s.victory = True
        old = result(self.choose(maze),160)
        self.toggle(False)
        self.assertNotEqual(maze, self.toggle(True))
        self.assertIn(b'expired', self.submit(old))
        self.assertIn(b'Maze conquered!', self.submit(result(self.choose(),110)))
        self.toggle(False)
        self.assertEqual(self.standings()['ra001'], (210,4,2))
        self.assertEqual(self.standings()['zz001'], (340,1,3))

    @unittest.skipUnless((ramraid.ASSETS/'victory.map').is_file(), 'requires Victory Lane')
    def test_real_ranked_download(self):
        arg = self.choose(self.toggle(True), start=False)
        server = SimpleNamespace()
        self.login().start(dial.take_redial(), server)
        self.assertEqual(len(server.assets['map 0100']), 7*512)
        self.assertEqual(server.assets['SBL 001'][0x1fab], 0)
        self.assertIn(b'Maze conquered!', self.submit(result(arg,160)))
        self.assertEqual(self.standings()['ra001'], (210,4,2))
