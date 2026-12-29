"""HTTP gateway, direct site checks and FrogFind reader for the CD-i."""
import contextlib
import datetime
import gzip
import html
import http.client
import http.server
import io
import ipaddress
import re
import secrets
import socket
import ssl
import struct
import threading
from collections import OrderedDict
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit

import dial
import league
import news
import ramraid

OLD = '194.130.212.34'
LIMIT = 256 * 1024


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


# Issue 02 copies at most 158 bytes of a quoted href, including the scheme.
HREF_LIMIT = 158
LOCAL_ORIGIN = 'http://10.77.0.1'
FROG_HOME = 'http://10.77.0.1/frog.htm'
FROG_NAV = '<a href="' + FROG_HOME + '">FrogFind</a>'
FROG_START = b"""<html><title>FrogFind</title><body><center>
<img src="http://10.77.0.1/frog.gif" width="174" height="80" alt="FrogFind!">
<form method="GET" action="http://10.77.0.1/frog.htm">
Search or enter a public URL:<br>
<input type="text" name="q" size="24">
<input type="submit" value="Go"></form>
<p><a href="http://10.77.0.1/about.htm">About FrogFind</a><br>
<small>Built by <a href="http://10.77.0.1/retro.htm"><b>Action Retro</b></a> |
Logo by <a href="http://10.77.0.1/mac84.htm"><b>Mac84</b></a> |<br>
Powered by DuckDuckGo | v2.0</small></p></center></body></html>\r\n"""


# Issue 02 handles script1 inside cdi_app. Keep these links out of FrogFind.
# Practice arguments come from GAME.HTM, network example from cdi_app.
RAMRAID_HOME = b"""<html><title>RAM RAID</title><body><center>
<b>RAM RAID</b><br>CD-Online League<p><!--league-->
<a href="file:/cgi-bin/script1?0100000303502051aa029568ab0298440001030812345676">Practice Arena</a><br>
<a href="file:/cgi-bin/script1?0100020303502051aa029568ab0298440001030812345676">More Practice</a><p>
<a href="http://10.77.0.1/maze/launch.htm">Network Game Test</a><br><small>Unranked</small>
</center></body></html>\r\n"""

RAMRAID_LAUNCH = b"""<html><title>RAM RAID</title><body><center>
<b>RAM RAID - Maze 0100</b><p>
<a href="file:/cgi-bin/script1?%s">Start Network Game</a><br>
Start now. The game will redial.<br>Maze 0100 - Practice Arena.<p>
<a href="http://10.77.0.1/maze/cancel.htm">Cancel test</a>
</center></body></html>\r\n"""

RAMRAID_ERROR = b"""<html><title>RAM RAID</title><body><center>
<b>RAM RAID</b><p>The network game could not connect.<br>
Check the Pi game journal.<p>
<a href="http://10.77.0.1/ram.htm">Back to RAM RAID</a>
</center></body></html>\r\n"""


def ramraid_report(route, query, session=None):
    # cdi_maze 0xf22..0x10da. The last check covers only the first 31 bytes.
    rating = None
    if route == '/cgi-bin/gamend.pl' and re.fullmatch(
            r'[0-9]{6}4[0-9][a-zA-Z0-9]{5}27[0-9][a-zA-Z0-9]{5}31[0-9]9[0-9]{11}', query):
        check = 0
        for i, char in enumerate(query[:31]):
            if i in (7, 15, 23) and int(char) != check % 10:
                break
            check ^= ord(char)
        else:
            if int(query[35]) == check % 10:
                rating = query[25:28]
    dial.event('RAM RAID report', route, 'query length', len(query),
               'rating found' if rating else 'no recognised rating')
    if rating and session is not None and query[8] == 'r':
        return session.report(query)
    message = 'Power rating ' + rating if rating else 'No recognised power rating.'
    if rating and (query[8:13], query[16:21], query[28:35]) == ('aa001', 'aa002', '0000500'):
        message += '<br>Player aa001 / Owner aa002<br>InitPower 0000500'
        dial.event('RAM RAID power test report fields matched')
    return (f'<html><title>RAM RAID Report</title><body><center>'
            f'<b>RAM RAID Report</b><p>{message}<br>Local test only. No score saved.<p>'
            '<a href="http://10.77.0.1/ram.htm">Back to RAM RAID</a>'
            '</center></body></html>\r\n').encode('ascii')


