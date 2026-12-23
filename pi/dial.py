"""One modem call. Run as the owner of the prepared cdi0 TUN device."""
import fcntl
import hmac
import os
import select
import struct
import time

start = time.monotonic()


def event(*parts):
    print(f'[+{time.monotonic()-start:7.2f}s]', *parts, flush=True)


END = b'\xc0'
ESC = b'\xdb'


def frame(packet):
    return END + packet.replace(ESC, ESC+b'\xdd').replace(END, ESC+b'\xdc') + END


def packets(chunks):
    buf = bytearray()
    escaped = bad = False
    for chunk in chunks:
        for b in chunk:
            if b == 192:
                if buf and not bad and not escaped:
                    yield bytes(buf)
                buf.clear()
                escaped = bad = False
            elif bad or len(buf) >= 1500:
                bad = True
            elif escaped:
                if b not in (220, 221):
                    bad = True
                buf.append(192 if b == 220 else 219)
                escaped = False
            elif b == 219:
                escaped = True
            else:
                buf.append(b)


def line(port, seconds):
    end = time.monotonic() + seconds
    data = bytearray()
    while time.monotonic() < end and len(data) < 256:
        b = port.read(1)
        if b in (b'\r', b'\n'):
            if data:
                return bytes(data)
        else:
            data.extend(b)
    raise TimeoutError('No complete line from modem or player')


def expect(port, token, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        reply = line(port, end-time.monotonic())
        if reply.split(b' ', 1)[0] == token:
            return
        if reply in (b'NO CARRIER', b'ERROR', b'BUSY', b'NO ANSWER'):
            raise ConnectionError(reply.decode())
    raise TimeoutError('Missing modem response')


def matches(received, user):
    return any(hmac.compare_digest(received, (p+user).encode('ascii'))
               for p in ('', 'cdo', 'S'))


def response(port, prompt):
    event('Awaiting', prompt, 'response')
    port.write(b'\r\n' + prompt.encode() + b':')
    value = line(port, 15)
    if value == b'NO CARRIER':
        raise ConnectionError('Carrier lost during login')
    event(prompt, 'response received')
    return value


def login(port, cfg, ppp=False):
    account = cfg['local']
    user = response(port, 'login')
    password = response(port, 'Password')
    accepted = matches(user, account['user'])
    if ppp:
        expected = 'h' + account['user'] + '@cd-online.nl'
        accepted = hmac.compare_digest(user, expected.encode('ascii'))
    secret = account['password'].encode('ascii')
    password_ok = hmac.compare_digest(password, secret)
    if not accepted or not password_ok:
        # Keep these diagnostics on the Pi. Never print serial data or credentials.
        event('Login check | subscriber ID', 'OK' if accepted else 'MISMATCH',
              '| password', 'OK' if password_ok else 'MISMATCH')
        if not accepted:
            if user.startswith(b'h') and user.endswith(b'@cd-online.nl'):
                event('Dutch login format detected. Verify the selected provider.')
            elif user.startswith(b'cdo'):
                event('Pipex prefix detected. Check the subscriber ID on both devices.')
            elif hmac.compare_digest(user, b's'+account['user'].encode('ascii')):
                event('Unexpected lowercase protocol prefix on subscriber ID')
            else:
                event('Unexpected subscriber ID or provider format')
        if not password_ok and hmac.compare_digest(password, user):
            event('The second response repeated the first. Check prompt timing.')
        if any(c < 32 or c > 126 for c in user + password):
            event('Non-printable bytes in login exchange')
        if user.strip() != user or password.strip() != password:
            event('Leading or trailing whitespace in login exchange')
        raise PermissionError('Local dial-in login failed')
    if ppp:
        # State 5 accepts the 'abled' terminal marker. Avoid 'Start PPP',
        # which asks the CD-i to transmit another protocol-selection string.
        port.write(b'\r\nPPP enabled\r\n')
        return
    if cfg['modem']['protocol_prompt']:
        protocol = response(port, 'Protocol').lower()
        if protocol == b'ppp':
            event('Player requested PPP on the SLIP service')
        if protocol != b'slip':
            raise ValueError('Expected SLIP')
    port.write(b'\r\n10.77.0.2 MTU is 1006\r\n')


def bridge(port, tun, carrier):
    def chunks():
        while not carrier or port.cd:
            ready, _, _ = select.select([tun, port], [], [], 1)
            if tun in ready:
                port.write(frame(os.read(tun, 2048)))
            if port in ready:
                yield port.read(max(1, min(port.in_waiting, 4096)))
    first = True
    for ip in packets(chunks()):
        if len(ip) < 20 or ip[0] >> 4 != 4 or int.from_bytes(ip[2:4], 'big') != len(ip):
            continue
        if ip[12:16] != bytes([10,77,0,2]):
            event('Unexpected CD-i source IP', '.'.join(map(str, ip[12:16])))
            continue
        if first:
            proto = {1:'ICMP',6:'TCP',17:'UDP'}.get(ip[9],str(ip[9]))
            offset = (ip[0] & 15)*4
            dest = '.'.join(map(str,ip[16:20]))
            if ip[9] in (6,17) and len(ip) >= offset+4:
                dest += ':' + str(int.from_bytes(ip[offset+2:offset+4], 'big'))
            event('First inbound SLIP IPv4 packet', proto, dest)
            first = False
        os.write(tun, ip)


def call(cfg, probe=False, handoff=None):
    import serial
    m = cfg['modem']
    with serial.Serial(m['device'], m['baud'], timeout=.25, write_timeout=20,
                       exclusive=True) as port:
        time.sleep(1)
        port.reset_input_buffer()
        for cmd in ('ATZ', m['init']):
            port.write(cmd.encode('ascii') + b'\r')
            expect(port, b'OK', 5)
        event('Modem ready')
        if probe:
            return
        if m['answer'] == 'tone':
            import tone
            tone.listen(port, m, expect)
        elif m['answer'] == 'ring':
            event('Waiting for RING')
            expect(port, b'RING', 86400)
        elif m['answer'] == 'manual':
            input('Press Enter during CD-i dialing to answer ')
        else:
            raise ValueError('Unknown answer mode')
        try:
            event('Answering, awaiting CONNECT')
            port.write(b'ATA\r')
            expect(port, b'CONNECT', 90)
            event('Carrier connected')
            time.sleep(.8)
            if handoff is not None:
                login(port, cfg, ppp=True)
                return handoff(port, cfg)
            with open('/dev/net/tun', 'r+b', buffering=0) as tun:
                fcntl.ioctl(tun, 0x400454ca, struct.pack('16sH22x', b'cdi0', 0x1001))
                login(port, cfg)
                event('Local login accepted, switching to SLIP')
                bridge(port, tun.fileno(), m['carrier'])
                event('Modem reports DCD low')
        except Exception as exc:
            event('Call stopped', type(exc).__name__)
            raise
        finally:
            event('Pi dropping DTR')
            port.dtr = False
            time.sleep(1)
