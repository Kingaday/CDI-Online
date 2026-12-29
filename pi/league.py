"""Private, single-line RAM RAID league. One Session per modem call."""
import argparse
import hashlib
from contextlib import closing, contextmanager
from html import escape
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.parse import parse_qs

import dial
import ramraid

DATABASE = Path('/var/lib/cdi/ramraid.db')
EDITS = DATABASE.parent / 'maps'
ORIGIN = 'http://10.77.0.1'
HOME = f'<a href="{ORIGIN}/ram.htm">RAM RAID home</a>'
TABLE = f'<a href="{ORIGIN}/maze/table.htm">League table</a>'
ROUTES = {'/maze/raid.htm', '/maze/table.htm', '/maze/raider.htm', '/maze/register.htm'}
# Disc layouts use indices 0–5. Editor-created layouts follow them.
LAYOUTS = ('Silicon Valley', 'Digital Fortress', 'Memory Bank',
           'Data Prison', 'Circuit Breaker', 'System Failure')
RIVALS = (
    ('MAINFRAME', ((3,120), (1,110))),
    ('BITMASTER', ((2,110),)),
    ('CYBERMAN', ((4,110),)),
    ('PHANTOM', ((0,100),)),
    ('MATRIX', ((5,110),)),
)
PAGE_SIZE = 8
VICTORY = ramraid.VICTORY  # Custom layout in network slot 0100


def initialize(db):
    """Run inside a write transaction. Never reseed a transferred maze."""
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version not in (0, 1, 2, 3, 4, 5, 6, 7):
        raise sqlite3.DatabaseError('Unknown league version')
    if version == 0:
        seed(db)
    if version == 2:
        # Keep Phase 5C test selections separate. None can award a maze.
        db.execute('ALTER TABLE challenges RENAME TO unranked_challenges')
    # Keep the rehearsal column for existing databases. Legacy tests cannot start or score.
    if version < 3:
        db.execute("""CREATE TABLE challenges (
            id INTEGER PRIMARY KEY, player TEXT NOT NULL REFERENCES players(id),
            ticket TEXT UNIQUE NOT NULL, owner TEXT NOT NULL REFERENCES players(id),
            maze INTEGER NOT NULL REFERENCES mazes(id), layout INTEGER NOT NULL,
            target INTEGER NOT NULL, initial INTEGER NOT NULL,
            stamp TEXT NOT NULL, rehearsal INTEGER NOT NULL,
            selected TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, started TEXT,
            reported TEXT, score INTEGER, awarded INTEGER,
            UNIQUE (player, owner, initial, stamp))""")
        db.execute('CREATE INDEX latest ON challenges(player,id)')
        db.execute('CREATE INDEX transfers ON challenges(maze,id) WHERE awarded>0')
    if version < 4:
        if 'active' not in {r[1] for r in db.execute('PRAGMA table_info(mazes)')}:
            db.execute('ALTER TABLE mazes ADD COLUMN active INTEGER NOT NULL DEFAULT 1')
        db.execute('CREATE VIEW IF NOT EXISTS active_mazes AS SELECT * FROM mazes WHERE active=1')
    if version < 5:
        unique_ownership(db)
    if version < 6:
        db.execute('''CREATE TABLE IF NOT EXISTS deleted_mazes (
                      layout INTEGER PRIMARY KEY REFERENCES maps(layout),
                      holding INTEGER UNIQUE NOT NULL REFERENCES mazes(id))''')
    if version < 7:
        # Movement belongs to the layout, including the original seven slots.
        if 'stationary' not in {r[1] for r in db.execute('PRAGMA table_info(maps)')}:
            db.execute('ALTER TABLE maps ADD COLUMN stationary INTEGER NOT NULL DEFAULT 0 CHECK(stationary IN (0,1))')
            db.execute('UPDATE maps SET stationary=1 WHERE layout=?', (VICTORY,))
        if 'stationary' in {r[1] for r in db.execute('PRAGMA table_info(custom_maps)')}:
            db.execute("""UPDATE maps SET stationary=(SELECT stationary FROM custom_maps c WHERE c.layout=maps.layout)
                          WHERE layout IN (SELECT layout FROM custom_maps)""")
            db.execute('ALTER TABLE custom_maps DROP COLUMN stationary')
        if 'retired' not in {r[1] for r in db.execute('PRAGMA table_info(players)')}:
            db.execute('ALTER TABLE players ADD COLUMN retired INTEGER NOT NULL DEFAULT 0')
            db.execute('ALTER TABLE players ADD COLUMN revision INTEGER NOT NULL DEFAULT 0')
        db.execute('DROP VIEW IF EXISTS standings')
        create_standings(db)
        db.execute('PRAGMA user_version=7')


