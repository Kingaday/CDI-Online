# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Generate 8 kHz unsigned PCM for a voice-capable USB modem."""
from dial import event
import math
import time


def pcm(frequencies):
    if not frequencies or not all(isinstance(f, int) and 100 <= f <= 1000 for f in frequencies):
        raise ValueError('Specify dial tone frequencies in integer Hz')
    return bytes(round(128 + 50 * sum(math.sin(2*math.pi*f*i/8000)
                 for f in frequencies)/len(frequencies)) for i in range(8000))


class Digit:
    def __init__(self):
        self.escape = False

    def feed(self, data):
        for byte in data:
            if self.escape:
                self.escape = False
                if byte in b'0123456789*#':
                    return True
            else:
                self.escape = byte == 16
        return False


def listen(port, settings, expect):
    if port.baudrate < 115200:
        raise ValueError('Voice audio requires at least 115200 serial baud')
    wave = pcm(settings.get('tone_hz', [350,440]))
    for cmd in (b'AT+FCLASS=8', b'AT+VLS=1', b'AT+VSM=1,8000', b'AT+VTX'):
        port.write(cmd+b'\r')
        expect(port, b'CONNECT' if cmd == b'AT+VTX' else b'OK', 5)
    event('Sending dial tone, waiting for first DTMF digit')
    detect = Digit()
    offset = 0
    due = time.monotonic()
    try:
        while True:
            if port.in_waiting and detect.feed(port.read(port.in_waiting)):
                break
            port.write(wave[offset:offset+160])
            offset = (offset+160) % len(wave)
            due = max(due+.020, time.monotonic())
            time.sleep(max(0, due-time.monotonic()))
    finally:
        port.write(b'\x10\x03')
    event('Dialing detected, returning to data mode')
    expect(port,b'OK',5)
    for cmd in ('ATH0','AT+FCLASS=0',settings['init']):
        port.write(cmd.encode('ascii')+b'\r')
        expect(port,b'OK',5)
