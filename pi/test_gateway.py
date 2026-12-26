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
        self.cfg['local']['password'] = 'local'

    def test_preflight(self):
        from preflight import checks
        self.assertFalse(list(checks(self.cfg,[{'dev':'eth0','gateway':'192.168.1.1'}])))
        self.assertTrue(list(checks(self.cfg,[{'dev':'eth0'}])))
        self.cfg['local']['password'] = 'CHANGE_ME'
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

    def test_fail(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'12345\rbad\r').read
        with self.assertRaises(PermissionError):
            dial.login(port,self.cfg)

    def test_private_login_diagnostics(self):
        for uid, pw, expected in [
            (b'cdo12345',b'wrong', 'subscriber ID OK | password MISMATCH'),
            (b'cdo98765',b'local', 'subscriber ID MISMATCH | password OK'),
            (b'cdo98765',b'wrong', 'subscriber ID MISMATCH | password MISMATCH'),
            (b'cdo12345',b'cdo12345', 'second response repeated'),
            (b'cdo12345',b'local ', 'trailing whitespace'),
        ]:
            with self.subTest(expected=expected), patch('sys.stdout',new_callable=io.StringIO) as log:
                port = Mock()
                port.read.side_effect = io.BytesIO(uid+b'\r'+pw+b'\r').read
                with self.assertRaises(PermissionError):
                    dial.login(port,self.cfg)
                self.assertEqual(port.write.call_count,2)
                self.assertIn(expected, log.getvalue())
                for value in (uid,pw,b'12345',b'local'):
                    self.assertNotIn(value.decode(),log.getvalue())

    def test_ppp_login(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'h12345@cd-online.nl\rlocal\r').read
        dial.login(port,self.cfg,ppp=True)
        self.assertEqual([x.args[0] for x in port.write.call_args_list],
                         [b'\r\nlogin:',b'\r\nPassword:',b'\r\nPPP enabled\r\n'])

    def test_reject_wrong_ppp_password(self):
        port = Mock()
        port.read.side_effect = io.BytesIO(b'h12345@cd-online.nl\rbad\r').read
        with self.assertRaises(PermissionError):
            dial.login(port,self.cfg,ppp=True)
        self.assertEqual(port.write.call_count,2)

    def test_ppp_handoff(self):
        import ppp_call
        port = Mock()
        port.fileno.return_value = 7
        with patch('ppp_call.subprocess.run') as run:
            run.return_value.returncode = 0
            ppp_call.negotiate(port,self.cfg)
            self.assertEqual(run.call_args.kwargs['stdin'],7)
            args = run.call_args.args[0]
            self.assertIn('10.77.0.1:10.77.0.2',args)
            self.assertNotIn('debug',args)
            self.assertNotIn('local',args)
            self.assertEqual(args[args.index('ifname')+1],'cdi0')

    def test_slip(self):
        data = bytes(range(256))*3
        wire = dial.frame(data) + b'\xdbX\xc0' + dial.frame(b'x')
        self.assertEqual(list(dial.packets(bytes([b]) for b in wire)), [data,b'x'])

    def test_dns(self):
        q = bytes.fromhex('123401000001000000000000')+b'\x07example\x03org\x00\x00\x01\x00\x01'
        names = g.addresses(self.cfg)
        self.assertEqual(g.answer(q,names)[-4:],socket.inet_aton('198.18.1.1'))
        self.assertEqual(g.answer(q.replace(b'org',b'net'),names)[3],3)

    def test_mail(self):
        self.cfg['mail'].update(host='pop.example.org',user='remote',password='secret')
        with patch('gateway.poplib.POP3_SSL') as tls:
            m = tls.return_value
            m.stat.return_value = (1,35)
            m.list.return_value = b'+OK 1 35'
            m.top.return_value = m.retr.return_value = (b'+OK',[b'.dot'],6)
            output = io.BytesIO()
            g.pop_session(io.BytesIO(b'USER cdo12345\r\nPASS local\r\nSTAT\r\nTOP 1 60\r\nRETR 1\r\nDELE 1\r\nQUIT\r\n'),output.write,self.cfg)
            m.pass_.assert_called_once_with('secret')
            m.dele.assert_not_called()
            self.assertEqual(output.getvalue().count(b'..dot\r\n'),2)
            self.assertIn(b'-ERR read only', output.getvalue())
            self.assertNotIn(b'secret',output.getvalue())

    def test_http10(self):
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET /index HTTP/1.0\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4+socket.inet_aton('198.18.1.1')+b'\0'*8
        srv = Mock(cfg=self.cfg,names=g.addresses(self.cfg))
        with patch('gateway.fetch',return_value=('text/plain',b'ok')) as upstream, patch.object(socket,'SOL_IP',0,create=True):
            g.Web(client, ('10.77.0.2',1234),srv)
            upstream.assert_called_once_with('example.org','https','/index')
            client.sendall.assert_any_call(b'ok')

    def test_live_vs_original(self):
        from types import SimpleNamespace
        srv = SimpleNamespace(cfg=self.cfg,names=g.addresses(self.cfg))
        def get(path):
            client = Mock()
            client.makefile.return_value = io.BytesIO(b'GET '+path+b' HTTP/1.0\r\n\r\n')
            client.getsockopt.return_value = b'\0'*4+socket.inet_aton(g.PI)+b'\0'*8
            with patch.object(socket,'SOL_IP',0,create=True):
                g.Web(client, ('10.77.0.2',1234),srv)
            return b''.join(call.args[0] for call in client.sendall.call_args_list)
        source = b'<html><head><title>Example Domain</title><style>hidden</style></head><body>A &amp; B<script src=/s.js></script></body></html>'
        with patch('gateway.fetch',return_value=('text/html',source)) as request:
            preview = get(b'/live1.htm')
            ticket = srv.last_example[0].encode()
            self.assertIn(b'Live '+ticket,preview)
            self.assertIn(b'Example Domain - A &amp; B',preview)
            self.assertNotIn(b'hidden',preview)
            self.assertIn(b'Pragma: no-cache',preview)
            self.assertIn(b'/raw'+ticket+b'.htm',preview)
            self.assertIn(b'404',get(b'/raw000000.htm'))
            self.assertEqual(get(b'/raw'+ticket+b'.htm').split(b'\r\n\r\n',1)[1],source)
            request.assert_called_once_with('example.org','https','/')

    def test_private(self):
        with patch('socket.getaddrinfo', return_value=[(2,1,6,'',('192.168.1.1',0))]):
            with self.assertRaises(ValueError):
                g.fetch('example.org','https','/')

