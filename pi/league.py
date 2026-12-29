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
ORIGIN = 'http://10.77.0.1'
HOME = f'<a href="{ORIGIN}/ram.htm">RAM RAID home</a>'
TABLE = f'<a href="{ORIGIN}/maze/table.htm">League table</a>'
ROUTES = {'/maze/preview.htm', '/maze/raid.htm', '/maze/table.htm', '/maze/raider.htm', '/maze/register.htm'}
# Layout numbers are disc indices. Many owned mazes can use the same layout.
LAYOUTS = ('Silicon Valley', 'Digital Fortress', 'Memory Bank',
           'Data Prison', 'Circuit Breaker', 'System Failure')
RIVALS = (
    ('MAINFRAME', ((3,120), (1,110), (2,110), (4,110))),
    ('BITMASTER', ((1,110), (2,110), (4,110))),
    ('CYBERMAN', ((2,110), (4,110))),
    ('PHANTOM', ((3,120),)),
    ('MATRIX', ((5,110),)),
)
PAGE_SIZE = 8
VICTORY = -1  # Custom layout in network slot 0100


def initialize(db):
    """Run inside a write transaction. Never reseed a transferred maze."""
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version not in (0, 1, 2, 3, 4):
        raise sqlite3.DatabaseError('Unknown league version')
    if version == 0:
        seed(db)
    if version == 2:
        # Keep Phase 5C test selections separate. None can award a maze.
        db.execute('ALTER TABLE challenges RENAME TO unranked_challenges')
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
        db.execute('DROP VIEW IF EXISTS standings')
        create_standings(db)
        db.execute('PRAGMA user_version=4')


def create_standings(db):
    db.execute("""CREATE VIEW standings AS
        SELECT id, name, face, computer, power, owned,
               rank() OVER (ORDER BY power DESC) AS place
        FROM (SELECT p.id, p.name, p.face, p.subscriber IS NULL AS computer,
                     coalesce(sum(m.power),0) AS power, count(m.id) AS owned
              FROM players p LEFT JOIN active_mazes m ON m.owner=p.id GROUP BY p.id)""")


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


def ranked_victory(db, enable):
    """Retain retired holdings for report history and never reuse a challenge."""
    row = db.execute('SELECT owner FROM active_mazes WHERE layout=?', (VICTORY,)).fetchone()
    if not enable:
        db.execute('UPDATE mazes SET active=0 WHERE layout=? AND active=1', (VICTORY,))
        return 'Ranked Victory Lane disabled'
    if row:
        return 'Ranked Victory Lane already active, owner ' + row['owner']
    db.execute('INSERT OR IGNORE INTO maps VALUES (?,?)', (VICTORY, 'Victory Lane'))
    db.execute("INSERT INTO mazes(owner,layout,power) VALUES ('zz001',?,110)", (VICTORY,))
    return 'Ranked Victory Lane enabled for MAINFRAME (+110 power)'


def page(title, content):
    return (f'<html><title>RAM RAID</title><body><center><b>{title}</b><p>'
            f'{content}<p>{HOME}</center></body></html>\r\n').encode('ascii')


def profile(db, rid, me, available, token):
    row = db.execute('SELECT * FROM standings WHERE id=?', (rid,)).fetchone()
    if not row:
        return page('Raider unavailable', TABLE)
    items = db.execute("""SELECT id, layout, title, power FROM active_mazes JOIN maps USING(layout)
                          WHERE owner=? ORDER BY power DESC, id""", (rid,))
    can_raid = me is not None and me['id'] != rid
    lines = []
    for m in items:
        title = escape(m['title'])
        if can_raid and available(m['layout']):
            href = f'{ORIGIN}/maze/raid.htm?id={rid}-{m["id"]}-{token}'
            title = f'<a href="{href}">{title}</a>'
        elif can_raid:
            title += ' (offline)'
        lines.append(f'{title} - {m["power"]}')
    mazes = '<br>'.join(lines)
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


