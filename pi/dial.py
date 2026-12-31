# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""One modem call. Run as the owner of the prepared cdi0 TUN device."""
import fcntl
import os
import secrets
import select
import struct
import sys
import time
from pathlib import Path

start = time.monotonic()


def event(*parts):
    print(f'[+{time.monotonic()-start:7.2f}s]', *parts, flush=True)


class PrivateRequestErrors:
    """Replace socketserver's client address and traceback with a safe diagnostic."""
    def handle_error(self, request, client_address):
        event(self.RequestHandlerClass.__name__, 'request failed', type(sys.exception()).__name__)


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


REDIAL = Path('/run/cdi-ramraid/next')


def arm_redial(ticket):
    # Publish both fields together, even if the modem drops immediately.
    tmp = REDIAL.with_suffix('.' + secrets.token_hex(6))
    tmp.write_text(f'{time.monotonic()} {ticket}', encoding='ascii')
    tmp.replace(REDIAL)
    event('RAM RAID next call armed for 180 seconds')


def take_redial():
    try:
        text = REDIAL.read_text(encoding='ascii')
        REDIAL.unlink()
        timestamp, _, ticket = text.partition(' ')
        if ticket and 0 <= time.monotonic() - float(timestamp) < 180:
            return ticket
        return False
    except (FileNotFoundError, ValueError):
        return False


def response(port, prompt, game=False):
    event('Awaiting', prompt, 'response')
    port.write(b'\r\n' + prompt.encode() + (b': ' if game else b':'))
    value = line(port, 15)
    if value == b'NO CARRIER':
        raise ConnectionError('Carrier lost during login')
    event(prompt, 'response received')
    return value


def login(port, cfg, game=False):
    # Pipex requires both prompts even on the isolated, trusted modem cable.
    if game:
        event('RAM RAID redial login')
    subscriber = response(port, 'login', game)
    response(port, 'Password', game)
    if game or cfg['modem']['protocol_prompt']:
        protocol = response(port, 'Protocol', game).lower()
        if protocol != b'slip':
            raise ValueError('Expected SLIP')
    if game:
        port.write(b'\r\naddress: 10.77.0.2\r\n')
        event('RAM RAID address sent')
    else:
        port.write(b'\r\n10.77.0.2 MTU is 1006\r\n')
    return subscriber


def udp_sum(ip, udp):
    data = ip[12:20] + b'\x00\x11' + udp[4:6] + udp + bytes(len(udp) % 2)
    return sum(word for word, in struct.iter_unpack('!H', data)) % 65535


class Download:
    """Track the owner used on this game call for the Issue 02 checksum fix."""
    def __init__(self, owner_name):
        self.owner_name = owner_name
        self.owner = b''

    def trace(self, ip, inbound):
        if len(ip) < 34 or ip[0] >> 4 != 4 or ip[9] != 17 or int.from_bytes(ip[6:8], 'big') & 0x3fff:
            return ip
        offset = (ip[0] & 15)*4
        udp = ip[offset:]
        if offset < 20 or len(udp) < 14:
            return ip
        address = ip[16:20] if inbound else ip[12:16]
        port = udp[2:4] if inbound else udp[:2]
        if address != bytes([194,130,212,35]) or port != struct.pack('!H', 6666):
            return ip
        if udp[9] == 0x81:
            return ip
        status = ''
        if inbound:
            if int.from_bytes(udp[4:6], 'big') != len(udp):
                status = 'bad UDP length'
            elif udp[6:8] == bytes(2):
                status = 'no UDP checksum'
            elif udp_sum(ip, udp) == 0:
                status = 'UDP checksum OK'
                if udp[9:12] == b'\x83\x00\x00' and udp[14:] == self.owner_name:
                    self.owner = udp[14:]
            else:
                status = 'bad UDP checksum'
                # Issue 02 at 0x43c48 counts 14 pseudo-header bytes instead
                # of 12. At 0x445c2 it rounds down to whole words. Verify
                # the exact leftover bytes before translating to standard UDP.
                n = len(udp) - 14
                extra = self.owner[n:n + 2 - n % 2]
                command = udp[9:12]
                index = int.from_bytes(udp[12:14], 'big')
                supported = ((command == b'\x83\x00\x00' and index < 2)
                             or (command == b'\x82\x00\x01' and index < 40))
                if (supported and ip[12:16] == bytes([10,77,0,2])
                        and udp[:2] == port and n and len(extra) == 2 - n % 2
                        and udp_sum(ip, udp + extra) == 0):
                    checksum = 65535 - udp_sum(ip, udp[:6] + bytes(2) + udp[8:])
                    ip = ip[:offset+6] + struct.pack('!H', checksum) + udp[8:]
                    status = 'corrected Issue 02 UDP checksum'
        event('RAM RAID SLIP', 'in' if inbound else 'out', udp[8:14].hex(), len(udp)-8, 'bytes', status)
        return ip