def frog_logo(store):
    if store.logo is None:
        kind, data = fetch('frogfind.com', 'https', '/img/frogfind.gif')
        if (kind != 'image/gif' or data[:6] not in (b'GIF87a', b'GIF89a')
                or len(data) < 13 or struct.unpack('<HH', data[6:10]) != (174, 80)):
            raise WebError('Unexpected FrogFind logo format')
        store.logo = data
    return store.logo


class FrogStore:
    def __init__(self, reader_site):
        self.reader_site = reader_site
        self.logo = None
        self.items = OrderedDict()
        self.lock = threading.Lock()

    def _remember(self, key, obj):
        self.items[key] = obj
        self.items.move_to_end(key)
        if len(self.items) > 2048:
            self.items.popitem(last=False)

    def add(self, obj):
        with self.lock:
            key = secrets.token_hex(4)
            self._remember(key, obj)
        return LOCAL_ORIGIN + '/f' + key + '.htm'

    def reader_target(self, url):
        # The player speaks HTTP even when FrogFind needs HTTPS or a signed URL.
        with self.lock:
            if url in self.items:
                self.items.move_to_end(url)
                return self.items[url]
        return frog_query(url)

    def href(self, target, current):
        url = reader_url(target, self.reader_site)
        if url and len(url) > HREF_LIMIT:
            return self.add(('fetch', target))
        if url and url != current:
            with self.lock:
                # A single HTTP spelling cannot identify two different targets.
                if self.items.get(url, target) == target:
                    self._remember(url, target)
                    return url

        # Keep search paging and same-page Continue actions distinct. Retain
        # the complete FrogFind query so further parameters survive a click.
        path = target if target.startswith('/read?') else '/search' + target[1:]
        action = LOCAL_ORIGIN + path
        if len(action) <= HREF_LIMIT:
            return action
        return self.add(('fetch', target))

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


def reader_url(target, reader_site):
    """Return a player-facing HTTP URL for an ordinary public reader link."""
    if not target.startswith('/read?'):
        return None
    try:
        values = parse_qs(target[6:], max_num_fields=32, errors='strict').get('a', [])
        if len(values) != 1 or any(ord(c) < 32 for c in values[0]):
            return None
        dest = urlsplit(values[0])
        host = dest.hostname
        if (dest.scheme not in ('http', 'https') or not host or dest.netloc.lower() != host
                or not reader_site(host) or dest.path.startswith('//') or dest.fragment):
            return None
    except ValueError:
        return None
    # Quote before measuring. Preserve escapes that belong to the destination.
    path = quote(dest.path or '/', safe="/%:@!$&'()*+,;=-._~")
    query = '?' + quote(dest.query, safe="/%?:@!$&'()*+,;=-._~") if dest.query else ''
    return 'http://' + host + path + query


class FrogPage(HTMLParser):
    """Render a small text-and-links subset, with bounded local pages."""
    def __init__(self, store, current=None):
        super().__init__()
        self.current = current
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
                    self.links[self.link] = self.store.href(self.link, self.current)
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
    elif route in ('/read', '/search'):
        target = frog_link(('/read?' if route == '/read' else '/?') + query)
        if not target:
            raise WebError('Invalid FrogFind link')
    elif route == '/about.htm':
        target = '/about'
    elif route == '/retro.htm':
        target = frog_query('https://youtube.com/ActionRetro')
    elif route == '/mac84.htm':
        target = frog_query('https://www.youtube.com/mac84')
    else:
        action, target = store.get(route[2:10])
        if action == 'page':
            return target
    return frog_page(store, target)


