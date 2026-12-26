"""Issue 02 NNTP bridge to Mixmin with optional single-group posting."""
from contextlib import ExitStack, contextmanager
import re
import socket
import socketserver
import ssl
from urllib.parse import parse_qs, urlsplit

import dial

HOST = 'news.mixmin.net'
GROUP = re.compile(r'[A-Za-z0-9_+-]+(?:[.][A-Za-z0-9_+-]+)*')
FAVORITES = ('rec.games.video.classic', 'comp.sys.amiga.misc', 'comp.sys.cbm', 'sci.astro')
LIMIT = 128 * 1024


def valid(name):
    return len(name) <= 100 and GROUP.fullmatch(name) is not None


def picker(path, post_as=''):
    name = parse_qs(urlsplit(path).query).get('group', [''])[0].strip()
    groups = (name,) if valid(name) else FAVORITES
    page = '<html><title>Usenet</title><body>Mixmin Usenet (read only)<p>'
    if post_as:
        page = '<html><title>Usenet</title><body>Mixmin Usenet (public posting)<p>'
        if not name:
            groups = ('misc.test',) + FAVORITES
    if name and not valid(name):
        page += 'Invalid group name.<br>'
    for group in groups:
        page += f'<a href="news:{group}">{group}</a>'
        if post_as:
            page += f' <a href="post:{group}">Post</a>'
        page += '<br>'
    page += ('<form method="GET" action="http://10.77.0.1/news.htm">'
             'Other group name:<br><input name="group" type="text" size="24">'
             '<input type="submit" value="Go"></form>'
             '<a href="http://10.77.0.1/news.htm">Favorites</a> | '
             '<a href="http://10.77.0.1/">Home</a></body></html>\r\n')
    return page.encode('ascii')


def line(stream, stage='reader check', limit=8192):
    data = stream.readline(limit + 1)
    if not data:
        raise ConnectionError(f'{stage}: peer closed connection')
    if len(data) > limit:
        raise OSError(f'{stage}: line exceeds {limit} bytes')
    if not data.endswith(b'\r\n'):
        raise OSError(f'{stage}: missing CRLF after {len(data)} bytes')
    return data


def status_code(data):
    return data[:3].decode('ascii') if re.match(rb'[0-9]{3} ', data) else 'invalid'


@contextmanager
def mixmin():
    dial.event('NNTP connecting to Mixmin')
    with ExitStack() as stack:
        try:
            stage = 'TLS configuration'
            context = ssl.create_default_context()
            stage = 'Mixmin TCP port 563'
            tcp = stack.enter_context(socket.create_connection((HOST, 563), timeout=12))
            stage = 'Mixmin TLS handshake'
            tls = stack.enter_context(context.wrap_socket(tcp, server_hostname=HOST))
        except OSError as err:
            raise OSError(f'{stage}: {err}') from err
        yield stack.enter_context(tls.makefile('rwb'))


def request(upstream, cmd, arg):
    upstream.write(f'{cmd} {arg}\r\n'.encode('ascii'))
    upstream.flush()
    return line(upstream, f'{cmd} status')


class Reader:
    def __init__(self, stack, connect):
        self.stack = stack
        self.connect = connect
        self.upstream = None
        self.group = None

    def send(self, cmd, arg):
        # Only retry a lost connection before any reply has reached the player.
        for attempt in range(2):
            try:
                if self.upstream is None:
                    self.upstream = self.stack.enter_context(self.connect())
                    banner = status_code(line(self.upstream, 'Mixmin greeting'))
                    if banner not in ('200', '201'):
                        raise OSError(f'Mixmin greeting rejected (status {banner})')
                    dial.event('NNTP Mixmin greeting', banner)
                    if self.group and cmd != 'GROUP':
                        selected = request(self.upstream, 'GROUP', self.group)
                        if status_code(selected) != '211':
                            raise OSError('Could not reselect group on reconnect')
                status = request(self.upstream, cmd, arg)
                if cmd == 'GROUP' and status_code(status) == '211':
                    self.group = arg
                return status
            except (ConnectionError, ssl.SSLEOFError):
                if attempt:
                    raise
                dial.event('NNTP lost upstream before', cmd, 'reply, reconnecting once')
                self.stack.close()
                self.upstream = None


def sender(cfg):
    """Only enable public posting with an explicit, single ASCII mailbox."""
    address = cfg.get('news', {}).get('post_as', '')
    if (isinstance(address, str) and len(address) <= 254
            and re.fullmatch(r'[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@'
                             r'(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}', address)):
        return address
    return ''


