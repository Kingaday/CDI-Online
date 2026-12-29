import io
import re
import socket
import tempfile
from pathlib import Path
import league
import tomllib
import unittest
from unittest.mock import Mock, patch

import dial
import gateway
import news
import web


class DirectWebTest(unittest.TestCase):
    def test_http10(self):
        cfg = {'sites': {'example.org': 'https'}}
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET /index HTTP/1.0\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4+socket.inet_aton('198.18.1.1')+b'\0'*8
        srv = Mock(server_address=(gateway.PI, 8080), cfg=cfg,names=gateway.Addresses(cfg))
        with patch('web.fetch',return_value=('text/plain',b'ok')) as upstream, patch.object(socket,'SOL_IP',0,create=True):
            web.Web(client, ('10.77.0.2',1234),srv)
            upstream.assert_called_once_with('example.org','https','/index')
            client.sendall.assert_any_call(b'ok')

    def test_goto_from_dns_without_host_header(self):
        cfg = {'sites': {}}
        names = gateway.Addresses(cfg)
        srv = Mock(server_address=(gateway.PI, 8080), cfg=cfg, names=names, frog=web.FrogStore(names.reader_site))
        question = bytes.fromhex('123401000001000000000000') + b'\x07Example\x03ORG\x00\x00\x01\x00\x01'
        address = gateway.answer(question, names)[-4:]
        gateway.answer(question.replace(b'ORG', b'NET'), names)
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET /Some%20Path?a=1&b=2 HTTP/1.0\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4 + address + b'\0'*8
        page = b'<p>Reader text</p><a href="/read?a=https://example.org/next">More</a>'
        with patch('web.fetch', return_value=('text/html', page)) as upstream, \
                patch.object(socket, 'SOL_IP', 0, create=True):
            web.Web(client, ('10.77.0.2', 1234), srv)
            upstream.assert_called_once_with('frogfind.com', 'https',
                '/read?a=http%3A%2F%2Fexample.org%2FSome%2520Path%3Fa%3D1%26b%3D2')
        reply = b''.join(call.args[0] for call in client.sendall.call_args_list)
        self.assertIn(b'HTTP/1.0 200', reply)
        self.assertIn(b'Reader text', reply)
        self.assertIn(b'href="http://example.org/next"', reply)
        self.assertEqual(srv.frog.reader_target('http://example.org/next'), '/read?a=https://example.org/next')

    def test_unknown_destination_does_not_fetch(self):
        cfg = {'sites': {}}
        srv = Mock(server_address=(gateway.PI, 8080), cfg=cfg, names=gateway.Addresses(cfg))
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET / HTTP/1.0\r\nHost: example.org\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4 + socket.inet_aton('192.168.1.1') + b'\0'*8
        with patch('web.fetch') as upstream, patch.object(socket, 'SOL_IP', 0, create=True):
            web.Web(client, ('10.77.0.2', 1234), srv)
            upstream.assert_not_called()
        self.assertIn(b'403', client.sendall.call_args_list[0].args[0])

    def test_private(self):
        with patch('socket.getaddrinfo', return_value=[(2,1,6,'',('192.168.1.1',0))]):
            with self.assertRaises(ValueError):
                web.fetch('example.org','https','/')

class WebFetchTest(unittest.TestCase):
    def setUp(self):
        dns = patch('socket.getaddrinfo', return_value=[(2,1,6,'',('93.184.216.34',0))])
        dns.start()
        self.addCleanup(dns.stop)
        conn = patch('web.http.client.HTTPSConnection')
        self.http = conn.start().return_value
        self.addCleanup(conn.stop)

    def test_follow_and_decode(self):
        move = Mock(status=301)
        move.getheader.return_value = '/page'
        html = Mock(status=200)
        html.headers.get_content_type.return_value = 'text/html'
        html.getheader.return_value = 'gzip'
        html.read.return_value = web.gzip.compress(b'hello')
        self.http.getresponse.side_effect = [move, html]
        self.assertEqual(web.fetch('example.org','https','/'),('text/html',b'hello'))
        self.assertEqual(self.http.request.call_args.args[1], '/page')

    def test_block_external(self):
        move = self.http.getresponse.return_value
        move.status = 302
        move.getheader.return_value = 'https://other.example/'
        with self.assertRaisesRegex(web.WebError,'blocked'):
            web.fetch('example.org','https','/')

    def test_diagnostics(self):
        for error, label in [(socket.gaierror(),'DNS'),(TimeoutError(),'timed out'),
                             (web.ssl.SSLError(),'TLS'),(web.WebError('HTTP 403'),'403')]:
            with patch('web.fetch',side_effect=error), patch('sys.stdout',new_callable=io.StringIO) as log:
                self.assertEqual(web.check_web('example.org','https'),1)
                self.assertIn(label,log.getvalue())


