# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

import io
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
import socket
import tomllib
import dial
import gateway as g


class TestGateway(unittest.TestCase):
    def setUp(self):
        with open('example.toml','rb') as f:
            self.cfg = tomllib.load(f)

    def test_unhandled_request_errors_are_private(self):
        import editor_server
        for cls in (g.TCP, g.UDP, editor_server.EditorServer):
            with self.subTest(server=cls), patch('sys.stdout', new_callable=io.StringIO) as log, \
                    patch('sys.stderr', new_callable=io.StringIO) as errors:
                server = Mock(RequestHandlerClass=editor_server.Handler)
                try:
                    raise ValueError('private request')
                except ValueError:
                    cls.handle_error(server, None, ('192.168.1.50', 8000))
                self.assertEqual(errors.getvalue(), '')
                self.assertIn('request failed ValueError', log.getvalue())
                self.assertNotIn('private request', log.getvalue())
                self.assertNotIn('192.168', log.getvalue())

    def test_preflight(self):
        from preflight import checks
        self.assertFalse(list(checks(self.cfg,[{'dev':'eth0','gateway':'192.168.1.1'}])))
        self.assertTrue(list(checks(self.cfg,[{'dev':'eth0'}])))
        self.cfg['modem']['baud'] = 9600
        self.assertTrue(list(checks(self.cfg,[])))

    def test_voice(self):
        import tone
        wave = tone.pcm([350,440])
        self.assertEqual(len(wave),8000)
        self.assertNotIn(16,wave)
        d = tone.Digit()
        self.assertFalse(d.feed(b'5\x10b\x10'))
        self.assertTrue(d.feed(b'5'))
        port = Mock(baudrate=115200, in_waiting=2)
        port.read.return_value = b'\x105'
        with patch('tone.time.sleep') as sleep:
            tone.listen(port,self.cfg['modem'],Mock())
        sleep.assert_not_called()
        port.write.assert_any_call(b'AT+FCLASS=0\r')

    def test_ramraid_answer_delay(self):
        settings = self.cfg['modem']
        with tempfile.TemporaryDirectory() as tmp, patch.object(dial, 'REDIAL', Path(tmp)/'next'), \
                patch('tone.listen') as listen, patch('dial.time.sleep') as sleep:
            # Arm during listen to verify the flag is checked after dialing.
            listen.side_effect = lambda *_: dial.arm_redial('raid')
            self.assertTrue(dial.wait_for_call(Mock(), settings))
            sleep.assert_called_once_with(4)
            listen.side_effect = None
            sleep.reset_mock()
            self.assertFalse(dial.wait_for_call(Mock(), settings))
            sleep.assert_called_once_with(8)
            dial.arm_redial('raid')
            sleep.reset_mock()
            self.assertTrue(dial.wait_for_call(Mock(), dict(settings, answer_delay=2)))
            sleep.assert_called_once_with(2)

    def test_login(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'\ncdo12345\rlocal\rslip\r').read
        dial.login(port,self.cfg)
        self.assertIn(b'10.77.0.2 MTU is',port.write.call_args.args[0])

    def test_login_returns_only_subscriber_and_logs_neither_value(self):
        for uid, pw in [(b'cdo98765', b'other-pass'), (b'unfamiliar', b'123! ')]:
            with self.subTest(uid=uid), patch('sys.stdout', new_callable=io.StringIO) as log:
                port = Mock()
                port.read.side_effect = io.BytesIO(uid+b'\r'+pw+b'\rslip\r').read
                self.assertEqual(dial.login(port, self.cfg), uid)
                self.assertEqual([x.args[0] for x in port.write.call_args_list],
                                 [b'\r\nlogin:', b'\r\nPassword:', b'\r\nProtocol:',
                                  b'\r\n10.77.0.2 MTU is 1006\r\n'])
                for value in (uid, pw):
                    self.assertNotIn(value.decode(), log.getvalue())

    def test_carrier_loss_during_password(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'anyone\rNO CARRIER\r').read
        with self.assertRaises(ConnectionError):
            dial.login(port, self.cfg)
        port.write.assert_called_with(b'\r\nPassword:')

    def test_reject_unknown_protocol(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'cdo12345\rlocal\rother\r').read
        with self.assertRaisesRegex(ValueError, 'Expected SLIP'):
            dial.login(port, self.cfg)
        port.write.assert_called_with(b'\r\nProtocol:')

    def test_login_without_protocol_prompt(self):
        self.cfg['modem']['protocol_prompt'] = False
        port = Mock()
        port.read.side_effect = io.BytesIO(b'cdo12345\rlocal\r').read
        dial.login(port, self.cfg)
        self.assertEqual([x.args[0] for x in port.write.call_args_list],
                         [b'\r\nlogin:', b'\r\nPassword:', b'\r\n10.77.0.2 MTU is 1006\r\n'])

    def test_ramraid_redial(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dial, 'REDIAL', Path(tmp)/'next'):
            self.assertFalse(dial.take_redial())
            dial.arm_redial('raid')
            self.assertTrue(dial.take_redial())
            self.assertFalse(dial.take_redial())
            dial.arm_redial('raid')
            with patch('dial.time.monotonic',return_value=dial.time.monotonic()+181):
                self.assertFalse(dial.take_redial())
            self.assertFalse(dial.REDIAL.exists())
            dial.REDIAL.write_text(str(dial.time.monotonic()))
            self.assertFalse(dial.take_redial())

    def test_ramraid_login(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'\nsubscriber\rsecret\rslip\r').read
        self.cfg['modem']['protocol_prompt'] = False
        with patch('sys.stdout',new_callable=io.StringIO) as log:
            dial.login(port,self.cfg,game=True)
        self.assertEqual([x.args[0] for x in port.write.call_args_list],
                         [b'\r\nlogin: ', b'\r\nPassword: ', b'\r\nProtocol: ',
                          b'\r\naddress: 10.77.0.2\r\n'])
        self.assertNotIn('secret',log.getvalue())
        self.assertNotIn('subscriber',log.getvalue())

    def test_ramraid_header_after_ping(self):
        def packet(proto,payload):
            size = len(payload)+20
            return dial.frame(bytes([0x45,0,0,size,0,0,0,0,64,proto,0,0,10,77,0,2,
                                     194,130,212,35])+payload)
        udp = packet(17,bytes.fromhex('1a0a1a0a00180000 008100640000')+b'subscriber')
        port = Mock(in_waiting=1000)
        type(port).cd = unittest.mock.PropertyMock(side_effect=[True,False])
        port.read.return_value = packet(1,bytes(8))+udp+udp
        with patch('dial.select.select',return_value=([port],[],[])), patch('dial.os.write') as send, \
                patch('sys.stdout',new_callable=io.StringIO) as log:
            dial.bridge(port,1,True,b'cdozz001')
        self.assertEqual(send.call_count,3)
        self.assertNotIn('194.130.212.35', log.getvalue())
        self.assertEqual(log.getvalue().count('RAM RAID UDP request header 008100640000'),1)
        self.assertNotIn('subscriber'.encode().hex(),log.getvalue())

    def test_game_serial_trace(self):
        download = dial.Download(b'cdoab029')
        header = bytes.fromhex('4500002c0000000040110000')
        client = bytes.fromhex('0a4d0002')
        server = bytes.fromhex('c282d423')
        udp = bytes.fromhex('1a0a1a0a00182202 008300000000') + b'subscriber'
        with patch('sys.stdout',new_callable=io.StringIO) as log:
            download.trace(header+client+server+udp, True)
            download.trace(header+client+server+udp[:-1]+b'x', True)
            download.trace(header+server+client+udp, False)
            download.trace(header+client+client+udp, True)
        output = log.getvalue()
        self.assertIn('SLIP in 008300000000 16 bytes UDP checksum OK', output)
        self.assertIn('bad UDP checksum', output)
        self.assertIn('SLIP out 008300000000', output)
        self.assertEqual(output.count('RAM RAID SLIP'), 3)
        self.assertNotIn(b'subscriber'.hex(), output)
        self.assertNotIn('subscriber', output)

    def test_issue02_short_name_after_owner(self):
        def packet(checksum, request, name):
            size = 14 + len(name)
            return (bytes([0x45, 0, 0, 20+size])
                    + bytes.fromhex('00004000ff110000 0a4d0002c282d423 1a0a1a0a')
                    + bytes([0, size]) + bytes.fromhex(checksum + request) + name)

        owner = packet('8f05', '348300000001', b'cdoab029')
        download = dial.Download(b'cdoab029')
        self.assertEqual(download.trace(owner, True), owner)
        # Fixed vectors for two face fragments, SBL and an odd length name.
        for request, name, legacy, standard in [
                ('358300000000', b'test', 'ab33', '0d64'),
                ('368300000001', b'test', 'aa32', '0c63'),
                ('378200010000', b'test', 'a933', '0b64'),
                ('388300000000', b'abc', '2d7c', '2ddd')]:
            wire = packet(legacy, request, name)
            expected = packet(standard, request, name)
            self.assertEqual(dial.Download(b'cdoab029').trace(wire, True), wire)
            self.assertEqual(download.trace(wire, True), expected)
            self.assertEqual(download.trace(expected, True), expected)
            damaged = wire[:-1] + b'x'
            self.assertEqual(download.trace(damaged, True), damaged)

        league_call = dial.Download(b'cdozz001')
        league_call.trace(packet('78f4', '348300000001', b'cdozz001'), True)
        for req, legacy, standard in [('358300000000', '9333', '0d64'),
                                      ('378200010000', '9133', '0b64')]:
            wire = packet(legacy, req, b'test')
            self.assertEqual(league_call.trace(wire, True), packet(standard, req, b'test'))
            self.assertEqual(download.trace(wire, True), wire)

    def test_slip(self):
        data = bytes(range(256))*3
        wire = dial.frame(data) + b'\xdbX\xc0' + dial.frame(b'x')
        self.assertEqual(list(dial.packets(bytes([b]) for b in wire)), [data,b'x'])

    def test_default_sites(self):
        self.assertEqual(self.cfg['sites'], {})
        self.assertEqual(g.Addresses(self.cfg).resolve('www.cd-online.co.uk'), g.PI)

    def test_dns(self):
        self.cfg['sites'] = {'example.org': 'https'}
        q = bytes.fromhex('123401000001000000000000')+b'\x07example\x03org\x00\x00\x01\x00\x01'
        names = g.Addresses(self.cfg)
        with patch('sys.stdout', new_callable=io.StringIO) as log:
            self.assertEqual(g.answer(q,names)[-4:],socket.inet_aton('198.18.1.1'))
            self.assertEqual(g.answer(q.replace(b'org',b'lan'),names)[3],3)
            ip = socket.inet_ntoa(g.answer(q.replace(b'org', b'net'), names)[-4:])
        self.assertIn('DNS direct', log.getvalue())
        self.assertIn('DNS reader', log.getvalue())
        self.assertNotIn('198.', log.getvalue())
        self.assertNotIn('example', log.getvalue())
        self.assertTrue(ip.startswith('198.19.'))
        self.assertEqual(names.destination(ip), 'example.net')

    def test_reader_names_are_bounded(self):
        names = g.Addresses(self.cfg)
        names.MAX_READER_SITES = 2
        for host in ('localhost', 'printer.local', '10.77.0.1', 'user@site.org',
                     'bad/host.net', '-site.net', 'a..org', 'private.home.arpa'):
            self.assertIsNone(names.resolve(host))
        first = names.resolve('example.org')
        second = names.resolve('example.net')
        self.assertNotEqual(first, second)
        self.assertIsNone(names.resolve('another.org'))
        self.assertEqual(names.resolve('example.org'), first)
        self.assertEqual(names.destination(first), 'example.org')
        self.assertEqual(names.resolve('news.cd-online.co.uk'), g.PI)
        self.assertIsNone(g.Addresses(self.cfg).destination(first))

if __name__ == '__main__':
    unittest.main()