def article(data, group, address):
    # Rebuild the Issue 02 headers. Never relay local identity or control fields.
    headers, separator, body = data.partition(b'\r\n\r\n')
    if not separator or not body.strip():
        raise ValueError('missing body')
    fields = {}
    for row in headers.split(b'\r\n'):
        name, sep, value = row.partition(b':')
        name = name.lower()
        if (not sep or name in fields or name not in
                (b'from', b'x-mailer', b'mime-version', b'content-type',
                 b'newsgroups', b'subject', b'references')):
            raise ValueError('unexpected or duplicate header')
        fields[name] = value.strip()
    if fields.get(b'newsgroups') != group.encode('ascii'):
        raise ValueError('target differs from selected group')
    subject = fields.get(b'subject', b'')
    if not re.fullmatch(rb'[ -~]{1,989}', subject):
        raise ValueError('invalid subject')
    result = [b'From: ' + address.encode('ascii'), b'Newsgroups: ' + fields[b'newsgroups'],
              b'Subject: ' + subject, b'MIME-Version: 1.0',
              b'Content-Type: text/plain; charset=us-ascii']
    refs = fields.get(b'references')
    if refs:
        if len(refs) > 986 or not re.fullmatch(rb'<[^<>\s]+>(?:[ \t]+<[^<>\s]+>)*', refs):
            raise ValueError('invalid references')
        result.append(b'References: ' + refs)
    # Body already has NNTP dot stuffing. Preserve it and add one terminator.
    return b'\r\n'.join(result) + separator + body + b'.\r\n'


def post(client, write, reader, address):
    # Buffer before opening a fresh TLS connection so modem delays cannot
    # expire the POST transaction. Never replay a possibly accepted article.
    write(b'340 Send article\r\n')
    dial.event('NNTP POST 340 awaiting article')
    data = bytearray()
    while True:
        row = line(client, 'CD-i article', 1001)
        if row == b'.\r\n':
            break
        if (len(data) + len(row) > LIMIT or not re.fullmatch(rb'[\t -~]*\r\n', row)
                or row.startswith(b'.') and not row.startswith(b'..')):
            dial.event('NNTP POST rejected invalid text or size')
            write(b'441 Invalid or oversized article\r\n')
            return False
        data.extend(row)
    try:
        payload = article(bytes(data), reader.group, address)
    except ValueError as err:
        dial.event('NNTP POST rejected', str(err))
        write(b'441 Invalid article\r\n')
        return True
    reader.stack.close()
    reader.upstream = None
    submitted = False
    try:
        with reader.connect() as upstream:
            banner = status_code(line(upstream, 'posting greeting'))
            if banner != '200':
                dial.event('NNTP POST unavailable', banner)
                write(b'441 Posting unavailable\r\n')
                return True
            upstream.write(b'POST\r\n')
            upstream.flush()
            ready = status_code(line(upstream, 'POST status'))
            if ready != '340':
                dial.event('NNTP POST refused', ready)
                write(b'441 Posting refused\r\n')
                return True
            submitted = True
            upstream.write(payload)
            upstream.flush()
            final = status_code(line(upstream, 'POST result'))
    except OSError as err:
        dial.event('NNTP POST', 'outcome unknown' if submitted else 'not submitted',
                   type(err).__name__)
        write(b'441 Outcome unknown, check group before retrying\r\n' if submitted
              else b'441 Posting unavailable\r\n')
        return False
    dial.event('NNTP POST result', final)
    write(b'240 Article received OK\r\n' if final == '240' else b'441 Posting failed\r\n')
    return True


def session(client, write, connect=mixmin, post_as=''):
    with ExitStack() as stack:
        serve(client, write, Reader(stack, connect), post_as)