class FrogFindTest(unittest.TestCase):
    def setUp(self):
        with open('example.toml', 'rb') as src:
            self.news = news.Settings.from_config(tomllib.load(src))
        self.names = gateway.Addresses({'sites': {'direct.org': 'https'}})
        self.store = web.FrogStore(self.names.reader_site)

    def test_form_and_result(self):
        target = '/read?a=https%3A%2F%2Fexample.org%2FArticle%3Fx%3D1%26y%3D2&k=AbC'
        page = ('<head><style>css</style></head><body><form>buttons</form>'
                '<a href="' + target.replace('&', '&amp;') + '">Result</a>'
                '<script>hidden</script></body>').encode()
        with patch('web.fetch',side_effect=[('text/html',page),('text/html',b'<p>Article</p>')]) as fetch:
            data = web.frog_request(self.store,'/frog.htm?q=Philips+CD-i')
            fetch.assert_called_with('frogfind.com','https','/?q=Philips+CD-i')
            for excluded in (b'css',b'hidden',b'buttons',b'AbC'):
                self.assertNotIn(excluded,data)
            self.assertIn(b'href="http://example.org/Article?x=1&y=2">Result', data)
            addr = self.names.resolve('example.org')
            reply = self.homepage_request(addr, b'/Article?x=1&y=2')
            self.assertIn(b'Article', reply)
            fetch.assert_called_with('frogfind.com','https',target)

    def test_hybrid_boundary(self):
        base = 'http://example.org/'
        for size in (157, 158, 159, 511):
            url = base + 'a' * (size - len(base))
            target = web.frog_query(url)
            page = web.FrogPage(self.store)
            page.feed(f'<a href="{target}">Article</a>')
            href = re.search(rb'href="([^"]+)">Article', page.render())[1].decode()
            if size <= 158:
                self.assertEqual(href, url)
                self.assertEqual(self.store.reader_target(url), target)
            else:
                self.assertRegex(href, r'^http://10[.]77[.]0[.]1/f[0-9a-f]{8}[.]htm$')
                with patch('web.fetch', return_value=('text/html', b'Ok')) as fetch:
                    web.frog_request(self.store, web.urlsplit(href).path)
                    fetch.assert_called_once_with('frogfind.com', 'https', target)

    def test_escaped_length_and_https(self):
        short = 'https://example.org/' + 'a'*133 + '%C3%A9'
        url = self.store.href(web.frog_query(short), None)
        self.assertEqual(len(url), 158)
        self.assertEqual(url, short.replace('https:', 'http:'))
        self.assertEqual(self.store.reader_target(url), web.frog_query(short))
        long = 'http://example.org/' + 'a'*134 + 'é'
        self.assertTrue(self.store.href(web.frog_query(long), None).startswith(web.LOCAL_ORIGIN + '/f'))

    def test_continue_and_search_preserve_query(self):
        for target in ('/read?a=http%3A%2F%2Fexample.org%2F&k=AbC', '/?q=Test&page=2'):
            href = self.store.href(target, 'http://example.org/')
            self.assertTrue(href.startswith(web.LOCAL_ORIGIN + '/'))
            self.assertNotIn('/f', href)
            path = href[len(web.LOCAL_ORIGIN):].encode()
            with patch('web.fetch', return_value=('text/html', b'Article')) as fetch:
                self.assertIn(b'Article', self.homepage_request(gateway.PI, path))
                fetch.assert_called_once_with('frogfind.com', 'https', target)

    def test_http_and_https_do_not_overwrite_each_other(self):
        for schemes in [('http', 'https'), ('https', 'http')]:
            store = web.FrogStore(self.names.reader_site)
            first, second = [web.frog_query(s + '://example.org/') for s in schemes]
            url = store.href(first, None)
            alternate = store.href(second, None)
            self.assertEqual(url, 'http://example.org/')
            self.assertEqual(store.reader_target(url), first)
            self.assertEqual(alternate, web.LOCAL_ORIGIN + second)

    def test_threshold_applies_to_search_links(self):
        for n in (158, 159):
            target = '/?q=' + 'x' * (n - len(web.LOCAL_ORIGIN + '/search?q='))
            href = self.store.href(target, None)
            if n == 158:
                self.assertEqual(len(href), n)
                self.assertIn('/search?', href)
            else:
                self.assertTrue(href.startswith(web.LOCAL_ORIGIN + '/f'))

    def test_reserved_names_stay_in_reader(self):
        for url in ('http://direct.org/', 'http://10.77.0.1/', 'http://www.cd-online.co.uk/',
                    'http://printer.local/', 'http://example.org:8080/'):
            href = self.store.href(web.frog_query(url), None)
            self.assertTrue(href.startswith(web.LOCAL_ORIGIN + '/read?'))

    def test_local_menu_without_original_destination(self):
        from types import SimpleNamespace
        srv = SimpleNamespace(server_address=(gateway.PI, 8080), cfg={'sites':{}},names=self.names,news=self.news,frog=self.store)
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET /frog.htm HTTP/1.0\r\n\r\n')
        client.getsockopt.side_effect = OSError()
        with patch.object(socket,'SOL_IP',0,create=True):
            web.Web(client, ('10.77.0.2',1234),srv)
        client.sendall.assert_any_call(web.FROG_START)

    def homepage_request(self, address, path, game_ready=False, victory=False):
        from types import SimpleNamespace
        srv = SimpleNamespace(game_ready=game_ready,server_address=(gateway.PI, 8080), cfg={'sites':{}},names=self.names,news=self.news,frog=self.store)
        srv.victory = victory
        if not hasattr(self, 'session'):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            self.session = league.Session(Path(tmp.name)/'test.db')
            self.session.identify(b'cdo12345')
        srv.league = self.session
        client = Mock()
        client.makefile.return_value = io.BytesIO(b'GET '+path+b' HTTP/1.0\r\n\r\n')
        client.getsockopt.return_value = b'\0'*4+socket.inet_aton(address)+b'\0'*8
        with patch.object(socket,'SOL_IP',0,create=True):
            web.Web(client, ('10.77.0.2',1234),srv)
        return b''.join(call.args[0] for call in client.sendall.call_args_list)

    def test_login_homepage(self):
        for addr in [gateway.PI,web.OLD]:
            for path in [b'/', b'/INDEX.HTM', b'/frog.htm']:
                reply = self.homepage_request(addr,path)
                self.assertEqual(reply.split(b'\r\n\r\n',1)[1],web.FROG_START)
                self.assertNotIn(b'example.org',reply)
                self.assertNotIn(b'/news.htm', reply)
                self.assertNotIn(b'Philips CD-i search', reply)
                self.assertIn(b'http://10.77.0.1/frog.gif',reply)
                self.assertIn(b'name="q"',reply)

    def test_ramraid_launch_page(self):
        self.assertEqual(self.names.resolve('www.cd-online.co.uk'), gateway.PI)
        with patch('web.fetch') as upstream:
            for addr in (gateway.PI, web.OLD):
                for path in (b'/maze/homepage', b'/maze/homepage.html', b'/RAM.HTM', b'/MAZE/HOMEPAGE.HTML?test=1'):
                    reply = self.homepage_request(addr, path)
                    headers, body = reply.split(b'\r\n\r\n', 1)
                    self.assertTrue(headers.startswith(b'HTTP/1.0 200 '))
                    self.assertIn(b'Content-Length: %d' % len(body), headers)
                    self.assertIn(b'Content-Type: text/html', headers)
                    links = re.findall(rb'href="file:/cgi-bin/script1\?([a-z0-9]{48})"', body)
                    self.assertEqual([arg[2:6] for arg in links], [b'0000', b'0002'])
                    self.assertIn(b'http://10.77.0.1/maze/launch.htm', body)
                    self.assertNotIn(b'FrogFind', body)
                error = self.homepage_request(addr, b'/maze/neterr.html')
                self.assertIn(b'http://10.77.0.1/ram.htm', error)
            upstream.assert_not_called()

    def test_league_registration_and_unranked_win(self):
        def get(path):
            return self.homepage_request(web.OLD, path, True, True)
        with patch('web.fetch') as external, patch('dial.arm_redial') as arm, \
                patch('sys.stdout', new_callable=io.StringIO) as log:
            home = get(b'/maze/homepage.html')
            self.assertIn(b'Victory Lane Test', home)
            self.assertIn(b'Register now', home)
            form = get(b'/maze/register.htm')
            action = re.search(rb'action="http://10.77.0.1(/maze/join/[^"]+)"', form)[1]
            response = get(action+b'?name=Kingaday&face=Chris')
            self.assertIn(b'Raider ra001', response)
            self.assertIn(b'Rank 6 / Power 100', get(b'/ram.htm'))
            self.assertIn(b'MAINFRAME', get(b'/maze/table.htm'))
            self.assertIn(b'Silicon Valley', get(b'/maze/raider.htm?id=ra001'))
            arm.assert_not_called()
            self.assertIn(b'Power test', get(b'/maze/launch.htm'))
            arm.assert_called_once()
            self.session = league.Session(self.session.path)
            self.session.identify(b'cdo12345')
            self.assertIn(b'Power rating 160', get(b'/cgi-bin/gamend.pl?03020548aa001270aa002310916000005000'))
            self.assertIn(b'Rank 6 / Power 100', get(b'/ram.htm'))
            self.assertNotIn('Kingaday', log.getvalue())
            self.assertNotIn(self.session.token, log.getvalue())
            self.assertNotIn(action.decode(), log.getvalue())
            external.assert_not_called()

    def test_opponent_selection_and_cancel(self):
        def get(path):
            return self.homepage_request(web.OLD, path, True, True)
        with tempfile.TemporaryDirectory() as tmp, patch.object(dial, 'REDIAL', Path(tmp)/'next'), \
                patch('web.fetch') as external:
            self.session = league.Session(Path(tmp)/'league.db', {1: b'map'})
            self.session.identify(b'first')
            get(b'/maze/join/'+self.session.token.encode()+b'.htm?name=Player')
            table = get(b'/maze/table.htm')
            profile = re.search(rb'href="http://10.77.0.1(/maze/raider.htm[^"]+)">MAINFRAME',table)[1]
            link = re.search(rb'href="http://10.77.0.1(/maze/raid.htm[^"]+)">Digital Fortress',get(profile))[1]
            self.assertFalse(dial.REDIAL.exists())
            body = get(link)
            self.assertIn(b'Owner MAINFRAME', body)
            self.assertIn(b'file:/cgi-bin/script1?010102', body)
            self.assertTrue(dial.REDIAL.exists())
            self.assertIn(b'Victory Lane Test', get(b'/maze/cancel.htm'))
            self.assertFalse(dial.REDIAL.exists())
            external.assert_not_called()

    def test_ramraid_report(self):
        query = b'03020548aa029274ab029316912312345675'
        path = b'/cgi-bin/gamend.pl?'
        with patch('web.fetch') as upstream, patch('sys.stdout', new_callable=io.StringIO) as log:
            for addr in (gateway.PI, web.OLD):
                body = self.homepage_request(addr, path + query)
                self.assertIn(b'Power rating 123', body)
                self.assertNotIn(query, body)
                for url in (path + query[:-1], path + query[:-1] + b'0',
                            path + query.replace(b'9123', b'9124'), b'/cgi-bin/maze/endgame.pl'):
                    self.assertIn(b'No recognised power rating', self.homepage_request(addr, url))
            self.assertNotIn(query.decode(), log.getvalue())
            upstream.assert_not_called()

    def test_power_experiment_report(self):
        for query, rating in [(b'03020548aa001270aa002310916000005000', b'160'),
                              (b'03020548aa001270aa002310908000005001', b'080')]:
            reply = self.homepage_request(web.OLD, b'/cgi-bin/gamend.pl?' + query)
            self.assertIn(b'Power rating ' + rating, reply)
            self.assertIn(b'Player aa001 / Owner aa002', reply)
            self.assertIn(b'InitPower 0000500', reply)

    def test_ramraid_redial_page(self):
        with patch('dial.arm_redial') as arm, patch('dial.take_redial') as cancel:
            self.homepage_request(web.OLD, b'/ram.htm')
            arm.assert_not_called()
            launch = self.homepage_request(gateway.PI, b'/maze/launch.htm')
            arm.assert_called_once_with()
            self.assertIn(b'Map data unavailable',launch)
            ready = self.homepage_request(gateway.PI, b'/maze/launch.htm', game_ready=True)
            self.assertIn(b'Maze 0100 - Practice Arena',ready)
            victory = self.homepage_request(gateway.PI, b'/maze/launch.htm', True, True)
            self.assertIn(b'Maze 0100 - Victory Lane', victory)
            self.assertIn(b'file:/cgi-bin/script1?0101000303502050aa001670aa0022280010530300005007', victory)
            self.assertIn(b'Power test 05 / 0000500', victory)
            self.assertNotIn(b'aa001', ready)
            self.assertIn(b'file:/cgi-bin/script1?0101000303502050aa029676ab0292240012030012345670', launch)
            self.assertIn(b'Register now', self.homepage_request(gateway.PI, b'/maze/cancel.htm'))
            cancel.assert_called_once_with()

    def test_ramraid_path_on_external_site(self):
        with patch('web.fetch', return_value=('text/html', b'External page')) as upstream:
            reply = self.homepage_request(self.names.resolve('example.org'), b'/maze/homepage.html')
            upstream.assert_called_once_with('frogfind.com', 'https',
                                             '/read?a=http%3A%2F%2Fexample.org%2Fmaze%2Fhomepage.html')
            self.assertIn(b'External page', reply)

    def test_news_picker(self):
        for addr in [gateway.PI, web.OLD]:
            self.assertIn(b'news:rec.games.video.classic', self.homepage_request(addr, b'/news.htm'))
            self.assertIn(b'href="news:comp.lang.python"',
                          self.homepage_request(addr, b'/news.htm?group=comp.lang.python'))

    def test_homepage_credits(self):
        self.assertIn(b'Powered by DuckDuckGo | v2.0', web.FROG_START)
        for link, label, target in [
            ('about', 'About FrogFind', '/about'),
            ('retro', '<b>Action Retro</b>', '/read?a=https%3A%2F%2Fyoutube.com%2FActionRetro'),
            ('mac84', '<b>Mac84</b>', '/read?a=https%3A%2F%2Fwww.youtube.com%2Fmac84')]:
            path = '/' + link + '.htm'
            self.assertIn(f'href="http://10.77.0.1{path}">{label}</a>'.encode(),web.FROG_START)
            with patch('web.fetch',return_value=('text/html',b'<p>Source page</p>')) as fetch:
                self.assertIn(b'Source page',self.homepage_request(gateway.PI,path.encode()))
                fetch.assert_called_once_with('frogfind.com','https',target)

    def test_frog_logo(self):
        gif = b'GIF89a'+web.struct.pack('<HH',174,80)+b'\x00'*3
        with patch('web.fetch',return_value=('image/gif',gif)) as fetch:
            for _ in range(2):
                reply = self.homepage_request(gateway.PI,b'/frog.gif')
                self.assertIn(b'Content-Type: image/gif',reply)
                self.assertTrue(reply.endswith(gif))
            fetch.assert_called_once_with('frogfind.com','https','/img/frogfind.gif')

    def test_logo_failure(self):
        with patch('web.fetch',side_effect=TimeoutError):
            self.assertIn(b'404',self.homepage_request(gateway.PI,b'/frog.gif'))
            self.assertIn(web.FROG_START,self.homepage_request(web.OLD,b'/'))

    def test_reader(self):
        with patch('web.fetch',return_value=('text/html',b'<a href="/read?a=foo&amp;k=abc">Continue</a>')) as fetch:
            self.assertIn(b'Continue',web.frog_request(self.store,'/frog.htm?q=https%3A%2F%2Fexample.org%2F'))
            fetch.assert_called_once_with('frogfind.com','https','/read?a=https%3A%2F%2Fexample.org%2F')
        self.assertIsNone(web.frog_link('//other.example/read?a=foo'))
        self.assertIsNone(web.frog_link('javascript:alert(1)'))

    def test_paging(self):
        with patch('web.fetch',return_value=('text/html',b'word '*1000+b'last')) as fetch:
            first = web.frog_request(self.store,'/frog.htm?q=Philips+CD-i')
            url = re.search(rb'10[.]77[.]0[.]1(/f[0-9a-f]{8}[.]htm)">Next',first)[1]
            self.assertIn(b'last',web.frog_request(self.store,url.decode()))
            self.assertEqual(fetch.call_count,1)
        with self.assertRaises(web.WebError):
            web.frog_request(web.FrogStore(self.names.reader_site),url.decode())


if __name__ == '__main__':
    unittest.main()
