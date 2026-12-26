"""Private CD-i gateway for Python 3.11+ on Linux."""
import argparse
import datetime
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
import gzip
import io
from itertools import islice
from urllib.parse import urljoin, urlsplit, parse_qs, urlencode, quote
from collections import OrderedDict
import sys
import contextlib
import hmac
import html
from html.parser import HTMLParser
import re
import secrets
import http.client
import http.server
import ipaddress
import poplib
import quopri
import socket
import socketserver
import ssl
import struct
import threading
import tomllib

import dial
import news

PI = '10.77.0.1'
OLD = '194.130.212.34'
LIMIT = 256 * 1024


def addresses(cfg):
    names = dict.fromkeys(('cdi.test', 'www.cd-online.co.uk', 'ns.pipex.net',
                           'mailhost.cd-online.co.uk', 'news.cd-online.co.uk'), PI)
    for n, host in enumerate(cfg['sites'], 1):
        if host in names or n > 254 or cfg['sites'][host] not in ('http','https'):
            raise ValueError('Invalid site entry')
        names[host] = f'198.18.1.{n}'
    return names


def answer(query, names):
    if len(query) < 17 or query[2] & 248 or query[4:6] != b'\0\1':
        return
    i, labels = 12, []
    while i < len(query) and query[i]:
        size = query[i]
        if size > 63 or i + size >= len(query):
            return
        labels.append(query[i+1:i+1+size])
        i += size + 1
    if i > 266 or i+5 > len(query):
        return
    host = b'.'.join(labels).lower().decode('ascii', 'replace')
    ip = names.get(host)
    flags = 0x8400 | ((query[2] & 1) << 8) | (0 if ip else 3)
    record = b''
    if ip and query[i+1:i+5] == b'\0\1\0\1':
        record = struct.pack('!HHHIH4s', 0xc00c, 1, 1, 30, 4, socket.inet_aton(ip))
    dial.event('DNS', ip or 'unknown')
    return query[:2] + struct.pack('!5H', flags, 1, int(bool(record)), 0, 0) + query[12:i+5] + record


class DNS(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        reply = answer(data, self.server.names)
        if reply:
            sock.sendto(reply, self.client_address)


def mailbox(cfg, user, password):
    mail = cfg['mail']
    local_user = mail.get('local_user', cfg['local']['user'])
    accepted = dial.matches(user, local_user) or hmac.compare_digest(user, ('h'+local_user).encode('ascii'))
    if not accepted or not hmac.compare_digest(
            password, mail.get('local_password', cfg['local']['password']).encode('ascii')):
        raise PermissionError
    if not mail['host']:
        return None
    remote = poplib.POP3_SSL(mail['host'], 995, timeout=15, context=ssl.create_default_context())
    try:
        remote.user(mail['user'])
        remote.pass_(mail['password'])
        return remote
    except Exception:
        remote.close()
        raise


def mail_for_player(lines, preview=None):
    """Decode the inline plain-text part, including partial TOP responses."""
    if b'' not in lines:
        return lines
    split = lines.index(b'')
    if split + 1 == len(lines):
        return lines
    try:
        msg = BytesParser(policy=policy.default).parsebytes(b'\r\n'.join(lines) + b'\r\n')
        part = msg.get_body(preferencelist=('plain',))
        if part is None:
            dial.event('POP3 no inline plain text')
            return lines
        encoding = str(part.get('Content-Transfer-Encoding', '')).strip().lower()
        payload = part.get_payload(decode=True)
        if payload is None:
            return lines
        # Some messages still contain encoded line breaks after MIME parsing.
        # Require repeated soft-wrapped newlines so literal "=0A" survives.
        residual = len(re.findall(rb'(?im)=0A=\r?$', payload)) >= 2
        if residual:
            payload = quopri.decodestring(payload)
        elif part is msg and encoding not in ('quoted-printable', 'base64'):
            return lines
        elif encoding not in ('', '7bit', '8bit', 'quoted-printable', 'base64'):
            return lines
        if residual:
            try:
                text = payload.decode('utf-8')
            except UnicodeDecodeError:
                text = payload.decode('latin-1')
            dial.event('POP3 decoded residual quoted-printable')
        else:
            text = payload.decode(part.get_content_charset() or 'latin-1', errors='replace')
    except (ValueError, LookupError, RecursionError, MessageError):
        return lines

    # Keep the original sender, subject and folded headers byte-for-byte.
    result = []
    skip = False
    for row in lines[:split]:
        if not row.startswith((b' ', b'\t')):
            skip = row.partition(b':')[0].lower().startswith(b'content-')
        if not skip:
            result.append(row)
    result.extend([b'Content-Type: text/plain; charset=iso-8859-1',
                   b'Content-Transfer-Encoding: 8bit', b''])
    body = text.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '').removesuffix('\n')
    rows = body.encode('latin-1', errors='replace').split(b'\n')
    # Decoding soft breaks can produce lines longer than the original POP3 wire lines.
    chunks = (row[start:start + 998] for row in rows
              for start in range(0, max(1, len(row)), 998))
    result.extend(islice(chunks, preview))
    return result


