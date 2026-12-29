"""Private CD-i gateway for Python 3.11+ on Linux."""
import argparse
import contextlib
import re
import secrets
import socket
import socketserver
import struct
import threading
import tomllib

import dial
import league
import mail
import news
import ramraid
import web

PI = '10.77.0.1'


class Addresses:
    """One call's DNS names and original HTTP destinations."""
    MAX_READER_SITES = 2048

    def __init__(self, cfg):
        self.names = dict.fromkeys(('cdi.test', 'www.cd-online.co.uk', 'ns.pipex.net',
                                    'mailhost.cd-online.co.uk', 'news.cd-online.co.uk'), PI)
        self.hosts = {}
        for n, (host, scheme) in enumerate(cfg['sites'].items(), 1):
            if host in self.names or n > 254 or scheme not in ('http', 'https'):
                raise ValueError('Invalid site entry')
            ip = f'198.18.1.{n}'
            self.names[host] = ip
            self.hosts[ip] = host
        self.fixed = frozenset(self.names)
        self.lock = threading.Lock()
        self.start = secrets.randbelow(256 * 254)
        self.count = 0

    def reader_site(self, host):
        return host not in self.fixed and reader_hostname(host)

    def resolve(self, host):
        with self.lock:
            if host in self.names:
                return self.names[host]
            if self.count >= self.MAX_READER_SITES or not reader_hostname(host):
                return None
            # Never reuse an address within a call. Vary the starting point
            # between calls to reduce collisions with stale player DNS entries.
            subnet, offset = divmod((self.start + self.count) % (256 * 254), 254)
            ip = f'198.19.{subnet}.{offset + 1}'
            self.count += 1
            self.hosts[ip] = host
            self.names[host] = ip
            return ip

    def destination(self, ip):
        with self.lock:
            return self.hosts.get(ip)


def reader_hostname(host):
    labels = host.split('.')
    return (len(host) <= 253 and len(labels) >= 2
            and not host.endswith(('.local', '.localhost', '.lan', '.home', '.internal',
                                   '.test', '.invalid', '.example', '.arpa', '.onion'))
            and re.fullmatch(r'[a-z]{2,63}|xn--[a-z0-9-]+', labels[-1])
            and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                    for label in labels))


def answer(query, names):
    if len(query) < 17 or query[2] & 248 or query[4:6] != b'\0\1':
        return
    i, labels = 12, []
    while i < len(query) and query[i]:
        size = query[i]
        if size > 63 or i + size >= len(query):
            return
        label = query[i+1:i+1+size]
        if b'.' in label:
            return
        labels.append(label)
        i += size + 1
    if i > 266 or i+5 > len(query):
        return
    host = b'.'.join(labels).lower().decode('ascii', 'replace')
    ip = names.resolve(host)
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


class Private:
    allow_reuse_address = True
    daemon_threads = True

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
    parser.add_argument('--check-smtp', action='store_true', help='Test SMTP login without sending mail')
    parser.add_argument('--check-web', metavar='SITE', help='Fetch a configured site without opening the modem')
    args = parser.parse_args()
    with open(args.config,'rb') as f:
        cfg = tomllib.load(f)
    if args.check_smtp:
        raise SystemExit(mail.check_smtp(cfg['mail']))
    try:
        news_settings = news.Settings.from_config(cfg)
    except ValueError as err:
        parser.error(str(err))
    if args.check_web:
        if args.check_web not in cfg['sites']:
            parser.error('Choose a hostname from [sites]')
        raise SystemExit(web.check_web(args.check_web, cfg['sites'][args.check_web]))
    if args.probe:
        return dial.call(cfg, True)
    with contextlib.ExitStack() as stack:
        listeners = [(UDP, 1053, DNS), (TCP, 8110, mail.Mail),
                     (TCP, 8119, news.News), (TCP, 8080, web.Web)]
        assets = None
        if ramraid.ASSETS.is_dir():
            try:
                assets = ramraid.load()
            except (OSError, ValueError) as err:
                dial.event('RAM RAID assets unavailable', err)
            else:
                listeners.append((UDP, 6666, ramraid.Game))
        if cfg['mail'].get('smtp_host'):
            if not mail.smtp_configured(cfg['mail']):
                parser.error('Check mail.smtp_host, mail.user (full email address) and mail.password')
            listeners.append((TCP, 8025, mail.SMTP))
        names = Addresses(cfg)
        maps = ramraid.layouts() if assets else {}
        victory = assets is not None and (ramraid.ASSETS / 'victory.map').exists()
        session = league.Session(layouts=maps, victory=victory, edits=league.EDITS)
        game_server = None
        if maps:
            dial.event('RAM RAID league layouts ready', len(maps))
        for cls, port, handler in listeners:
            srv = stack.enter_context(cls((PI, port), handler))
            srv.news = news_settings
            srv.cfg, srv.names = cfg, names
            if handler is ramraid.Game:
                game_server = srv
                srv.assets = assets
                dial.event('RAM RAID map 0100 ready', len(assets['map 0100']) // ramraid.BLOCK, 'fragments')
            if handler is web.Web:
                srv.league = session
                srv.game_ready = assets is not None
                srv.victory = victory
                srv.frog = web.FrogStore(names.reader_site)
            threading.Thread(target=srv.serve_forever,daemon=True).start()

        def select_challenge(ticket):
            if game_server is None:
                raise ValueError('RAM RAID server unavailable')
            return session.start(ticket, game_server)

        dial.call(cfg, on_login=session.identify, on_challenge=select_challenge)


if __name__ == '__main__':
    main()
