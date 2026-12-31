# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Private Issue 02 preview audio. Convert only locally supplied disc data."""
from array import array
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

from .disc import image, read


def decode_xa(groups, rate):
    """Mono 4-bit CD-i ADPCM. Each 128-byte group carries eight 28-sample units."""
    pcm = array('h')
    last = older = 0
    for pos in range(0, len(groups), 128):
        group = groups[pos:pos+128]
        for unit in range(8):
            param = group[4+unit]
            shift = param & 15
            a, b = ((0, 0), (60, 0), (115, -52), (98, -55))[param >> 4]
            for packed in group[16+unit//2::4]:
                nibble = (packed >> (4*(unit % 2))) & 15
                delta = (((nibble ^ 8) - 8) << 12) >> shift
                sample = delta + ((a*last + b*older + 32) >> 6)
                older, last = last, max(-32768, min(32767, sample))
                pcm.append(last)
    if sys.byteorder == 'big':
        pcm.byteswap()
    out = BytesIO()
    with wave.open(out, 'wb') as wav:
        wav.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        wav.writeframes(pcm.tobytes())
    return out.getvalue()


def effects(raw):
    pos = 40358
    sounds = []
    while raw[pos:pos+4] == b'SND\0':
        count, coding = struct.unpack_from('>HB', raw, pos+4)
        end = pos+8+128*count
        if coding not in (0, 4) or not count or end > len(raw):
            raise ValueError('Unexpected Issue 02 SND header')
        wav = decode_xa(raw[pos+8:end], 18900 if coding == 4 else 37800)
        sounds.append(b64encode(wav).decode('ascii'))
        pos = end
    if len(sounds) != 55 or raw[pos:pos+4] != b'EOF\0':
        raise ValueError('Incomplete Issue 02 effects bank')
    return json.dumps(sounds).encode()


def tracks(entry, channels):
    sector, size = entry
    packets = [bytearray() for _ in range(channels)]
    with image.open('rb') as disc:
        disc.seek(sector*2352)
        for _ in range(size//2048):
            block = disc.read(2352)
            if block[18] & 4:
                if block[24:28] != b'\0\0\1\xba' or block[17] >= channels:
                    raise ValueError('Unexpected MPEG audio sector')
                packets[block[17]].extend(block[24:2328])
    return packets


def extract_audio(rtfs, target, stage):
    stage(target/'effects.json', effects(read(*rtfs['level02.aud'])))
    if not shutil.which('ffmpeg') or b'libmp3lame' not in subprocess.check_output(
            ['ffmpeg', '-hide_banner', '-encoders']):
        print('Music conversion skipped. Install FFmpeg with libmp3lame and rerun extraction for music.')
        return
    for name, count, first in [('music.rtf', 5, 0), ('music2.rtf', 2, 5)]:
        for index, packets in enumerate(tracks(rtfs[name], count), first):
            path = target/f'track{index}.mp3'
            if path.exists() and path.stat().st_size:
                continue
            with tempfile.TemporaryDirectory(dir=target) as tmp:
                output = Path(tmp)/path.name
                subprocess.run(['ffmpeg', '-v', 'error', '-f', 'mpeg', '-i', 'pipe:0',
                                '-map', '0:a:0', '-c:a', 'libmp3lame', '-b:a', '160k',
                                str(output)], input=packets, check=True)
                output.replace(path)
    print('Staged seven Issue 02 audio streams.')