# Issue 02 selects TOP n 60 instead of RETR when LIST reports >4096.
PLAYER_MAIL_LIMIT = 4096


def mail_size(lines):
    return sum(len(row) + 2 for row in lines)


def short_letter(remote, n, original_size):
    """Only advertise a shorter size if the whole plain text fits."""
    try:
        lines = remote.top(n, 100)[1]
        size = mail_size(lines)
        if size > LIMIT or b'' not in lines:
            return
        if size != original_size:
            # A partial TOP may contain a complete first alternative followed
            # by HTML. Require its next MIME boundary before trusting the text.
            msg = BytesParser(policy=policy.default).parsebytes(b'\r\n'.join(lines))
            if msg.get_content_type() != 'multipart/alternative' or not msg.is_multipart():
                return
            parts = msg.get_payload()
            if (len(parts) < 2 or parts[0].get_content_type() != 'text/plain'
                    or msg.get_body(preferencelist=('plain',)) is not parts[0]):
                return
        rendered = mail_for_player(lines)
        split = rendered.index(b'')
        if rendered is lines:
            msg = BytesParser(policy=policy.default).parsebytes(b'\r\n'.join(lines))
            if msg.get_content_type() != 'text/plain':
                return
        # Modern transit and signature headers alone can exceed the player limit.
        compact = []
        keep = False
        for row in rendered[:split]:
            if not row.startswith((b' ', b'\t')):
                keep = row.partition(b':')[0].lower() in (
                    b'from', b'to', b'cc', b'reply-to', b'date', b'subject', b'message-id',
                    b'in-reply-to', b'references', b'mime-version', b'content-type',
                    b'content-transfer-encoding')
            if keep:
                compact.append(row)
        compact.extend(rendered[split:])
        if mail_size(compact) <= PLAYER_MAIL_LIMIT:
            return compact
    except (poplib.error_proto, ValueError, LookupError, RecursionError, MessageError):
        return