def unique_ownership(db):
    """Retire duplicate holdings without losing references to historical reports."""
    # A winning report names the attacker as player. Only count a win if the
    # attacker still holds that copy. Break timestamp ties by challenge ID.
    db.execute("""WITH winners AS (
                    SELECT maze, player, reported, id,
                           row_number() OVER (PARTITION BY maze ORDER BY reported DESC, id DESC) AS seq
                    FROM challenges WHERE awarded>0 AND rehearsal=0 AND reported IS NOT NULL
                  ), ranked AS (
                    SELECT m.id, row_number() OVER (
                        PARTITION BY m.layout ORDER BY w.reported DESC, w.id DESC,
                        p.subscriber IS NOT NULL DESC,
                        (m.layout=2 AND m.owner='zz002' OR m.layout=4 AND m.owner='zz003') DESC,
                        m.id) AS priority
                    FROM active_mazes m JOIN players p ON p.id=m.owner
                    LEFT JOIN winners w ON w.maze=m.id AND w.player=m.owner AND w.seq=1
                  )
                  UPDATE mazes SET active=0 WHERE id IN (SELECT id FROM ranked WHERE priority>1)""")
    # Old leagues without registrations have no copy of Silicon Valley.
    db.execute("""INSERT INTO mazes(owner,layout,power)
                  SELECT 'zz004',0,100 WHERE NOT EXISTS (SELECT 1 FROM active_mazes WHERE layout=0)""")
    db.execute('CREATE UNIQUE INDEX IF NOT EXISTS one_owner ON mazes(layout) WHERE active=1')
    db.execute('CREATE UNIQUE INDEX IF NOT EXISTS unique_title ON maps(title COLLATE NOCASE)')
    db.execute("""CREATE TABLE IF NOT EXISTS custom_maps (
                  layout INTEGER PRIMARY KEY REFERENCES maps(layout),
                  original BLOB NOT NULL CHECK(length(original)=51200))""")


def create_standings(db):
    db.execute("""CREATE VIEW standings AS
        SELECT id, name, face, computer, power, owned,
               rank() OVER (ORDER BY power DESC) AS place
        FROM (SELECT p.id, p.name, p.face, p.subscriber IS NULL AS computer,
                     coalesce(sum(m.power),0) AS power, count(m.id) AS owned
              FROM players p LEFT JOIN active_mazes m ON m.owner=p.id WHERE p.retired=0 GROUP BY p.id)""")