def slot(layout, rehearsal):
    return 100 if rehearsal or layout == VICTORY else 101 + layout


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


def standing(db, rid):
    return db.execute('SELECT * FROM standings WHERE id=?', (rid,)).fetchone()


def settle(db, row, score):
    """The caller holds BEGIN IMMEDIATE across validation, transfer and receipt."""
    before = standing(db, row['player'])
    defender = standing(db, row['owner'])
    required = max(100, row['target'])
    won = score >= required
    award = row['target'] if won else 0
    if row['rehearsal']:
        db.execute('SAVEPOINT preview')
    if won:
        changed = db.execute("""UPDATE mazes SET owner=? WHERE id=? AND owner=?
                                AND layout=? AND power=?""",
                             (row['player'], row['maze'], row['owner'], row['layout'], row['target']))
        if changed.rowcount != 1:
            raise sqlite3.IntegrityError('Maze changed')
    after = standing(db, row['player'])
    opponent = standing(db, row['owner'])
    if row['rehearsal']:
        db.execute('ROLLBACK TO preview')
        db.execute('RELEASE preview')
    db.execute("""UPDATE challenges SET reported=CURRENT_TIMESTAMP, score=?, awarded=?
                  WHERE id=?""", (score, 0 if row['rehearsal'] else award, row['id']))
    title = 'Maze conquered!' if won else 'Power too low'
    note = ''
    if row['rehearsal']:
        title = 'Rehearsal: ' + title
        note = '<br>Preview only. No transfer.'
    return page(title, f'{escape(row["title"])}<br>Power rating {score} / Need {required}'
                f'<br>League gain +{award}<p>{escape(before["name"])}: {before["power"]} to {after["power"]}'
                f'<br>Rank {before["place"]} to {after["place"]}'
                f'<br>{escape(defender["name"])}: {defender["power"]} to {opponent["power"]}'
                f'{note}<p>{TABLE}')


