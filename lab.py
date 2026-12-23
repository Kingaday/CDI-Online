"""Small offline CD-i test peer. Only use dummy account details."""
import argparse
import ipaddress
import socketserver
import struct
import threading
from contextlib import ExitStack

def dns_reply(data, address):
    if len(data) < 17:
        return
    ident, flags, count = struct.unpack_from('!HHH', data)
    if flags & 0xf800 or count != 1:
        return
    i = 12
    names = []
    while i < len(data) and data[i]:
        size = data[i]
        if size > 63 or i + size >= len(data):
            return
        names.append(data[i+1:i+1+size].lower())
        i += size + 1
    if i > 266 or len(data) < i + 5:
        return
    query = data[12:i+5]
    host = b'.'.join(names)
    if host not in (b'ns.pipex.net', b'mailhost.cd-online.co.uk',
                    b'news.cd-online.co.uk', b'www.cd-online.co.uk', b'cdi.test'):
        return
    answer = b''
    if query[-4:] == b'\x00\x01\x00\x01':
        answer = struct.pack('!HHHIH4s', 0xc00c, 1, 1, 30, 4, address.packed)
    print('DNS', host.decode(), flush=True)
    return struct.pack('!HHHHHH', ident, 0x8400 | (flags & 256), 1,
                       int(bool(answer)), 0, 0) + query + answer

class DNS(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        reply = dns_reply(data, self.server.address)
        if reply:
            sock.sendto(reply, self.client_address)

class Mail(socketserver.StreamRequestHandler):
    timeout = 30
    def handle(self):
        self.wfile.write(b'+OK CD-i test mailbox\r\n')
        for _ in range(12):
            line = self.rfile.readline(512)
            if not line:
                break
            verb = line.strip().partition(b' ')[0].upper()
            if verb not in (b'USER', b'PASS', b'STAT', b'LIST', b'QUIT'):
                self.wfile.write(b'-ERR unsupported\r\n')
                break
            print('POP3', verb.decode(), flush=True)
            self.wfile.write({b'STAT': b'+OK 0 0\r\n',
                              b'LIST': b'+OK 0 messages\r\n.\r\n'}.get(verb, b'+OK\r\n'))
            if verb == b'QUIT':
                break

class Web(socketserver.StreamRequestHandler):
    timeout = 15
    def handle(self):
        if not self.rfile.readline(2048).startswith(b'GET '):
            return
        for _ in range(32):
            if self.rfile.readline(2048) in (b'\r\n', b'\n', b''):
                break
        print('HTTP GET', flush=True)
        body = b'<html><body><h1>CD-i SLIP works</h1></body></html>\r\n'
        self.wfile.write(b'HTTP/1.0 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\n\r\n' % len(body) + body)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('server', type=ipaddress.IPv4Address)
    parser.add_argument('player', type=ipaddress.IPv4Address)
    parser.add_argument('services', nargs='+', choices=['dns','mail','web'])
    args = parser.parse_args()
    networks = [ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8')]
    if not all(any(ip in n for n in networks) for ip in (args.server,args.player)):
        parser.error('Use private lab addresses or loopback')
    class Peer:
        address = args.server
        allow_reuse_address = True
        def verify_request(self, request, client):
            return client[0] == str(args.player)
    class TCP(Peer, socketserver.ThreadingTCPServer):
        daemon_threads = True
    class UDP(Peer, socketserver.UDPServer):
        pass
    with ExitStack() as stack:
        for name in dict.fromkeys(args.services):
            kind, port, handler = {'dns':(UDP,53,DNS), 'mail':(TCP,110,Mail),
                                   'web':(TCP,80,Web)}[name]
            srv = stack.enter_context(kind((str(args.server),port),handler))
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            print(name, srv.server_address, 'only for', args.player, flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass

if __name__ == '__main__':
    main()