def pop_session(stream, write, cfg):
    def send(data):
        write(data+b'\r\n')
    # Bound speculative TOP requests and keep compact copies for this login only.
    letters = {}
    checked = set()

    def listed_size(n, size):
        if (PLAYER_MAIL_LIMIT < size <= LIMIT and n not in checked and len(checked) < 8):
            checked.add(n)
            letter = short_letter(remote, n, size)
            if letter is not None:
                letters[n] = letter
                dial.event('POP3 compact letter', size, 'to', mail_size(letter), 'bytes')
        return mail_size(letters[n]) if n in letters else size

    user = remote = None
    ready = False
    send(b'+OK CD-i')
    try:
        while True:
            raw = stream.readline(513)
            if not raw or len(raw) > 512 or not raw.endswith(b'\n'):
                return
            cmd, _, arg = raw.rstrip(b'\r\n').partition(b' ')
            cmd = cmd.upper()
            if cmd == b'QUIT':
                send(b'+OK bye')
                return
            if not ready:
                if cmd == b'USER' and arg:
                    user = arg
                    send(b'+OK')
                elif cmd == b'PASS' and user:
                    remote = mailbox(cfg, user, arg)
                    ready = True
                    send(b'+OK')
                else:
                    send(b'-ERR login required')
                continue
            if cmd == b'STAT':
                count, total = remote.stat() if remote else (0,0)
                send(b'+OK %d %d' % (count,total))
            elif cmd == b'LIST' and not arg:
                lines = remote.list()[1] if remote else []
                send(b'+OK %d messages' % len(lines))
                for item in lines:
                    n, size = map(int, item.split()[:2])
                    send(b'%d %d' % (n, listed_size(n, size)))
                send(b'.')
            elif cmd in (b'TOP',b'RETR',b'LIST') and remote:
                args = arg.split()
                if len(args) != (2 if cmd == b'TOP' else 1) or not all(a.isdigit() for a in args):
                    send(b'-ERR arguments')
                    continue
                n = int(args[0])
                if not n:
                    send(b'-ERR number')
                    continue
                original = int(remote.list(n).split()[2]) if n not in letters else 0
                if cmd == b'LIST':
                    send(b'+OK %d %d' % (n, listed_size(n, original)))
                    continue
                preview = None
                if n in letters:
                    lines = letters[n]
                    if cmd == b'TOP':
                        lines = lines[:lines.index(b'') + 1 + min(int(args[1]), 100)]
                elif cmd == b'TOP':
                    preview = min(int(args[1]), 100)
                    lines = remote.top(n, preview)[1]
                elif original <= LIMIT:
                    lines = remote.retr(n)[1]
                else:
                    send(b'-ERR message too large')
                    continue
                if mail_size(lines) > LIMIT:
                    send(b'-ERR message too large')
                    continue
                if n not in letters:
                    lines = mail_for_player(lines, preview)
                size = mail_size(lines)
                if size > LIMIT:
                    send(b'-ERR message too large')
                    continue
                markers = sum(b'=0A=' in row.upper() for row in lines)
                dial.event('POP3', cmd.decode('ascii'), size, 'bytes, encoded line markers:', markers)
                send(b'+OK %d octets' % size)
                for s in lines:
                    send(b'.'+s if s.startswith(b'.') else s)
                send(b'.')
            elif cmd in (b'NOOP', b'RSET'):
                send(b'+OK')
            else:
                send(b'-ERR read only or unavailable')
    except (OSError, ValueError, poplib.error_proto) as err:
        dial.event('Mailbox error', type(err).__name__)
        send(b'-ERR mailbox unavailable')
    finally:
        if remote:
            remote.close()  # never commit deletions


class Mail(socketserver.StreamRequestHandler):
    timeout = 90

    def handle(self):
        dial.event('POP3 connection')
        pop_session(self.rfile, self.wfile.write, self.server.cfg)


class WebError(ValueError):
    """Safe, bounded explanation to display on the player."""


def web_reason(err):
    if isinstance(err, WebError):
        return str(err)
    if isinstance(err, socket.gaierror):
        return 'Pi DNS lookup failed'
    if isinstance(err, ssl.SSLCertVerificationError):
        return f'TLS certificate check failed (code {err.verify_code}). Check Pi clock and CA certificates'
    if isinstance(err, ssl.SSLError):
        return 'TLS handshake failed'
    if isinstance(err, TimeoutError):
        return 'Upstream connection timed out'
    if isinstance(err, OSError):
        return f'Pi network error (errno {err.errno})'
    return 'Upstream protocol error (' + type(err).__name__ + ')'