class WebFetchTest(unittest.TestCase):
    def setUp(self):
        dns = patch('socket.getaddrinfo', return_value=[(2,1,6,'',('93.184.216.34',0))])
        dns.start()
        self.addCleanup(dns.stop)
        conn = patch('gateway.http.client.HTTPSConnection')
        self.http = conn.start().return_value
        self.addCleanup(conn.stop)

    def test_follow_and_decode(self):
        move = Mock(status=301)
        move.getheader.return_value = '/page'
        html = Mock(status=200)
        html.headers.get_content_type.return_value = 'text/html'
        html.getheader.return_value = 'gzip'
        html.read.return_value = g.gzip.compress(b'hello')
        self.http.getresponse.side_effect = [move, html]
        self.assertEqual(g.fetch('example.org','https','/'),('text/html',b'hello'))
        self.assertEqual(self.http.request.call_args.args[1], '/page')

    def test_block_external(self):
        move = self.http.getresponse.return_value
        move.status = 302
        move.getheader.return_value = 'https://other.example/'
        with self.assertRaisesRegex(g.WebError,'blocked'):
            g.fetch('example.org','https','/')

    def test_diagnostics(self):
        for error, label in [(socket.gaierror(),'DNS'),(TimeoutError(),'timed out'),
                             (g.ssl.SSLError(),'TLS'),(g.WebError('HTTP 403'),'403')]:
            with patch('gateway.fetch',side_effect=error), patch('sys.stdout',new_callable=io.StringIO) as log:
                self.assertEqual(g.check_web('example.org','https'),1)
                self.assertIn(label,log.getvalue())


