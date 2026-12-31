# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Private league persistence, registration and scoring with real SQLite files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import unittest

import league


class LeagueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'ramraid.db'

    def session(self, subscriber=b'cdo12345'):
        session = league.Session(self.path)
        session.identify(subscriber)
        return session

    def join(self, session, name='Kingaday', face='Paul'):
        return session.render('/maze/join/' + session.token + '.htm',
                              'name=' + name + '&face=' + face, b'<!--league-->')

    def test_upgrade_v6_movement_and_owners(self):
        with league.database(self.path) as db:
            league.ensure_victory(db)
            league.add_maze(db,'Demo Lane','zz003',140,bytes(51200),True)
            db.execute('ALTER TABLE custom_maps ADD COLUMN stationary INTEGER NOT NULL DEFAULT 1')
            db.execute('ALTER TABLE maps DROP COLUMN stationary')
            db.execute('DROP VIEW standings')
            db.execute('ALTER TABLE players DROP COLUMN revision')
            db.execute('ALTER TABLE players DROP COLUMN retired')
            db.execute('PRAGMA user_version=6')
        with league.database(self.path) as db:
            rows = dict(db.execute('SELECT layout,stationary FROM maps'))
            self.assertEqual((rows[league.VICTORY], rows[0], rows[6]), (1,0,1))
            self.assertEqual(league.standing(db,'zz003')['power'],250)
            self.assertEqual(db.execute('SELECT length(original) FROM custom_maps').fetchone()[0],51200)
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())

    def test_upgrade_v5_keeps_moving_faces(self):
        with league.database(self.path) as db:
            db.execute('DROP TABLE deleted_mazes')
            db.execute('DROP TABLE custom_maps')
            db.execute('CREATE TABLE custom_maps(layout INTEGER PRIMARY KEY, original BLOB NOT NULL)')
            db.execute("INSERT INTO maps(layout,title) VALUES (6,'Existing')")
            db.execute("INSERT INTO mazes(layout,owner,power) VALUES (6,'zz001',130)")
            db.execute('INSERT INTO custom_maps VALUES (6,?)', (bytes(51200),))
            db.execute('PRAGMA user_version=5')
        with league.database(self.path) as db:
            row = db.execute('SELECT * FROM custom_maps JOIN active_mazes USING(layout) JOIN maps USING(layout)').fetchone()
            self.assertEqual((row['stationary'], row['owner'], row['power']), (0,'zz001',130))
            self.assertEqual(row['original'], bytes(51200))

    def test_upgrade_v4_prioritizes_latest_win_then_human(self):
        self.join(self.session(), 'First')
        self.join(self.session(b'other'), 'Other')
        with league.database(self.path) as db:
            db.execute('DROP INDEX one_owner')
            db.execute('DROP INDEX unique_title')
            db.execute('DROP TABLE custom_maps')
            db.execute('PRAGMA user_version=4')
            # Both players had a starter copy. With no winner, keep the first human.
            for owner in ('ra001', 'ra002'):
                db.execute('INSERT INTO mazes(owner,layout,power) VALUES (?,0,100)', (owner,))
            # A later report wins over the higher challenge ID.
            for owner, day in [('ra002', '2026-02-02'), ('ra001', '2026-01-01')]:
                maze = db.execute('INSERT INTO mazes(owner,layout,power) VALUES (?,1,110)',
                                  (owner,)).lastrowid
                db.execute("""INSERT INTO challenges
                    (ticket,player,owner,maze,layout,target,initial,stamp,rehearsal,reported,awarded)
                    VALUES (?,?,'zz001',?,1,110,100,'010101',0,?,110)""", (owner,owner,maze,day))
            db.execute("INSERT INTO mazes(owner,layout,power) VALUES ('zz001',2,110)")
        for _ in range(2):
            with league.database(self.path) as db:
                active = dict(db.execute('SELECT layout,owner FROM active_mazes'))
                self.assertEqual(len(active), 6)
                self.assertEqual([active[i] for i in range(3)], ['ra001','ra002','zz002'])
                self.assertEqual(league.standing(db,'ra001')['power'], 100)
                self.assertEqual(league.standing(db,'ra002')['power'], 110)
                self.assertEqual(db.execute('SELECT count(*) FROM mazes WHERE active=0').fetchone()[0],5)
                self.assertEqual(db.execute('SELECT count(*) FROM challenges').fetchone()[0],2)
                self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO mazes(owner,layout,power) VALUES ('zz001',0,100)")

    def test_return_and_new_subscriber(self):
        caller = self.session()
        self.assertIn(b'Raider ra001', self.join(caller))
        returning = self.session()
        self.assertIn(b'Kingaday', returning.render('/ram.htm', '', b'<!--league-->'))
        self.assertIn(b'Kingaday', self.join(returning, 'Rename'))
        second = self.session(b'cdo67890')
        self.assertIn(b'Name taken', self.join(second, 'KINGADAY'))
        self.assertIn(b'Name taken', self.join(second, 'mainframe'))
        self.assertIn(b'ra002', self.join(second, 'Second'))
        with league.database(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM mazes').fetchone()[0], 6)
            humans = db.execute('SELECT name, face, place, power, owned FROM standings '
                                'WHERE NOT computer ORDER BY id')
            self.assertEqual([tuple(r) for r in humans],
                             [('Kingaday','Paul',6,0,0), ('Second','Paul',6,0,0)])
        self.assertNotIn(b'cdo12345', self.path.read_bytes())

    def test_ownership_after_restart(self):
        self.join(self.session())
        with league.database(self.path) as db:
            self.assertEqual([r[0] for r in db.execute('SELECT power FROM standings ORDER BY place')],
                             [230, 110, 110, 110, 100, 0])
            db.execute("UPDATE mazes SET owner='ra001' WHERE owner='zz004'")
        with league.database(self.path) as db:
            scores = {r['id']: (r['owned'], r['power'], r['place'])
                      for r in db.execute('SELECT * FROM standings')}
            self.assertEqual(scores['ra001'], (1, 100, 5))
            self.assertEqual(scores['zz004'], (0, 0, 6))
            self.assertEqual(len(scores), 6)

    def test_stale_forms_and_invalid_input(self):
        caller = self.session()
        stale = '/maze/join/' + caller.token + '.htm'
        self.assertIn(b'Call changed', self.session(b'other').render(stale, 'name=Stale', b''))
        for invalid in ('', 'A'*13, '%3Cimg%3E', 'abc+def'):
            self.assertIn(b'Check your name', self.join(caller, invalid))
        self.assertIn(b'Check your name', self.join(caller, face='unknown'))
        self.assertIn(b'Dial in', self.join(self.session(None)))
        self.assertIn(b'ra001', self.join(caller))

    def test_simultaneous_registration(self):
        session = self.session()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: self.join(session), range(4)))
        with league.database(self.path) as db:
            self.assertEqual(db.execute('SELECT count(subscriber) FROM players').fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM mazes WHERE owner='ra001'").fetchone()[0], 0)

    def test_large_maze_list(self):
        caller = self.session()
        self.join(caller)
        with league.database(self.path) as db:
            for i in range(9):
                league.add_maze(db, 'Custom '+str(i), 'ra001', 110, bytes(51200))
        first = caller.render('/maze/raider.htm','id=ra001',b'')
        self.assertIn(b'Next', first)
        self.assertNotIn(b'Custom 8', first)
        second = caller.render('/maze/raider.htm','id=ra001&p=1',b'')
        self.assertIn(b'Custom 8', second)
        self.assertIn(b'Previous', second)
        self.assertNotIn(b'Next', second)

    def test_paging_and_profile(self):
        for i in range(5):
            caller = self.session(str(i).encode())
            self.join(caller, 'User'+str(i))
        first = caller.render('/maze/table.htm', '', b'')
        self.assertIn(b'Next', first)
        self.assertNotIn(b'User4', first)
        second = caller.render('/maze/table.htm', 'p=1', b'')
        self.assertIn(b'Previous', second)
        self.assertIn(b'User4', second)
        self.assertIn(b'Data Prison', caller.render('/maze/raider.htm', 'id=zz001', b''))
        self.assertIn(b'unavailable', caller.render('/maze/raider.htm', 'id=abc', b''))

    def test_missing_storage_keeps_test_link(self):
        session = league.Session(self.path/'missing'/'db')
        self.assertIn(b'League unavailable.<p>Victory Lane',
                      session.render('/ram.htm', '', b'<!--league-->Victory Lane'))