def fetch(host, scheme, path):
    # Only the operator's configured origins. Keep hostname for Host and TLS SNI.
    for _ in range(5):
        addresses = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
        ips = list(dict.fromkeys(item[4][0] for item in addresses))
        public = [ip for ip in ips if ipaddress.IPv4Address(ip).is_global
                  and not ipaddress.IPv4Address(ip).is_multicast]
        if not public:
            raise WebError('Pi DNS returned no public IPv4 address')

        def connect(dest, timeout, source):
            for ip in public[:2]:
                try:
                    return socket.create_connection((ip, dest[1]), timeout, source)
                except OSError:
                    if ip == public[:2][-1]:
                        raise

        cls = http.client.HTTPSConnection if scheme == 'https' else http.client.HTTPConnection
        with contextlib.closing(cls(host, timeout=10)) as conn:
            conn._create_connection = connect
            conn.request('GET', path, headers={'Accept-Encoding':'gzip, identity', 'User-Agent':'CDiGateway/1'})
            response = conn.getresponse()
            status = response.status
            if status in (301,302,303,307,308):
                location = response.getheader('Location')
                if not location:
                    raise WebError('Redirect without a destination')
                target = urlsplit(urljoin(f'{scheme}://{host}{path}', location))
                if (target.hostname != host or target.username is not None
                        or target.scheme not in (scheme,'https')
                        or target.port not in (None, 443 if target.scheme == 'https' else 80)):
                    raise WebError('Redirect outside configured site blocked')
                scheme = target.scheme
                path = (target.path or '/') + ('?' + target.query if target.query else '')
                dial.event('Upstream redirect', host, status, scheme)
                continue
            if status != 200:
                raise WebError(f'Website returned HTTP {status}')
            kind = response.headers.get_content_type()
            if kind not in ('text/html','text/plain','image/jpeg','image/gif'):
                raise WebError('Unsupported page type')
            encoding = response.getheader('Content-Encoding','identity').strip().lower()
            body = response.read(LIMIT+1)
            if len(body) > LIMIT:
                raise WebError('Response exceeds 256 KiB')
            if encoding == 'gzip':
                import zlib
                try:
                    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                        body = stream.read(LIMIT+1)
                except (OSError, EOFError, zlib.error):
                    raise WebError('Invalid gzip response') from None
                if len(body) > LIMIT:
                    raise WebError('Decoded page exceeds 256 KiB')
            elif encoding not in ('identity',''):
                raise WebError('Unsupported response encoding')
            return kind, body
    raise WebError('Too many redirects')


WEB_ERRORS = (OSError, ValueError, http.client.HTTPException)


def check_web(host, scheme):
    print('Pi UTC clock', datetime.datetime.now(datetime.timezone.utc).isoformat())
    print('Testing', scheme, host)
    try:
        kind, body = fetch(host, scheme, '/')
    except WEB_ERRORS as err:
        print('FAILED', web_reason(err))
        if isinstance(err, ssl.SSLCertVerificationError):
            print(err.verify_message)
        return 1
    print('OK HTTP 200', kind, len(body), 'bytes')
    return 0


class ExampleText(HTMLParser):
    """Small text preview for the example.org comparison page."""
    def __init__(self):
        super().__init__()
        self.skip = set()
        self.parts = []
        self.title = []

    def handle_starttag(self, tag, attrs):
        if tag in ('head', 'style', 'script', 'title', 'template'):
            self.skip.add(tag)
        if tag == 'body':
            self.skip.discard('head')

    def handle_endtag(self, tag):
        self.skip.discard(tag)

    def handle_data(self, data):
        if 'title' in self.skip:
            self.title.append(data)
        elif not self.skip:
            self.parts.append(data)


def live_example(server):
    host = 'example.org'
    kind, body = fetch(host, server.cfg['sites'][host], '/')
    if kind != 'text/html':
        raise WebError('Expected HTML from example.org')
    parser = ExampleText()
    parser.feed(body.decode('utf-8', 'replace'))
    parser.close()
    text = ' '.join(' '.join(parser.parts).split())
    title = ' '.join(''.join(parser.title).split())
    if title and not text.startswith(title):
        text = title + ' - ' + text
    if not text:
        raise WebError('No readable text in example.org response')
    ticket = str(100000 + secrets.randbelow(900000))
    # Keep only the most recent public example page, so both views use
    # identical upstream bytes. Never save arbitrary browsing or mail data.
    server.last_example = (ticket, body)
    dial.event('Live example', ticket, 'upstream bytes', len(body),
               'expected title', 'Example Domain' in text)
    preview = html.escape(text[:600]).encode('ascii', 'replace').decode('ascii')
    return ('<html><body><h1>Live ' + ticket + '</h1><p>' + preview +
            '</p><p><a href="http://10.77.0.1/raw' + ticket +
            '.htm">Original HTML</a></p></body></html>\r\n').encode('ascii')