class FrogFindTest(unittest.TestCase):
    def setUp(self):
        with open('example.toml', 'rb') as src:
            self.news = g.news.Settings.from_config(tomllib.load(src))
        self.store = g.FrogStore()

    def test_form_and_result(self):
        import re
        page = b'<head><style>css</style></head><body><form>buttons</form><a href="/read?a=foo&amp;k=AbC">Result</a><script>hidden</script></body>'
        with patch('gateway.fetch',side_effect=[('text/html',page),('text/html',b'<p>Article</p>')]) as fetch:
            data = g.frog_request(self.store,'/frog.htm?q=Philips+CD-i')
            fetch.assert_called_with('frogfind.com','https','/?q=Philips+CD-i')
            for excluded in (b'css',b'hidden',b'buttons',b'AbC'):
                self.assertNotIn(excluded,data)
            url = re.search(rb'10[.]77[.]0[.]1(/f[0-9a-f]{8}[.]htm)">Result',data)[1]
            self.assertIn(b'Article',g.frog_request(self.store,url.decode()))
            fetch.assert_called_with('frogfind.com','https','/read?a=foo&k=AbC')

    def test_local_menu(self):
        from types import SimpleNamespace
        srv = SimpleNamespace(cfg={'sites':{}},names={},news=self.news,frog=self.store)
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET /frog.htm HTTP/1.0\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4+socket.inet_aton(g.PI)+b'\0'*8
        with patch.object(socket,'SOL_IP',0,create=True):
            g.Web(client, ('10.77.0.2',1234),srv)
        client.sendall.assert_any_call(g.FROG_START)

    def homepage_request(self, address, path):
        from types import SimpleNamespace
        srv = SimpleNamespace(cfg={'sites':{}},names={},news=self.news,frog=self.store)
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET '+path+b' HTTP/1.0\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4+socket.inet_aton(address)+b'\0'*8
        with patch.object(socket,'SOL_IP',0,create=True):
            g.Web(client, ('10.77.0.2',1234),srv)
        return b''.join(call.args[0] for call in client.sendall.call_args_list)

    def test_login_homepage(self):
        for addr in [g.PI,g.OLD]:
            for path in [b'/', b'/INDEX.HTM', b'/frog.htm']:
                reply = self.homepage_request(addr,path)
                self.assertEqual(reply.split(b'\r\n\r\n',1)[1],g.FROG_START)
                self.assertNotIn(b'example.org',reply)
                self.assertIn(b'http://10.77.0.1/frog.gif',reply)
                self.assertIn(b'name="q"',reply)

    def test_news_picker(self):
        self.assertIn(b'http://10.77.0.1/news.htm', g.FROG_START)
        for addr in [g.PI, g.OLD]:
            self.assertIn(b'news:rec.games.video.classic', self.homepage_request(addr, b'/news.htm'))
            self.assertIn(b'href="news:comp.lang.python"',
                          self.homepage_request(addr, b'/news.htm?group=comp.lang.python'))

    def test_homepage_credits(self):
        self.assertIn(b'Powered by DuckDuckGo | v2.0', g.FROG_START)
        for link, label, target in [
            ('about', 'About FrogFind', '/about'),
            ('retro', '<b>Action Retro</b>', '/read?a=https%3A%2F%2Fyoutube.com%2FActionRetro'),
            ('mac84', '<b>Mac84</b>', '/read?a=https%3A%2F%2Fwww.youtube.com%2Fmac84')]:
            path = '/' + link + '.htm'
            self.assertIn(f'href="http://10.77.0.1{path}">{label}</a>'.encode(),g.FROG_START)
            with patch('gateway.fetch',return_value=('text/html',b'<p>Source page</p>')) as fetch:
                self.assertIn(b'Source page',self.homepage_request(g.PI,path.encode()))
                fetch.assert_called_once_with('frogfind.com','https',target)

    def test_frog_logo(self):
        gif = b'GIF89a'+g.struct.pack('<HH',174,80)+b'\x00'*3
        with patch('gateway.fetch',return_value=('image/gif',gif)) as fetch:
            for _ in range(2):
                reply = self.homepage_request(g.PI,b'/frog.gif')
                self.assertIn(b'Content-Type: image/gif',reply)
                self.assertTrue(reply.endswith(gif))
            fetch.assert_called_once_with('frogfind.com','https','/img/frogfind.gif')

    def test_logo_failure(self):
        with patch('gateway.fetch',side_effect=TimeoutError):
            self.assertIn(b'404',self.homepage_request(g.PI,b'/frog.gif'))
            self.assertIn(g.FROG_START,self.homepage_request(g.OLD,b'/'))

    def test_reader(self):
        with patch('gateway.fetch',return_value=('text/html',b'<a href="/read?a=foo&amp;k=abc">Continue</a>')) as fetch:
            self.assertIn(b'Continue',g.frog_request(self.store,'/frog.htm?q=https%3A%2F%2Fexample.org%2F'))
            fetch.assert_called_once_with('frogfind.com','https','/read?a=https%3A%2F%2Fexample.org%2F')
        self.assertIsNone(g.frog_link('//other.example/read?a=foo'))
        self.assertIsNone(g.frog_link('javascript:alert(1)'))

    def test_paging(self):
        import re
        with patch('gateway.fetch',return_value=('text/html',b'word '*1000+b'last')) as fetch:
            first = g.frog_request(self.store,'/philips.htm')
            url = re.search(rb'10[.]77[.]0[.]1(/f[0-9a-f]{8}[.]htm)">Next',first)[1]
            self.assertIn(b'last',g.frog_request(self.store,url.decode()))
            self.assertEqual(fetch.call_count,1)
        with self.assertRaises(g.WebError):
            g.frog_request(g.FrogStore(),url.decode())


