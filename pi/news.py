"""Read-only Issue 02 NNTP bridge to Mixmin. No credentials or posting."""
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


def picker(path):
    name = parse_qs(urlsplit(path).query).get('group', [''])[0].strip()
    groups = (name,) if valid(name) else FAVORITES
    page = '<html><title>Usenet</title><body>Mixmin Usenet (read only)<p>'
    if name and not valid(name):
        page += 'Invalid group name.<br>'
    for group in groups:
        page += f'<a href="news:{group}">{group}</a><br>'
    page += ('<form method="GET" action="http://10.77.0.1/news.htm">'
             'Other group name:<br><input name="group" type="text" size="24">'
             '<input type="submit" value="Go"></form>'
             '<a href="http://10.77.0.1/news.htm">Favorites</a> | '
             '<a href="http://10.77.0.1/">Home</a></body></html>\r\n')
    return page.encode('ascii')


def line(stream):
    data = stream.readline(8193)
    if len(data) > 8192 or not data.endswith(b'\r\n'):
        raise OSError('Incomplete or oversized NNTP line')
    return data


def session(client, write, upstream):
    if line(upstream)[:4] not in (b'200 ', b'201 '):
        raise OSError('Mixmin refused reader connection')
    greeting = b'201 CD-i Mixmin reader (no posting)\r\n'
    write(greeting)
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
            write(b'440 Posting not permitted\r\n')
            continue
        if cmd == 'GROUP' and valid(arg):
            expected = b'211'
        elif cmd == 'ARTICLE' and re.fullmatch('[0-9]{1,10}', arg):
            expected = b'220'
        elif cmd == 'XOVER' and re.fullmatch('[0-9]{1,10}-[0-9]{1,10}', arg):
            first, last = map(int, arg.split('-'))
            if not first <= last < first + 200:
                write(b'501 Invalid or excessive range\r\n')
                continue
            expected = b'224'
        else:
            write(b'500 Unsupported command or argument\r\n')
            continue
        upstream.write(f'{cmd} {arg}\r\n'.encode('ascii'))
        upstream.flush()
        status = line(upstream)
        code = status[:3]
        dial.event('NNTP', cmd, code.decode('ascii', 'replace'))
        if code != expected:
            if not re.fullmatch(b'[45][0-9]{2}', code):
                raise OSError('Unexpected NNTP reply')
            write(status)
            if code == b'400':
                return
            continue
        # Preserve wire dot stuffing. Never deliver half an article as a success.
        reply = bytearray(status)
        if cmd != 'GROUP':
            while True:
                data = line(upstream)
                reply.extend(data)
                if len(reply) > LIMIT:
                    write(b'400 Response too large for CD-i\r\n')
                    return
                if data == b'.\r\n':
                    break
        write(bytes(reply))


class News(socketserver.StreamRequestHandler):
    timeout = 120

    def handle(self):
        dial.event('NNTP connecting to Mixmin')
        try:
            context = ssl.create_default_context()
            with socket.create_connection((HOST, 563), timeout=12) as tcp, \
                    context.wrap_socket(tcp, server_hostname=HOST) as tls, \
                    tls.makefile('rwb') as upstream:
                session(self.rfile, self.wfile.write, upstream)
        except OSError as err:
            dial.event('NNTP connection error', type(err).__name__, err.errno)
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
            for row in iter(lambda: line(reader), b'.\r\n'):
                article = int(row.split(b'\t')[0])
            if article is None:
                raise SystemExit('No recent articles in range')
            client.sendall(f'ARTICLE {article}\r\n'.encode())
            expect(b'220')
            size = sum(len(row) for row in iter(lambda: line(reader), b'.\r\n'))
            client.sendall(b'QUIT\r\n')
            expect(b'205')
            print('Mixmin TLS OK, article received:', size, 'bytes')


if __name__ == '__main__':
    check()