class Session:
    def __init__(self, path=DATABASE, layouts=None, victory=False):
        self.victory = victory
        self.layouts = layouts or {}
        self.path = path
        self.key = None
        self.token = secrets.token_hex(8)

    def available(self, layout):
        return self.victory if layout == VICTORY else layout in self.layouts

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
        number = db.execute('SELECT count(subscriber) FROM players').fetchone()[0] + 1
        if number >= 26000:
            return page('League full', TABLE)
        rid = f'r{chr(97+number//1000)}{number%1000:03}'
        db.execute('INSERT INTO players(id,name,face,subscriber) VALUES (?,?,?,?)',
                   (rid, name, face, self.key))
        db.execute('INSERT INTO mazes(owner,layout,power) VALUES (?,0,100)', (rid,))
        return page('Welcome, ' + name, f'Raider {rid}<br>Silicon Valley / 100 power<p>{TABLE}')

    def challenge(self, db, me, selection, rehearsal=False):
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
        if rehearsal and (not self.victory or row["layout"] == VICTORY):
            return page('Victory Lane unavailable', TABLE)
        number = slot(row['layout'], rehearsal)
        stamp = next_stamp(db, me['id'], row['owner'], me['power'])
        if stamp is None:
            return page('No challenge codes left', TABLE)
        arg = ramraid.launch(number, me['id'], row['owner'], me['power'], stamp=stamp).decode()
        ticket = secrets.token_hex(16)
        db.execute("""INSERT INTO challenges
                      (ticket,player,owner,maze,layout,target,initial,stamp,rehearsal)
                      VALUES (?,?,?,?,?,?,?,?,?)""",
                   (ticket, me['id'], row['owner'], row['id'], row['layout'], row['power'],
                    me['power'], stamp, rehearsal))
        dial.arm_redial(ticket)
        dial.event('RAM RAID challenge armed', f'{number:04}', row['title'])
        alternative = ''
        action = 'Start Raid'
        rules = 'Win to take this maze.'
        if rehearsal:
            action = 'Start Victory Lane'
            rules = 'Rehearsal only. No transfer.'
        elif row['layout'] == VICTORY:
            rules = 'Ranked game. Win to take Victory Lane.'
        elif self.victory:
            alternative = f'<a href="{ORIGIN}/maze/preview.htm?id={selection}">Rehearse on Victory Lane</a><br>'
        return (f'<html><title>RAM RAID</title><body><center><b>{escape(row["title"])}</b><br>'
                f'Owner {escape(row["name"])}<br>Need {max(100,row["power"])} / League {me["power"]}'
                f'<br>{rules}<p><a href="file:/cgi-bin/script1?{arg}">{action}</a><br>'
                f'Start now. The game will redial.<p>{alternative}'
                f'<a href="{ORIGIN}/maze/cancel.htm">Cancel</a></center></body></html>\r\n').encode('ascii')

    def start(self, ticket, server, directory=ramraid.ASSETS):
        """Resolve the single-use ticket on the new modem call, before SLIP."""
        with database(self.path) as db:
            row = db.execute("""SELECT c.*, p.face AS player_face, o.face AS owner_face
                                FROM challenges c JOIN players p ON c.player=p.id
                                JOIN players o ON c.owner=o.id
                                JOIN active_mazes m ON m.id=c.maze AND m.owner=c.owner AND m.layout=c.layout
                                WHERE ticket=? AND started IS NULL AND m.power=c.target
                                AND c.id=(SELECT max(id) FROM challenges WHERE player=c.player)""", (ticket,)).fetchone()
            if not row or not self.available(row['layout']):
                raise ValueError('RAM RAID challenge expired or unavailable')
            number = slot(row['layout'], row['rehearsal'])
            if number == 100:
                if not self.victory or not (directory / 'victory.map').is_file():
                    raise ValueError('Victory Lane unavailable')
                selected = ramraid.load(directory)
            else:
                selected = ramraid.load(directory, challenge=row, maps=self.layouts)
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
                      AND c.stamp=? AND c.started IS NOT NULL""",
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
            outcome = 'rehearsal' if row['rehearsal'] else (
                'maze transferred' if score >= max(100, row['target']) else 'below target')
            dial.event('RAM RAID league', outcome)
            return receipt
        except sqlite3.Error as err:
            dial.event('RAM RAID scoring unavailable', type(err).__name__)
            return page('League unavailable', 'Could not confirm result. Retry the report.')

    def render(self, route, query, home):
        try:
            with database(self.path) as db:
                return self.route(db, route, parse_qs(query, keep_blank_values=True), home)
        except (sqlite3.Error, OSError) as err:
            dial.event('RAM RAID league unavailable', type(err).__name__)
            return home.replace(b'<!--league-->', b'League unavailable.<p>')

    def route(self, db, route, params, home):
        me = db.execute('SELECT * FROM standings WHERE id IN (SELECT id FROM players WHERE subscriber=?)',
                        (self.key,)).fetchone()
        if route == '/maze/table.htm':
            value = params.get('p', ['0'])[0]
            number = int(value) if re.fullmatch('[0-9]{1,4}', value) else 0
            return table(db, number, me['id'] if me else None)
        if route == '/maze/raider.htm':
            return profile(db, params.get('id', [''])[0], me, self.available, self.token)
        if route in ('/maze/raid.htm', '/maze/preview.htm'):
            return self.challenge(db, me, params.get('id', [''])[0], route == '/maze/preview.htm')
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ranked-victory', choices=('on', 'off'))
    option = parser.parse_args().ranked_victory
    if option == 'on':
        if not (ramraid.ASSETS / 'victory.map').is_file():
            parser.error('Install the Victory Lane package first')
        ramraid.load()  # Validate the stationary map and AI before awarding any power.
    with database(DATABASE) as db:
        message = ranked_victory(db, option == 'on') if option else None
        count = db.execute('SELECT count(*) FROM standings').fetchone()[0]
    if message:
        print(message)
    print('RAM RAID league ready, raiders:', count)