def seed(db):
    db.execute("""CREATE TABLE players (
        id TEXT PRIMARY KEY NOT NULL, name TEXT UNIQUE COLLATE NOCASE NOT NULL,
        subscriber BLOB UNIQUE, face TEXT NOT NULL CHECK(face IN ('Chris','Paul')),
        registered TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute('CREATE TABLE maps (layout INTEGER PRIMARY KEY, title TEXT NOT NULL)')
    db.execute("""CREATE TABLE mazes (
        id INTEGER PRIMARY KEY, owner TEXT NOT NULL REFERENCES players(id),
        layout INTEGER NOT NULL REFERENCES maps(layout),
        power INTEGER NOT NULL CHECK(power > 0))""")
    db.executemany('INSERT INTO maps VALUES (?,?)', enumerate(LAYOUTS))
    db.execute('CREATE INDEX owned ON mazes(owner)')
    for number, (name, mazes) in enumerate(RIVALS, 1):
        rid = f'zz{number:03}'
        db.execute('INSERT INTO players(id,name,face) VALUES (?,?,?)',
                   (rid, name, 'Chris' if number % 2 else 'Paul'))
        db.executemany('INSERT INTO mazes(owner,layout,power) VALUES (?,?,?)',
                       [(rid, layout, power) for layout, power in mazes])


@contextmanager
def database(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        initialize(db)
        yield db


def ensure_victory(db, *, reset=False):
    """Keep the live holding across upgrades. A reset invalidates its pending raids."""
    if reset:
        db.execute('DELETE FROM deleted_mazes WHERE layout=?', (VICTORY,))
        db.execute('UPDATE mazes SET active=0 WHERE layout=? AND active=1', (VICTORY,))
    elif db.execute('SELECT 1 FROM deleted_mazes WHERE layout=?', (VICTORY,)).fetchone():
        return None
    row = db.execute('SELECT owner FROM active_mazes WHERE layout=?', (VICTORY,)).fetchone()
    if row:
        return row['owner']
    db.execute('INSERT OR IGNORE INTO maps(layout,title,stationary) VALUES (?,?,1)', (VICTORY, 'Victory Lane'))
    owner = db.execute("""SELECT id FROM standings ORDER BY (id='zz001') DESC, computer DESC, id LIMIT 1""").fetchone()[0]
    db.execute("INSERT INTO mazes(owner,layout,power) VALUES (?,?,110)", (owner, VICTORY))
    return owner


def page(title, content):
    return (f'<html><title>RAM RAID</title><body><center><b>{title}</b><p>'
            f'{content}<p>{HOME}</center></body></html>\r\n').encode('ascii')


def profile(db, rid, me, available, token, number=0):
    row = standing(db, rid)
    if not row:
        return page('Raider unavailable', TABLE)
    items = db.execute("""SELECT id, layout, title, power FROM active_mazes JOIN maps USING(layout)
                          WHERE owner=? ORDER BY power DESC, id LIMIT ? OFFSET ?""",
                       (rid, PAGE_SIZE + 1, number * PAGE_SIZE)).fetchall()
    can_raid = me is not None and me['id'] != rid
    lines = []
    for m in items[:PAGE_SIZE]:
        title = escape(m['title'])
        if can_raid and available(m['layout']):
            href = f'{ORIGIN}/maze/raid.htm?id={rid}-{m["id"]}-{token}'
            title = f'<a href="{href}">{title}</a>'
        elif can_raid:
            title += ' (offline)'
        lines.append(f'{title} - {m["power"]}')
    mazes = '<br>'.join(lines)
    nav = []
    for pos, text in [(number-1, 'Previous'), (number+1, 'Next')]:
        if pos >= 0 and (pos < number or len(items) > PAGE_SIZE):
            nav.append(f'<a href="{ORIGIN}/maze/raider.htm?id={rid}&amp;p={pos}">{text}</a>')
    if nav:
        mazes += '<p>' + ' | '.join(nav)
    heading = 'Select maze to raid' if can_raid else 'Mazes owned'
    role = 'Computer' if row['computer'] else 'Player'
    return page(escape(row['name']),
                f'{role} {rid} / Face {row["face"]}<br>Rank {row["place"]} / Power {row["power"]}'
                f'<p><b>{heading}</b><br>{mazes or "None"}<p>{TABLE}')


def table(db, number, me):
    rows = db.execute("""SELECT * FROM standings ORDER BY place, name LIMIT ? OFFSET ?""",
                      (PAGE_SIZE+1, number*PAGE_SIZE)).fetchall()
    lines = ['Rank Raider       Power Mazes']
    for row in rows[:PAGE_SIZE]:
        link = f'{ORIGIN}/maze/raider.htm?id={row["id"]}'
        marker = '*' if row['computer'] else ('>' if row['id'] == me else ' ')
        lines.append(f'{row["place"]:>3} {marker}<a href="{link}">{escape(row["name"].ljust(12))}</a>'
                     f'{row["power"]:>5} {row["owned"]:>4}')
    links = []
    for pos, text in [(number-1, 'Previous'), (number+1, 'Next')]:
        if pos >= 0 and (pos < number or len(rows) > PAGE_SIZE):
            links.append(f'<a href="{ORIGIN}/maze/table.htm?p={pos}">{text}</a>')
    return page('League table', '<pre>' + '\r\n'.join(lines) +
                '</pre>* Computer / &gt; You<p>' + ' | '.join(links))


def slot(layout):
    return 100 if layout == VICTORY else 101 + layout


def map_filename(layout):
    if layout == VICTORY:
        return 'victory.map'
    if layout < len(LAYOUTS):
        return f'level{layout:03}.map'
    return f'league-{slot(layout):04}.map'


def delete_maze(db, holding):
    db.execute('INSERT INTO deleted_mazes SELECT layout,id FROM active_mazes WHERE id=?', (holding,))
    db.execute('UPDATE mazes SET active=0 WHERE id=?', (holding,))


def restore_maze(db, holding):
    # A new holding keeps pending challenges against the deleted one expired.
    row = db.execute('SELECT layout FROM deleted_mazes WHERE holding=?', (holding,)).fetchone()
    if not row:
        raise KeyError(holding)
    db.execute('''INSERT INTO mazes(layout,owner,power)
                  SELECT layout,owner,power FROM mazes WHERE id=?''', (holding,))
    db.execute('DELETE FROM deleted_mazes WHERE holding=?', (holding,))
    return row['layout']


def maze_settings(db, title, owner, power, layout=None):
    title = re.sub(' +', ' ', title.strip()) if isinstance(title, str) else ''
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 .'_-]{0,31}", title):
        raise ValueError('Use a title of 1–32 characters starting with a letter or digit.')
    if (layout != VICTORY and title.lower() == 'victory lane') or db.execute(
            'SELECT 1 FROM maps WHERE title=? COLLATE NOCASE AND layout IS NOT ?', (title, layout)).fetchone():
        raise ValueError('Choose a different title. This name is already in use.')
    if not isinstance(owner, str) or not standing(db, owner):
        raise ValueError('Select an existing owner.')
    if type(power) is not int or not 100 <= power <= 999:
        raise ValueError('Maze power must be a whole number from 100 to 999.')
    return title


def edit_maze(db, row, title, owner, power, stationary):
    layout = row['layout']
    title = maze_settings(db, title, owner, power, layout)
    if (title, owner, power, stationary) == (row['title'], row['owner_id'], row['power'], row['stationary']):
        return
    db.execute('UPDATE maps SET title=?,stationary=? WHERE layout=?', (title, stationary, layout))
    # Never let an old report win a maze after its settings have changed.
    db.execute('UPDATE mazes SET active=0 WHERE id=?', (row['id'],))
    db.execute('INSERT INTO mazes(owner,layout,power) VALUES (?,?,?)', (owner, layout, power))


def add_maze(db, title, owner, power, raw, stationary=False):
    title = maze_settings(db, title, owner, power)
    layout = db.execute('SELECT max(layout)+1 FROM maps').fetchone()[0]
    if slot(layout) > 9999:
        raise ValueError('No free network maze IDs.')
    db.execute('INSERT INTO maps(layout,title,stationary) VALUES (?,?,?)', (layout, title, stationary))
    db.execute('INSERT INTO custom_maps(layout,original) VALUES (?,?)', (layout, raw))
    db.execute('INSERT INTO mazes(owner,layout,power) VALUES (?,?,?)', (owner, layout, power))
    return layout


def next_stamp(db, player, owner, initial):
    # The report echoes DD/MM/HH but omits the maze ID. Allocate a distinct
    # calendar-shaped label per attempt with the same other echoed fields.
    n = db.execute("""SELECT count(*) FROM challenges
                      WHERE player=? AND owner=? AND initial=?""",
                   (player, owner, initial)).fetchone()[0]
    if n >= (2*12+1)*24+5:  # reserve the disc's 030205 for unranked games
        n += 1
    if n >= 28*12*24:
        return None
    return f'{1+n//288:02}{1+n//24%12:02}{n%24:02}'


def add_player(db, name, face, subscriber):
    # Keep retired IDs reserved because historical challenges refer to them.
    number = db.execute("SELECT count(*) FROM players WHERE id LIKE 'r%'").fetchone()[0] + 1
    if number >= 26000:
        raise ValueError('League full.')
    rid = f'r{chr(97+number//1000)}{number%1000:03}'
    db.execute('INSERT INTO players(id,name,face,subscriber) VALUES (?,?,?,?)',
               (rid, name, face, subscriber))
    return rid


def save_player(db, rid, name, face, kind, subscriber):
    name = name.strip()
    if not re.fullmatch('[a-zA-Z0-9]{1,12}', name) or face not in ('Chris','Paul'):
        raise ValueError('Choose a face and use 1–12 letters or digits for the name.')
    if db.execute('SELECT 1 FROM players WHERE name=? AND id IS NOT ?', (name, rid)).fetchone():
        raise ValueError('Player name already taken.')
    old = db.execute('SELECT subscriber FROM players WHERE id=? AND retired=0', (rid,)).fetchone()
    if rid and not old:
        raise KeyError(rid)
    if kind not in ('computer', 'human') or (old and (old[0] is None) != (kind == 'computer')):
        raise ValueError('Invalid player type.')
    key = old[0] if old else None
    if subscriber:
        if kind != 'human' or not re.fullmatch('[a-zA-Z0-9]{1,32}', subscriber):
            raise ValueError('Use the Aberdeen subscriber ID shown on the CD-i.')
        key = hashlib.sha256(('cdo' + subscriber).encode('ascii')).digest()
        if db.execute('SELECT 1 FROM players WHERE subscriber=? AND id IS NOT ?', (key, rid)).fetchone():
            raise ValueError('Subscriber ID already in use.')
    if kind == 'human' and not key:
        raise ValueError('Enter the CD-i subscriber ID.')
    if not old:
        return add_player(db, name, face, key)
    if key != old[0]:
        # Only the original subscriber can finish a raid. Disqualify outstanding tickets.
        db.execute('UPDATE challenges SET rehearsal=1 WHERE player=? AND reported IS NULL', (rid,))
    db.execute('UPDATE players SET name=?,face=?,subscriber=?,revision=revision+1 WHERE id=?',
               (name, face, key, rid))
    return rid


def delete_player(db, rid, successor):
    if not standing(db, rid):
        raise KeyError(rid)
    if not db.execute('SELECT 1 FROM standings WHERE id<>?', (rid,)).fetchone():
        raise ValueError('Add another player before deleting the last one.')
    rows = db.execute("""SELECT m.* FROM mazes m LEFT JOIN deleted_mazes d ON d.holding=m.id
                         WHERE owner=? AND (active=1 OR d.holding IS NOT NULL)""", (rid,)).fetchall()
    if rows and (rid == successor or not standing(db, successor)):
        raise ValueError('Choose another player to receive the mazes.')
    for row in rows:
        db.execute('UPDATE mazes SET active=0 WHERE id=?', (row['id'],))
        new = db.execute('INSERT INTO mazes(owner,layout,power,active) VALUES (?,?,?,?)',
                         (successor, row['layout'], row['power'], row['active'])).lastrowid
        if not row['active']:
            db.execute('UPDATE deleted_mazes SET holding=? WHERE holding=?', (new, row['id']))
    db.execute("UPDATE players SET retired=1,subscriber=NULL,name='@'||id WHERE id=?", (rid,))


def standing(db, rid):
    return db.execute('SELECT * FROM standings WHERE id=?', (rid,)).fetchone()


def settle(db, row, score):
    """The caller holds BEGIN IMMEDIATE across validation, transfer and receipt."""
    before = standing(db, row['player'])
    defender = standing(db, row['owner'])
    required = max(100, row['target'])
    won = score >= required
    award = row['target'] if won else 0
    if won:
        changed = db.execute("""UPDATE mazes SET owner=? WHERE id=? AND owner=?
                                AND layout=? AND power=?""",
                             (row['player'], row['maze'], row['owner'], row['layout'], row['target']))
        if changed.rowcount != 1:
            raise sqlite3.IntegrityError('Maze changed')
    after = standing(db, row['player'])
    opponent = standing(db, row['owner'])
    db.execute("""UPDATE challenges SET reported=CURRENT_TIMESTAMP, score=?, awarded=?
                  WHERE id=?""", (score, award, row['id']))
    title = 'Maze conquered!' if won else 'Power too low'
    return page(title, f'{escape(row["title"])}<br>Power rating {score} / Need {required}'
                f'<br>League gain +{award}<p>{escape(before["name"])}: {before["power"]} to {after["power"]}'
                f'<br>Rank {before["place"]} to {after["place"]}'
                f'<br>{escape(defender["name"])}: {defender["power"]} to {opponent["power"]}'
                f'<p>{TABLE}')


class Session:
    def __init__(self, path=DATABASE, library=None, edits=None):
        self.edits = edits
        self.library = library
        self.path = path
        self.key = None
        self.token = secrets.token_hex(8)

    def available(self, layout):
        if self.library is None:
            return False
        if layout == VICTORY:
            return bool(self.library.victory)
        return layout >= len(LAYOUTS) or layout in self.library.layouts

    def identify(self, login):
        # The modem password never reaches the league. This is profile
        # selection on a dedicated line, not authentication.
        self.key = hashlib.sha256(login).digest() if login else None

    def form(self, error=''):
        return page('Register a RAM Raider', f'{error}<form method="GET" '
                    f'action="{ORIGIN}/maze/join/{self.token}.htm">'
                    'Name (1-12 letters or digits)<br>'
                    '<input name="name" type="text" size="12" maxlength="12"><p>'
                    'Face <input type="radio" name="face" value="Chris" checked>Chris '
                    '<input type="radio" name="face" value="Paul">Paul<p>'
                    '<input type="submit" value="Create raider"></form>')

    def register(self, db, params):
        name = params.get('name', [''])[0].strip()
        face = params.get('face', ['Chris'])[0]
        if (len(params.get('name', [])) != 1 or len(params.get('face', [])) > 1
                or not re.fullmatch('[a-zA-Z0-9]{1,12}', name) or face not in ('Chris', 'Paul')):
            return self.form('Check your name and face.<p>')
        if db.execute('SELECT 1 FROM players WHERE name=?', (name,)).fetchone():
            return self.form('Name taken. Try another.<p>')
        try:
            rid = add_player(db, name, face, self.key)
        except ValueError:
            return page('League full', TABLE)
        return page('Welcome, ' + name, f'Raider {rid}<br>0 mazes / 0 power<p>{TABLE}')

    def challenge(self, db, me, selection):
        # Bind the link to this call, the displayed owner and the exact holding.
        parts = selection.split('-')
        if (not me or len(parts) != 3 or parts[2] != self.token
                or not re.fullmatch('[1-9][0-9]{0,8}', parts[1])):
            return page('Choose a maze again', TABLE)
        row = db.execute("""SELECT m.id, m.layout, m.owner, m.power, p.name, maps.title
                            FROM active_mazes m JOIN maps USING(layout) JOIN players p ON p.id=m.owner
                            WHERE m.id=? AND m.owner=? AND m.owner<>?""",
                         (parts[1], parts[0], me['id'])).fetchone()
        if not row or not self.available(row['layout']):
            return page('Maze unavailable', TABLE)
        number = slot(row['layout'])
        stamp = next_stamp(db, me['id'], row['owner'], me['power'])
        if stamp is None:
            return page('No challenge codes left', TABLE)
        arg = ramraid.launch(number, me['id'], row['owner'], me['power'], stamp=stamp).decode()
        ticket = secrets.token_hex(16)
        db.execute("""INSERT INTO challenges
                      (ticket,player,owner,maze,layout,target,initial,stamp,rehearsal)
                      VALUES (?,?,?,?,?,?,?,?,0)""",
                   (ticket, me['id'], row['owner'], row['id'], row['layout'], row['power'],
                    me['power'], stamp))
        dial.arm_redial(ticket)
        dial.event('RAM RAID challenge armed', f'{number:04}', row['title'])
        return (f'<html><title>RAM RAID</title><body><center><b>{escape(row["title"])}</b><br>'
                f'Owner {escape(row["name"])}<br>Need {max(100,row["power"])} / League {me["power"]}'
                f'<br>Win to take this maze.<p><a href="file:/cgi-bin/script1?{arg}">Start Raid</a><br>'
                'Start now. The game will redial.<p>'
                f'<a href="{ORIGIN}/maze/cancel.htm">Cancel</a></center></body></html>\r\n').encode('ascii')

    def start(self, ticket, server):
        """Resolve the single-use ticket on the new modem call, before SLIP."""
        with database(self.path) as db:
            row = db.execute("""SELECT c.*, p.face AS player_face, o.face AS owner_face, maps.stationary
                                FROM challenges c JOIN players p ON c.player=p.id
                                JOIN players o ON c.owner=o.id JOIN maps ON maps.layout=c.layout
                                JOIN active_mazes m ON m.id=c.maze AND m.owner=c.owner AND m.layout=c.layout
                                WHERE ticket=? AND p.retired=0 AND started IS NULL AND m.power=c.target AND c.rehearsal=0
                                AND c.id=(SELECT max(id) FROM challenges WHERE player=c.player)""", (ticket,)).fetchone()
            if not row or not self.available(row['layout']):
                raise ValueError('RAM RAID challenge expired or unavailable')
            number = slot(row['layout'])
            # Snapshot the published map at redial for the duration of this game.
            layout = row['layout']
            raw = None
            if self.edits:
                name = map_filename(layout)
                try:
                    raw = (self.edits / name).read_bytes()
                except FileNotFoundError:
                    pass
                else:
                    dial.event('RAM RAID custom layout', name)
            if raw is None and layout >= len(LAYOUTS):
                original = db.execute('SELECT original FROM custom_maps WHERE layout=?', (layout,)).fetchone()
                if not original:
                    raise ValueError('Missing league maze')
                raw = original['original']
            selected = self.library.download(row, raw, stationary=bool(row['stationary']))
            db.execute('UPDATE challenges SET started=CURRENT_TIMESTAMP WHERE ticket=?', (ticket,))
        server.assets = selected
        server.owners = {b'cdo' + row['owner'].encode('ascii')}
        label = f'map {number:04}'
        dial.event('RAM RAID challenge', label, 'ready', len(selected[label]) // ramraid.BLOCK, 'fragments')
        return server.owners

    def report(self, query):
        """Apply a structurally validated game report to this caller's latest raid."""
        player, owner = query[8:13], query[16:21]
        try:
            with database(self.path) as db:
                row = db.execute("""SELECT c.*, maps.title FROM challenges c
                    JOIN players p ON p.id=c.player JOIN maps ON maps.layout=c.layout
                    WHERE p.subscriber=? AND c.player=? AND c.owner=? AND c.initial=?
                      AND c.stamp=? AND c.started IS NOT NULL AND c.rehearsal=0""",
                    (self.key, player, owner, int(query[28:35]), query[:6])).fetchone()
                if not row:
                    return page('Unmatched report', 'No league change.<p>'+TABLE)
                if row['reported']:
                    return page('Already reported', f'Power rating {row["score"]}<br>'
                                f'League gain +{row["awarded"]}<p>{TABLE}')
                current = db.execute("""SELECT 1 FROM active_mazes WHERE id=? AND owner=? AND power=?
                    AND layout=? AND NOT EXISTS (SELECT 1 FROM challenges WHERE player=? AND id>?)
                    AND NOT EXISTS (SELECT 1 FROM challenges WHERE maze=? AND awarded>0 AND id>?)""",
                    (row['maze'], owner, row['target'], row['layout'], player,
                     row['id'], row['maze'], row['id'])).fetchone()
                if not current:
                    return page('Challenge expired', 'No league change.<p>'+TABLE)
                score = int(query[25:28])
                receipt = settle(db, row, score)
            outcome = 'maze transferred' if score >= max(100, row['target']) else 'below target'
            dial.event('RAM RAID league', outcome)
            return receipt
        except sqlite3.Error as err:
            dial.event('RAM RAID scoring unavailable', type(err).__name__)
            return page('League unavailable', 'Could not confirm result. Retry the report.')

    def render(self, route, query, home):
        try:
            with database(self.path) as db:
                if self.available(VICTORY):
                    ensure_victory(db)
                return self.route(db, route, parse_qs(query, keep_blank_values=True), home)
        except (sqlite3.Error, OSError) as err:
            dial.event('RAM RAID league unavailable', type(err).__name__)
            return home.replace(b'<!--league-->', b'League unavailable.<p>')

    def route(self, db, route, params, home):
        me = db.execute('SELECT * FROM standings WHERE id IN (SELECT id FROM players WHERE subscriber=?)',
                        (self.key,)).fetchone()
        if route in ('/maze/table.htm', '/maze/raider.htm'):
            value = params.get('p', ['0'])[0]
            number = int(value) if re.fullmatch('[0-9]{1,4}', value) else 0
            if route == '/maze/table.htm':
                return table(db, number, me['id'] if me else None)
            return profile(db, params.get('id', [''])[0], me, self.available, self.token, number)
        if route == '/maze/raid.htm':
            return self.challenge(db, me, params.get('id', [''])[0])
        if me:
            panel = (f'<b>{escape(me["name"])}</b> / {me["id"]}<br>'
                     f'Rank {me["place"]} / Power {me["power"]}<br>'
                     f'<a href="{ORIGIN}/maze/raider.htm?id={me["id"]}">My mazes ({me["owned"]})</a>')
        elif self.key is None:
            panel = 'Dial in to register.'
        elif route == '/maze/register.htm':
            return self.form()
        elif route.startswith('/maze/join/'):
            if route != f'/maze/join/{self.token}.htm':
                return self.form('Call changed. Please register again.<p>')
            return self.register(db, params)
        else:
            panel = f'<a href="{ORIGIN}/maze/register.htm">Register now</a>'
        return home.replace(b'<!--league-->', f'{panel}<br>{TABLE}<p>'.encode('ascii'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reset-victory', action='store_true',
                        help='Reset slot 0100 to 110 power and its default owner, expiring pending raids on it')
    args = parser.parse_args()
    installed = (ramraid.ASSETS / 'victory.map').is_file()
    if installed:
        ramraid.load()  # Verify the map and AI before changing standings.
    elif args.reset_victory:
        parser.error('Extract and install Victory Lane first')
    with database(DATABASE) as db:
        if installed:
            owner = ensure_victory(db, reset=args.reset_victory)
            name = standing(db, owner)['name'] if owner else '(deleted)'
        count = db.execute('SELECT count(*) FROM standings').fetchone()[0]
    if installed:
        print('Victory Lane reset to' if args.reset_victory else 'Victory Lane owner:', name)
    print('RAM RAID league ready, raiders:', count)


if __name__ == '__main__':
    main()
