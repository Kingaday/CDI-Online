"""Private league persistence, registration and scoring with real SQLite files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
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
            self.assertEqual(db.execute('SELECT count(*) FROM mazes').fetchone()[0], 13)
            humans = db.execute('SELECT name, face, place, power, owned FROM standings '
                                'WHERE NOT computer ORDER BY id')
            self.assertEqual([tuple(r) for r in humans],
                             [('Kingaday','Paul',6,100,1), ('Second','Paul',6,100,1)])
        self.assertNotIn(b'cdo12345', self.path.read_bytes())

    def test_ownership_after_restart(self):
        self.join(self.session())
        with league.database(self.path) as db:
            self.assertEqual([r[0] for r in db.execute('SELECT power FROM standings ORDER BY place')],
                             [450, 330, 220, 120, 110, 100])
            db.execute("UPDATE mazes SET owner='ra001' WHERE owner='zz004'")
        with league.database(self.path) as db:
            scores = {r['id']: (r['owned'], r['power'], r['place'])
                      for r in db.execute('SELECT * FROM standings')}
            self.assertEqual(scores['ra001'], (2, 220, 3))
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
            self.assertEqual(db.execute("SELECT count(*) FROM mazes WHERE owner='ra001'").fetchone()[0], 1)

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
