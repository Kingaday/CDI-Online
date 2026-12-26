import io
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
        with patch('tone.time.sleep'):
            tone.listen(port,self.cfg['modem'],Mock())
        port.write.assert_any_call(b'AT+FCLASS=0\r')

    def test_login(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'\ncdo12345\rlocal\rslip\r').read
        dial.login(port,self.cfg)
        self.assertIn(b'10.77.0.2 MTU is',port.write.call_args.args[0])

    def test_arbitrary_dial_in_values_are_discarded(self):
        for uid, pw in [(b'cdo98765', b'other-pass'), (b'unfamiliar', b'123! ')]:
            with self.subTest(uid=uid), patch('sys.stdout', new_callable=io.StringIO) as log:
                port = Mock()
                port.read.side_effect = io.BytesIO(uid+b'\r'+pw+b'\rslip\r').read
                dial.login(port, self.cfg)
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
        self.assertEqual(g.answer(q,names)[-4:],socket.inet_aton('198.18.1.1'))
        self.assertEqual(g.answer(q.replace(b'org',b'lan'),names)[3],3)
        ip = socket.inet_ntoa(g.answer(q.replace(b'org', b'net'), names)[-4:])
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
