"""Issue 02 client decoding, request replay and server tests."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import gateway
import ramraid as rr


def decode_map(stream):
    # Independent byte-by-byte transcription of the loop at 0x429a2.
    data = io.BytesIO(stream)
    output = bytearray()
    while data.tell() < len(stream):
        op = data.read(1)[0]
        if op == 0:
            length = data.read(1)[0]
            output.extend([data.read(1)[0]] * length)
        elif op == 1:
            output.extend(bytes(data.read(1)[0]))
        else:
            output.append(op)
    return bytes(output)


class RAMRaidTest(unittest.TestCase):
    def test_fragment_retry_burst(self):
        peer = ('10.77.0.2', 6666)
        server = Mock(assets={'map 0100': b'A' * (49*512)})
        sock = Mock()
        requests = [rr.HEADER.pack(seq, rr.MAP, 100, i)
                    for seq, i in enumerate([19, 19, 19, 20, 20])]
        sock.recvfrom.side_effect = [(packet, peer) for packet in requests[2:4]]
        with patch('ramraid.select.select', side_effect=[([sock], [], []),
                                                       ([sock], [], []), ([], [], [])]):
            for packet in requests:
                rr.Game((packet, sock), peer, server)
        sent = [rr.HEADER.unpack_from(call.args[0]) for call in sock.sendto.call_args_list]
        self.assertEqual(sent, [(0, rr.MAP, 49, 19), (3, rr.MAP, 49, 20),
                                (4, rr.MAP, 49, 20)])

    def test_runs_and_fragment_padding(self):
        for start in [b'', b'\x01', bytes(range(256))*2,
                      b'\x00'*256 + b'\x01'*511 + b'\xdb\xc0',
                      b'\x02\x03'*255, b'\x02\x03'*256]:
            raw = start.ljust(51200, b'\0')
            stream = rr.encode_map(raw)
            self.assertEqual(len(stream)%512, 0)
            self.assertEqual(decode_map(stream), raw)
        with self.assertRaises(ValueError):
            rr.encode_map(bytes(range(256))*200)
        with self.assertRaises(ValueError):
            rr.encode_map(bytes(51199))

    def test_replay_and_bounds(self):
        assets = {'map 0100': b'A'*512+b'B'*512}
        with patch('sys.stdout',new_callable=io.StringIO) as log:
            sock = Mock()
            server = Mock(assets=assets)
            peer = ('10.77.0.2',6666)
            for request, expected, body in [('008100640000','008100020000',b'A'),
                                            ('018100640001','018100020001',b'B'),
                                            ('028100640000','028100020000',b'A')]:
                packet = bytes.fromhex(request)+b'private-name'
                rr.Game((packet,sock),peer,server)
                sock.sendto.assert_called_with(bytes.fromhex(expected)+body*512,peer)
            for request in [b'',bytes(5),bytes.fromhex('008100640002'),
                            bytes.fromhex('008100650000'),bytes.fromhex('008000000000'),
                            bytes.fromhex('008200020000'),bytes.fromhex('008300010000')]:
                rr.Game((request,sock),peer,server)
            self.assertEqual(sock.sendto.call_count,3)
        self.assertNotIn('private-name',log.getvalue())
        self.assertTrue(gateway.Private().verify_request(None,peer))
        self.assertFalse(gateway.Private().verify_request(None,('10.0.9.3',6666)))

    def test_unrecognised_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'level000.map').write_bytes(bytes(51200))
            with self.assertRaisesRegex(ValueError,'level000.map'):
                rr.load(root)

    @unittest.skipUnless(rr.ASSETS.is_dir(),'requires private Issue 02 files')
    def test_issue02_download(self):
        assets = rr.load()
        victory = (rr.ASSETS/'victory.map').exists()
        for cmd, resource, name, count, filename in [
                (0x81,100,b'cdo12345',7 if victory else 49,'victory.map' if victory else 'level000.map'),
                (0x83,0,b'cdoab029',2,'paulc.fce'),
                (0x83,0,b'cdoaa002',2,'paulc.fce'),
                (0x83,0,b'cdoaa001',2,'chris.fce'),
                (0x83,0,b'cdo12345',2,'chris.fce'),
                (0x82,1,b'cdo12345',40,'level02.cai')]:
            blocks = []
            for index in range(count):
                packet = rr.HEADER.pack(index,cmd,resource,index)+name
                payload = rr.reply(packet,assets)[3]
                self.assertEqual(len(payload),518)
                self.assertEqual(rr.HEADER.unpack_from(payload),(index,cmd,count,index))
                blocks.append(payload[6:])
            data = b''.join(blocks)
            original = (rr.ASSETS/filename).read_bytes()
            if cmd == 0x81:
                self.assertLessEqual(len(data),32768)
                self.assertEqual(decode_map(data),original)
            elif cmd == rr.SBL and victory:
                expected = original.ljust(count*512, b'\0')
                self.assertEqual([(i, a, b) for i, (a, b) in enumerate(zip(expected, data))
                                  if a != b], [(0x1fab, 8, 0)])
                self.assertEqual(data[0x1faa:0x1fae], bytes.fromhex('70004e90'))
                self.assertEqual((rr.ASSETS/filename).read_bytes(), original)
            else:
                self.assertEqual(data,original.ljust(count*512,b'\0'))