# The player only sees short local links. The Pi retains FrogFind's full
# result paths in RAM for this call and performs no background crawling.
FROG_HOME = 'http://10.77.0.1/frog.htm'
FROG_NAV = '<a href="' + FROG_HOME + '">FrogFind</a>'
FROG_START = b"""<html><title>FrogFind</title><body><center>
<img src="http://10.77.0.1/frog.gif" width="174" height="80" alt="FrogFind!">
<form method="GET" action="http://10.77.0.1/frog.htm">
Search or enter a public URL:<br>
<input type="text" name="q" size="24">
<input type="submit" value="Go"></form>
<a href="http://10.77.0.1/philips.htm">Philips CD-i search</a><br>
<a href="http://10.77.0.1/news.htm">Usenet newsgroups</a>
<p><a href="http://10.77.0.1/about.htm">About FrogFind</a><br>
<small>Built by <a href="http://10.77.0.1/retro.htm"><b>Action Retro</b></a> |
Logo by <a href="http://10.77.0.1/mac84.htm"><b>Mac84</b></a> |<br>
Powered by DuckDuckGo | v2.0</small></p></center></body></html>\r\n"""


def frog_logo(store):
    if store.logo is None:
        kind, data = fetch('frogfind.com', 'https', '/img/frogfind.gif')
        if (kind != 'image/gif' or data[:6] not in (b'GIF87a', b'GIF89a')
                or len(data) < 13 or struct.unpack('<HH', data[6:10]) != (174, 80)):
            raise WebError('Unexpected FrogFind logo format')
        store.logo = data
    return store.logo


class FrogStore:
    def __init__(self):
        self.logo = None
        self.items = OrderedDict()
        self.lock = threading.Lock()

    def add(self, obj):
        with self.lock:
            key = secrets.token_hex(4)
            self.items[key] = obj
            if len(self.items) > 2048:
                self.items.popitem(last=False)
        return 'http://10.77.0.1/f' + key + '.htm'

    def get(self, key):
        with self.lock:
            if key not in self.items:
                raise WebError('Link expired. Open FrogFind again.')
            self.items.move_to_end(key)
            return self.items[key]


def frog_query(text):
    text = text.strip()
    if not text or len(text) > 800 or any(ord(c) < 32 for c in text):
        raise WebError('Enter a short search or public URL')
    if text.lower().startswith(('http://','https://')):
        dest = urlsplit(text)
        if not dest.hostname or dest.username is not None:
            raise WebError('Use a public URL without credentials')
        return '/read?' + urlencode({'a':text})
    return '/?' + urlencode({'q':text})


def frog_link(href):
    # Only follow reader and search links on FrogFind itself.
    try:
        dest = urlsplit(urljoin('https://frogfind.com/',href))
    except ValueError:
        return None
    if (dest.netloc.lower() != 'frogfind.com' or dest.scheme not in ('http','https')
            or dest.path not in ('/','/read') or not dest.query or len(href)>4096):
        return None
    return dest.path + '?' + quote(dest.query, safe="=&%+;,:/?-._~")