def frog_page(store, target, current=None):
    mode = {'/read':'reader', '/about':'about', '/':'search'}.get(target.partition('?')[0], 'page')
    dial.event('FrogFind',mode)
    kind, body = fetch('frogfind.com','https',target)
    if kind != 'text/html':
        raise WebError('Expected HTML from FrogFind')
    page = FrogPage(store, current)
    page.feed(body.decode('utf-8','replace'))
    page.close()
    result = page.render()
    shortened = sum(url.startswith(LOCAL_ORIGIN + '/f') for url in page.links.values())
    dial.event('FrogFind response', len(page.links), 'links', shortened, 'shortened',
               len(page.pages), 'pages')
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
        local_ip = self.server.server_address[0]
        try:
            original = socket.inet_ntoa(self.connection.getsockopt(socket.SOL_IP, 80, 16)[4:8])
        except OSError:
            original = local_ip
        local = original in (local_ip, OLD)
        sites = self.server.cfg['sites']
        host = None if local else self.server.names.destination(original)
        route = self.path.partition('?')[0].lower()
        if local and route == '/maze/launch.htm':
            try:
                dial.arm_redial()
            except OSError:
                dial.event('RAM RAID could not arm redial. Check /run/cdi-ramraid')
                self.send_error(503)
                return
            experiment = self.server.game_ready and self.server.victory
            arg = ramraid.POWER_TEST if experiment else ramraid.ORIGINAL_LAUNCH
            kind, body = 'text/html', RAMRAID_LAUNCH % arg
            if not self.server.game_ready:
                body = body.replace(b'Maze 0100 - Practice Arena.', b'Redial test only. Map data unavailable.')
            elif experiment:
                body = body.replace(b'Practice Arena.', b'Victory Lane.<br>Power test 05 / 0000500')
                dial.event('RAM RAID Victory Lane power test 05 / 0000500')
        elif local and route in ('/cgi-bin/gamend.pl', '/cgi-bin/maze/endgame.pl'):
            kind, body = 'text/html', ramraid_report(route, self.path.partition('?')[2], self.server.league)
        elif local and (route in ('/maze/homepage', '/maze/homepage.html', '/ram.htm', '/maze/cancel.htm')
                        or route in league.ROUTES or route.startswith('/maze/join/')):
            if route == '/maze/cancel.htm':
                dial.take_redial()
                dial.event('RAM RAID redial cancelled')
            home = RAMRAID_HOME
            if self.server.victory:
                home = home.replace(b'Network Game Test', b'Victory Lane Test')
            kind = 'text/html'
            body = self.server.league.render(route, self.path.partition('?')[2], home)
            dial.event('RAM RAID registration request' if route.startswith('/maze/join/')
                       else 'RAM RAID homepage ' + route)
        elif local and route == '/maze/neterr.html':
            dial.event('RAM RAID network error page')
            kind, body = 'text/html', RAMRAID_ERROR
        elif local and route == '/news.htm':
            kind, body = 'text/html', news.picker(self.path, self.server.news)
        elif local and route == '/frog.gif':
            try:
                kind, body = 'image/gif', frog_logo(self.server.frog)
                dial.event('FrogFind logo', len(body), 'bytes')
            except WEB_ERRORS as err:
                dial.event('Logo unavailable', web_reason(err))
                self.send_error(404)
                return
        elif local and (route in ('/read', '/search') or
                        re.fullmatch(r'/(frog|about|retro|mac84|f[0-9a-f]{8})[.]htm', route)):
            try:
                kind, body = 'text/html', frog_request(self.server.frog, self.path)
            except WEB_ERRORS as err:
                reason = web_reason(err)
                dial.event('FrogFind failed',reason)
                self.send_error(502,reason)
                return
        elif local:
            dial.event('FrogFind homepage')
            kind, body = 'text/html', FROG_START
        elif host and self.path.startswith('/') and not self.path.startswith('//'):
            try:
                if host in sites:
                    dial.event('GET', host)
                    kind, body = fetch(host, sites[host], self.path)
                else:
                    dial.event('Goto via FrogFind')
                    url = f'http://{host}{self.path}'
                    target = self.server.frog.reader_target(url)
                    kind, body = 'text/html', frog_page(self.server.frog, target, url)
            except WEB_ERRORS as err:
                reason = web_reason(err)
                dial.event('Fetch failed', reason)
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