def serve(client, write, reader, post_as):
    greeting = b'201 CD-i Mixmin reader (no posting)\r\n'
    if post_as:
        greeting = b'200 CD-i Mixmin posting enabled\r\n'
    write(greeting)
    dial.event('NNTP local greeting sent')
    empty_range = None
    while True:
        raw = client.readline(513)
        if not raw:
            return
        if len(raw) > 512 or not raw.endswith(b'\n'):
            write(b'500 Invalid command line\r\n')
            return
        cmd, _, arg = raw.decode('ascii', 'replace').strip().partition(' ')
        cmd = cmd.upper()
        if cmd == 'QUIT':
            write(b'205 Closing connection\r\n')
            return
        if cmd == 'MODE' and arg.upper() == 'READER':
            write(greeting)
            continue
        if cmd == 'POST':
            if not post_as or arg or not reader.group:
                dial.event('NNTP POST blocked', 'disabled' if not post_as else 'select a group')
                write(b'440 Posting not permitted\r\n')
            elif not post(client, write, reader, post_as):
                return
            continue
        if cmd == 'GROUP' and valid(arg):
            expected = b'211'
        elif cmd == 'ARTICLE' and re.fullmatch('[0-9]{1,10}', arg):
            expected = b'220'
        elif cmd == 'XOVER' and re.fullmatch('[0-9]{1,10}-[0-9]{1,10}', arg):
            first, last = map(int, arg.split('-'))
            # Issue 02 echoes the empty GROUP bounds (RFC 3977 section 6.1.1).
            if (first, last) == empty_range:
                write(b'224 Overview follows\r\n.\r\n')
                dial.event('NNTP XOVER 224 empty group', first, last)
                continue
            if not first <= last < first + 200:
                dial.event('NNTP rejected XOVER range', first, last)
                write(b'501 Invalid or excessive range\r\n')
                continue
            expected = b'224'
        else:
            dial.event('NNTP unsupported command or argument')
            write(b'500 Unsupported command or argument\r\n')
            continue
        dial.event('NNTP requesting', cmd, arg if cmd == 'XOVER' else '')
        status = reader.send(cmd, arg)
        code = status[:3]
        dial.event('NNTP', cmd, status_code(status))
        if code != expected:
            if not re.fullmatch(b'[45][0-9]{2}', code):
                raise OSError(f'{cmd}: unexpected status {status_code(status)}')
            write(status)
            if code == b'400':
                return
            continue
        # Preserve wire dot stuffing. Never deliver half an article as a success.
        reply = bytearray(status)
        if cmd == 'GROUP':
            fields = status.split()[1:4]
            if len(fields) != 3 or not all(v.isdigit() and len(v) <= 10 for v in fields):
                raise OSError('Invalid GROUP article bounds')
            count, low, high = map(int, fields)
            dial.event('NNTP GROUP estimate', count, 'low', low, 'high', high)
            empty_range = None
            if count == 0 and (low == high + 1 or low == high == 0):
                empty_range = (low, high)
        else:
            rows = 0
            while True:
                data = line(reader.upstream, f'{cmd} data after {len(reply)} bytes', LIMIT)
                reply.extend(data)
                if len(reply) > LIMIT:
                    dial.event('NNTP', cmd, 'exceeds response limit', LIMIT)
                    write(b'400 Response too large for CD-i\r\n')
                    return
                if data == b'.\r\n':
                    break
                rows += 1
            if cmd == 'XOVER':
                dial.event('NNTP overview rows', rows)
        write(bytes(reply))
        dial.event('NNTP sent', cmd, len(reply), 'bytes')


class News(socketserver.StreamRequestHandler):
    timeout = 120

    def handle(self):
        try:
            session(self.rfile, self.wfile.write, post_as=sender(getattr(self.server, 'cfg', {})))
        except OSError as err:
            dial.event('NNTP connection error', type(err).__name__, str(err))
            try:
                self.wfile.write(b'400 News unavailable\r\n')
            except OSError:
                pass


def check():
    """Exercise the actual handler without opening a listening port or modem."""
    import threading
    client, server = socket.socketpair()
    with client, server:
        client.settimeout(25)
        worker = threading.Thread(target=News, args=(server, None, None), daemon=True)
        worker.start()
        with client.makefile('rb') as reader:
            def expect(code):
                status = line(reader)
                if not status.startswith(code + b' '):
                    raise SystemExit('Unexpected NNTP status ' + repr(status[:3]))
                return status.split()

            expect(b'201')
            client.sendall(b'GROUP rec.games.video.classic\r\n')
            high = int(expect(b'211')[3])
            client.sendall(f'XOVER {max(1, high-19)}-{high}\r\n'.encode())
            expect(b'224')
            article = None
            for row in iter(lambda: line(reader, limit=LIMIT), b'.\r\n'):
                article = int(row.split(b'\t')[0])
            if article is None:
                raise SystemExit('No recent articles in range')
            client.sendall(f'ARTICLE {article}\r\n'.encode())
            expect(b'220')
            size = sum(len(row) for row in iter(lambda: line(reader, limit=LIMIT), b'.\r\n'))
            client.sendall(b'QUIT\r\n')
            expect(b'205')
            print('Mixmin TLS OK, article received:', size, 'bytes')


if __name__ == '__main__':
    check()