class FrogPage(HTMLParser):
    """Render a small text-and-links subset, with bounded local pages."""
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.hidden = set()
        self.link = None
        self.anchor = []
        self.pages = ['']
        self.links = {}

    def add(self, part):
        if len(self.pages[-1]) + len(part) > 3000:
            self.pages.append('')
        if part != '<br>' or (self.pages[-1] and not self.pages[-1].endswith('<br><br>')):
            self.pages[-1] += part

    def handle_starttag(self, tag, attrs):
        if tag in ('head','script','style','form','template'):
            self.hidden.add(tag)
        if tag == 'body':
            self.hidden.discard('head')
        if self.hidden:
            return
        if tag == 'a':
            self.link = frog_link(dict(attrs).get('href') or '')
            self.anchor = []
        elif tag in ('p','br','hr','li','h1','h2','h3','tr','div'):
            self.add('<br>')
        elif tag == 'img' and self.link:
            self.handle_data(dict(attrs).get('alt') or '')

    def handle_endtag(self, tag):
        self.hidden.discard(tag)
        if self.hidden:
            return
        if tag == 'a' and self.link:
            label = ' '.join(self.anchor)[:160]
            if label and not (self.link in self.links and label.startswith(('http://','https://'))):
                if self.link not in self.links and len(self.links) < 512:
                    self.links[self.link] = self.store.add(('fetch',self.link))
                url = self.links.get(self.link)
                clean = html.escape(label, quote=False)
                self.add(f'<a href="{url}">{clean}</a> ' if url else clean+' ')
            self.link = None
            self.anchor = []
        elif tag in ('h1','h2','h3','p','li'):
            self.add('<br>')

    def handle_data(self, data):
        if self.hidden:
            return
        text = ' '.join(data.split()).encode('ascii','replace').decode()
        if self.link:
            if text:
                self.anchor.append(text)
        else:
            for word in text.split():
                for i in range(0,len(word),160):
                    self.add(html.escape(word[i:i+160],quote=False)+' ')

    def render(self):
        pages = [p for p in self.pages if p.replace('<br>','').strip()]
        if not pages:
            raise WebError('No readable FrogFind text')
        following = ''
        for n in range(len(pages),0,-1):
            nav = FROG_NAV + f' | {n}/{len(pages)}'
            if following:
                nav += ' | <a href="' + following + '">Next</a>'
            result = ('<html><body>'+nav+'<hr>'+pages[n-1]+'<hr>'+nav+
                      '</body></html>\r\n').encode('ascii')
            if n > 1:
                following = self.store.add(('page',result))
        return result


def frog_request(store, path):
    route, _, query = path.partition('?')
    route = route.lower()
    if route == '/frog.htm':
        text = parse_qs(query, max_num_fields=8).get('q',[''])[0]
        if not text.strip():
            return FROG_START
        target = frog_query(text)
    elif route == '/about.htm':
        target = '/about'
    elif route == '/retro.htm':
        target = frog_query('https://youtube.com/ActionRetro')
    elif route == '/mac84.htm':
        target = frog_query('https://www.youtube.com/mac84')
    elif route == '/philips.htm':
        target = frog_query('Philips CD-i')
    else:
        action, target = store.get(route[2:10])
        if action == 'page':
            return target
    mode = {'/read':'reader', '/about':'about', '/':'search'}.get(target.partition('?')[0], 'page')
    dial.event('FrogFind',mode)
    kind, body = fetch('frogfind.com','https',target)
    if kind != 'text/html':
        raise WebError('Expected HTML from FrogFind')
    page = FrogPage(store)
    page.feed(body.decode('utf-8','replace'))
    page.close()
    result = page.render()
    dial.event('FrogFind response',len(page.links),'links',len(page.pages),'pages')
    return result