class AberdeenTest(unittest.TestCase):
    def test_pipex(self):
        with open('example.toml','rb') as src:
            cfg = tomllib.load(src)
        cfg['local']['password'] = 'testonly'
        port = Mock()
        port.read.side_effect = io.BytesIO(b'cdo12345\rtestonly\rslip\r').read
        dial.login(port,cfg)
        self.assertIn(b'MTU is',port.write.call_args.args[0])

    def test_preserve_settings(self):
        import aberdeen
        text = '[modem]\ndevice = "/dev/ttyACM1"\n[local]\nuser = "old"\npassword = "old"\n[mail]\nuser = "mail"\npassword = "remote"\n'
        values = dict(user='12345',password='testonly')
        result = aberdeen.update(text,values)
        self.assertEqual(tomllib.loads(result),dict(tomllib.loads(text),local=values))
        self.assertEqual(aberdeen.update(result,values),result)

class MailRenderingTests(unittest.TestCase):
    def test_eclipso_style_preview_and_full(self):
        rows = [b'From: user@example.org', b'Subject: Test', b'Content-Type: text/plain;',
                b' charset=utf-8', b'Content-Transfer-Encoding: quoted-printable', b'',
                b'Hello=0A=', b'caf=C3=A9=0A=', b'.dot=3D']
        with patch('gateway.mailbox') as mailbox:
            remote = mailbox.return_value
            remote.list.return_value = b'+OK 1 200'
            remote.top.return_value = remote.retr.return_value = (b'+OK', rows, 200)
            output = io.BytesIO()
            g.pop_session(io.BytesIO(b'USER u\r\nPASS p\r\nTOP 1 2\r\nRETR 1\r\nQUIT\r\n'),
                          output.write, {})
            data = output.getvalue()
            self.assertEqual(data.count(b'From: user@example.org\r\nSubject: Test'), 2)
            self.assertEqual(data.count(b'Hello\r\ncaf\xe9\r\n'), 2)
            self.assertEqual(data.count(b'..dot=\r\n'), 1)
            self.assertNotIn(b'=0A', data)
            self.assertNotIn(b'quoted-printable', data)
            remote.top.assert_called_once_with(1, 2)

    def test_partial_multipart_preview(self):
        rows = [b'Content-Type: multipart/alternative; boundary=xyz', b'', b'--xyz',
                b'Content-Type: text/plain', b'Content-Transfer-Encoding: quoted-printable',
                b'', b'one=0A=', b'two=0A=']
        self.assertEqual(g.mail_for_player(rows)[-2:], [b'one', b'two'])
        rows += [b'--xyz', b'Content-Type: text/html', b'', b'<b>Duplicate</b>', b'--xyz--']
        self.assertEqual(g.mail_for_player(rows)[-2:], [b'one', b'two'])

    def test_unencoded_literal_or_unknown_charset(self):
        rows = [b'Subject: Literal', b'', b'Keep =0A=']
        self.assertEqual(g.mail_for_player(rows), rows)
        rows[:0] = [b'Content-Type: text/plain; charset=unknown123',
                    b'Content-Transfer-Encoding: quoted-printable']
        self.assertEqual(g.mail_for_player(rows), rows)

    def test_photographed_line_breaks_and_accents(self):
        rows = [b'This is line number one.=0A=', b'This is line number two.=0A=',
                b'=0A=', b'Testing accents: caf=E9, Belgi=EB, r=E9sum=E9.=0A=',
                b'=0A=', b'Greetings!=']
        expected = [b'This is line number one.', b'This is line number two.', b'',
                    b'Testing accents: caf\xe9, Belgi\xeb, r\xe9sum\xe9.', b'', b'Greetings!']
        for cte in (b'8bit', b'quoted-printable', b'base64'):
            import base64
            wire = rows
            if cte == b'base64':
                wire = [base64.b64encode(b'\r\n'.join(rows) + b'\r\n')]
            headers = [b'Subject: Test', b'Content-Transfer-Encoding: ' + cte, b'']
            result = g.mail_for_player(headers + wire)
            self.assertEqual(result[result.index(b'') + 1:], expected)
            self.assertEqual(g.mail_for_player(headers + wire, 2)[-2:], expected[:2])

    def test_no_decoding_of_header_or_lone_marker(self):
        rows = [b'Subject: =0A=', b'', b'Literal =0A=', b'Keep =E9']
        self.assertEqual(g.mail_for_player(rows), rows)

    def test_short_letter_list_and_retr_agree(self):
        rows = [b'From: Test', b'Subject: Hello', b'X-Transit: hidden', b' folded',
                b'Content-Type: multipart/alternative; boundary=xyz', b'', b'--xyz',
                b'Content-Type: text/plain', b'Content-Transfer-Encoding: quoted-printable',
                b'', b'Greetings from Belgium.', b'--xyz', b'Content-Type: text/html', b'', b'<html>']
        with patch('gateway.mailbox') as mailbox:
            remote = mailbox.return_value
            remote.list.return_value = (b'+OK', [b'1 45126'], 9)
            remote.top.return_value = (b'+OK', rows, 0)
            output = io.BytesIO()
            g.pop_session(io.BytesIO(b'USER u\r\nPASS p\r\nLIST\r\nLIST 1\r\nRETR 1\r\nQUIT\r\n'),
                          output.write, {})
            data = output.getvalue()
            letter = data.split(b' octets\r\n')[1].split(b'\r\n.\r\n')[0] + b'\r\n'
            self.assertLessEqual(len(letter), 4096)
            self.assertEqual(data.count(b'1 %d\r\n' % len(letter)), 2)
            self.assertIn(b'Greetings from Belgium.', letter)
            self.assertNotIn(b'folded', letter)
            self.assertNotIn(b'html', letter)
            remote.top.assert_called_once_with(1, 100)
            remote.retr.assert_not_called()

    def test_short_letter_requires_complete_body(self):
        remote = Mock()
        rows = [b'Subject: Test', b'', b'partial']
        remote.top.return_value = (b'+OK', rows, 0)
        self.assertIsNone(g.short_letter(remote, 1, 5000))
        rows = [b'Received: ' + b'x' * 800] * 6 + rows
        remote.top.return_value = (b'+OK', rows, 0)
        self.assertEqual(g.short_letter(remote, 1, g.mail_size(rows)), rows[-3:])
        rows += [b'y' * 800] * 6
        self.assertIsNone(g.short_letter(remote, 1, g.mail_size(rows)))

    def test_base64_body(self):
        rows = [b'Content-Transfer-Encoding: base64', b'', b'SGVsbG8K']
        self.assertEqual(g.mail_for_player(rows)[-1], b'Hello')


if __name__ == '__main__':
    unittest.main()