def bridge(port, tun, carrier, owner_name=None):
    download = Download(owner_name) if owner_name is not None else None

    def chunks():
        while not carrier or port.cd:
            ready, _, _ = select.select([tun, port], [], [], 1)
            if tun in ready:
                answer = os.read(tun, 2048)
                port.write(frame(answer))
                if download:
                    download.trace(answer, False)
            if port in ready:
                yield port.read(max(1, min(port.in_waiting, 4096)))
    first = True
    waiting_for_map = download is not None
    for ip in packets(chunks()):
        if len(ip) < 20 or ip[0] >> 4 != 4 or int.from_bytes(ip[2:4], 'big') != len(ip):
            continue
        if ip[12:16] != bytes([10,77,0,2]):
            event('Unexpected CD-i source IP')
            continue
        if first or waiting_for_map:
            proto = {1:'ICMP',6:'TCP',17:'UDP'}.get(ip[9],str(ip[9]))
            offset = (ip[0] & 15)*4
            dest_port = None
            if ip[9] in (6,17) and offset >= 20 and len(ip) >= offset+4:
                dest_port = int.from_bytes(ip[offset+2:offset+4], 'big')
            if first:
                event('First inbound SLIP IPv4 packet', proto, dest_port or '')
                first = False
            if (waiting_for_map and proto == 'UDP' and dest_port == 6666
                    and ip[16:20] == bytes([194,130,212,35]) and len(ip) >= offset+14):
                # Only the six header bytes, never the trailing subscriber name.
                event('RAM RAID UDP request header', ip[offset+8:offset+14].hex())
                waiting_for_map = False
        if download:
            ip = download.trace(ip, True)
        os.write(tun, ip)


def wait_for_call(port, m):
    if m['answer'] == 'tone':
        import tone
        tone.listen(port, m, expect)
        # Choose the profile after DTMF, before ATA. A failed negotiation
        # must not leave the next browser call armed for RAM RAID.
        game = take_redial()
        delay = m.get('answer_delay', 8)
        if game:
            delay = min(delay, 4)
            event('RAM RAID answer delay', delay, 'seconds')
        time.sleep(delay)
        return game
    if m['answer'] == 'ring':
        event('Waiting for RING')
        expect(port, b'RING', 86400)
    elif m['answer'] == 'manual':
        input('Press Enter during CD-i dialing to answer ')
    else:
        raise ValueError('Unknown answer mode')
    return take_redial()


def call(cfg, probe=False, on_login=None, on_challenge=None):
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
        ticket = wait_for_call(port, m)
        game = bool(ticket)
        try:
            event('Answering, awaiting CONNECT')
            port.write(b'ATA\r')
            expect(port, b'CONNECT', 90)
            event('Carrier connected')
            time.sleep(.8)
            with open('/dev/net/tun', 'r+b', buffering=0) as tun:
                fcntl.ioctl(tun, 0x400454ca, struct.pack('16sH22x', b'cdi0', 0x1001))
                owner_name = on_challenge(ticket) if game else None
                subscriber = login(port, cfg, game)
                if on_login and not game:
                    on_login(subscriber)
                del subscriber
                event('Dial-in prompts complete, switching to SLIP')
                bridge(port, tun.fileno(), m['carrier'], owner_name)
                event('Modem reports DCD low')
        except Exception as exc:
            event('Call stopped', type(exc).__name__)
            raise
        finally:
            event('Pi dropping DTR')
            port.dtr = False
            time.sleep(1)