class Web(http.server.BaseHTTPRequestHandler):
    timeout = 40
    protocol_version = 'HTTP/1.0'

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header('Pragma', 'no-cache')
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        dial.event('HTTP error', code)
        super().send_error(code, message, explain)

    def do_GET(self):
        dial.event("HTTP GET received")
        try:
            original = socket.inet_ntoa(self.connection.getsockopt(socket.SOL_IP, 80, 16)[4:8])
        except OSError:
            original = PI
        sites = self.server.cfg['sites']
        host = next((h for h in sites if self.server.names[h] == original), None)
        route = self.path.partition('?')[0].lower()
        if original in (PI, OLD) and route == '/news.htm':
            kind, body = 'text/html', news.picker(self.path, self.server.news)
        elif original in (PI, OLD) and route == '/frog.gif':
            try:
                kind, body = 'image/gif', frog_logo(self.server.frog)
                dial.event('FrogFind logo', len(body), 'bytes')
            except WEB_ERRORS as err:
                dial.event('Logo unavailable', web_reason(err))
                self.send_error(404)
                return
        elif original in (PI, OLD) and re.fullmatch(r'/(frog|philips|about|retro|mac84|f[0-9a-f]{8})[.]htm',route):
            try:
                kind, body = 'text/html', frog_request(self.server.frog, self.path)
            except WEB_ERRORS as err:
                reason = web_reason(err)
                dial.event('FrogFind failed',reason)
                self.send_error(502,reason)
                return
        elif original in (PI, OLD) and re.fullmatch(r'/live[0-9]{0,6}(?:[.]htm)?', route) and 'example.org' in sites:
            try:
                kind, body = 'text/html', live_example(self.server)
            except WEB_ERRORS as err:
                reason = web_reason(err)
                dial.event('Live example failed', reason)
                self.send_error(502, reason)
                return
        elif original in (PI, OLD) and re.fullmatch(r'/raw[0-9]{6}[.]htm', route):
            ticket, body = getattr(self.server, 'last_example', (None, None))
            if ticket != route[4:10]:
                self.send_error(404, 'Open the live test again')
                return
            dial.event('Original example', ticket)
            kind = 'text/html'
        elif original in (PI, OLD):
            dial.event('FrogFind homepage')
            kind, body = 'text/html', FROG_START
        elif host and self.path.startswith('/') and not self.path.startswith('//'):
            dial.event('GET', host)
            try:
                kind, body = fetch(host, sites[host], self.path)
            except WEB_ERRORS as err:
                reason = web_reason(err)
                dial.event('Fetch failed', host, reason)
                self.send_error(502, reason)
                return
        else:
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        dial.event("HTTP 200 written", len(body), "bytes")


class Private:
    allow_reuse_address = True
    daemon_threads = True

    def server_bind(self):
        if getattr(self, 'freebind', False):
            # Linux IP_FREEBIND. pppd assigns the local address after IPCP.
            self.socket.setsockopt(socket.IPPROTO_IP, getattr(socket, 'IP_FREEBIND', 15), 1)
        super().server_bind()

    def verify_request(self, request, addr):
        return addr[0] == '10.77.0.2'


class TCP(Private, socketserver.ThreadingTCPServer):
    pass


class UDP(Private, socketserver.UDPServer):
    pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('config')
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--check-web', metavar='SITE', help='Fetch a configured site without opening the modem')
    args = parser.parse_args()
    with open(args.config,'rb') as f:
        cfg = tomllib.load(f)
    try:
        news_settings = news.Settings.from_config(cfg)
    except ValueError as err:
        parser.error(str(err))
    if args.check_web:
        if args.check_web not in cfg['sites']:
            parser.error('Choose a hostname from [sites]')
        raise SystemExit(check_web(args.check_web, cfg['sites'][args.check_web]))
    if args.probe:
        return dial.call(cfg, True)
    if cfg['local']['password'] in ('','CHANGE_ME') or not cfg['local']['user']:
        parser.error('Set local user and password')
    with contextlib.ExitStack() as stack:
        for cls, port, handler in [(UDP,1053,DNS),(TCP,8110,Mail),(TCP,8119,news.News),(TCP,8080,Web)]:
            srv = stack.enter_context(cls((PI,port),handler,bind_and_activate=False))
            srv.news = news_settings
            srv.freebind = args.serve
            srv.server_bind()
            srv.server_activate()
            srv.cfg, srv.names = cfg, addresses(cfg)
            if handler is Web:
                srv.frog = FrogStore()
            threading.Thread(target=srv.serve_forever,daemon=True).start()
        if args.serve:
            pipe = sys.stdout
            sys.stdout = sys.stderr
            print('ready', file=pipe, flush=True)
            threading.Event().wait()
        else:
            dial.call(cfg)


if __name__ == '__main__':
    main()
