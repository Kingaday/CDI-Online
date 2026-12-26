"""Private CD-i gateway for Python 3.11+ on Linux."""
import argparse
import contextlib
import socket
import socketserver
import struct
import threading
import tomllib

import dial
import mail
import news
import web

PI = '10.77.0.1'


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
    if cfg['local']['password'] in ('','CHANGE_ME') or not cfg['local']['user']:
        parser.error('Set local user and password')
    with contextlib.ExitStack() as stack:
        listeners = [(UDP, 1053, DNS), (TCP, 8110, mail.Mail),
                     (TCP, 8119, news.News), (TCP, 8080, web.Web)]
        if cfg['mail'].get('smtp_host'):
            if not mail.smtp_configured(cfg['mail']):
                parser.error('Check mail.smtp_host, mail.user (full email address) and mail.password')
            listeners.append((TCP, 8025, mail.SMTP))
        for cls, port, handler in listeners:
            srv = stack.enter_context(cls((PI, port), handler))
            srv.news = news_settings
            srv.cfg, srv.names = cfg, addresses(cfg)
            if handler is web.Web:
                srv.frog = web.FrogStore()
            threading.Thread(target=srv.serve_forever,daemon=True).start()
        dial.call(cfg)


if __name__ == '__main__':
    main()
