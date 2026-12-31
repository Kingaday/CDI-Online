# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

from contextlib import nullcontext, redirect_stdout
import tomllib
import io
import ssl
import unittest
from unittest.mock import MagicMock, patch

import news


def settings(**overrides):
    with open('example.toml', 'rb') as src:
        cfg = tomllib.load(src)
    cfg['news'].update(overrides)
    return news.Settings.from_config(cfg)


class ReaderTests(unittest.TestCase):
    def test_news_requires_tls_1_2_before_handshake(self):
        host = 'news.example.org'
        with patch('news.ssl.create_default_context') as create_context, \
                patch('news.socket.create_connection') as connect:
            context = create_context.return_value
            tcp = connect.return_value.__enter__.return_value

            def handshake(sock, *, server_hostname):
                self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
                self.assertIs(sock, tcp)
                self.assertEqual(server_hostname, host)
                return MagicMock()

            context.wrap_socket.side_effect = handshake
            with news.connect_news(host):
                context.wrap_socket.assert_called_once()

    def test_example_is_read_only(self):
        self.assertEqual(settings().post_as, '')
        self.assertNotIn(b'href="post:', news.picker('/news.htm', settings()))

    def exchange(self, request, replies=b''):
        sent = io.BytesIO()
        output = io.BytesIO()

        def connect():
            server = io.BytesIO(b'200 Ready\r\n' + replies)
            server.write = sent.write
            return server

        news.session(io.BytesIO(request), output.write, settings(), connect)
        return output.getvalue(), sent.getvalue()

    def test_reader_log_privacy(self):
        with redirect_stdout(io.StringIO()) as log:
            self.exchange(b'GROUP sci.astro\r\nXOVER 654321-654322\r\n',
                          b'211 2 654321 654322 sci.astro\r\n224 Overview\r\n.\r\n')
        self.assertIn('NNTP XOVER 224', log.getvalue())
        for private in ('sci.astro', '654321', '654322'):
            self.assertNotIn(private, log.getvalue())

    def test_disc_sequence(self):
        commands = b'GROUP sci.astro\r\nXOVER 1-3\r\nARTICLE 3\r\n'
        replies = (b'211 3 1 3 sci.astro\r\n224 Overview\r\n3\tTitle\r\n.\r\n'
                   b'220 3 <id>\r\nSubject: Title\r\n\r\n..text\r\n.\r\n')
        result, sent = self.exchange(commands + b'QUIT\r\n', replies)
        self.assertEqual(sent, commands)
        self.assertTrue(result.startswith(b'201 '))
        self.assertIn(replies + b'205 ', result)

    def test_read_only(self):
        result, sent = self.exchange(b'AUTHINFO USER test\r\nPOST\r\nLIST\r\n'
                                     b'GROUP bad\rPOST\r\nXOVER 1-999999\r\n')
        self.assertEqual(sent, b'')
        self.assertIn(b'440 ', result)
        self.assertIn(b'501 ', result)

    def test_missing_group(self):
        result, _ = self.exchange(b'GROUP cdo.cdi\r\n', b'411 No group\r\n')
        self.assertIn(b'411 ', result)

    def test_truncated(self):
        with self.assertRaises(OSError):
            self.exchange(b'ARTICLE 1\r\n', b'220 1 <id>\r\npartial')

    def test_size_limit(self):
        result, _ = self.exchange(b'ARTICLE 1\r\n', b'220 1 <id>\r\n' +
                                  (b'x' * 1024 + b'\r\n') * 128)
        self.assertIn(b'400 ', result)
        self.assertNotIn(b'220 ', result)

    def test_invalid_picker(self):
        self.assertNotIn(b'<script>', news.picker('/news.htm?group=%3Cscript%3E', settings()))

    def test_long_article_line(self):
        article = b'220 3 <id>\r\n\r\n' + b'x' * 9000 + b'\r\n.\r\n'
        result, _ = self.exchange(b'ARTICLE 3\r\n', article)
        self.assertIn(article, result)

    def test_greeting_diagnostics(self):
        for banner, reason in [(b'', 'peer closed'), (b'400 private detail\r\n', 'status 400'),
                               (b'bad\n', 'missing CRLF'), (b'x' * 8193, 'exceeds')]:
            with self.assertRaisesRegex(OSError, 'upstream greeting.*' + reason) as caught:
                news.session(io.BytesIO(b'GROUP sci.astro\r\n'), io.BytesIO().write, settings(),
                             lambda: nullcontext(io.BytesIO(banner)))
            self.assertNotIn('private detail', str(caught.exception))

    def test_reply_diagnostics(self):
        with self.assertRaisesRegex(OSError, 'GROUP status: peer closed'):
            self.exchange(b'GROUP sci.astro\r\n')
        with self.assertRaisesRegex(OSError, 'XOVER data after .*peer closed'):
            self.exchange(b'XOVER 1-3\r\n', b'224 OK\r\n')

    def test_local_greeting_without_upstream(self):
        output = io.BytesIO()
        news.session(io.BytesIO(b'MODE READER\r\nQUIT\r\n'), output.write, settings(), self.fail)
        self.assertTrue(output.getvalue().startswith(b'201 '))
        self.assertIn(b'205 ', output.getvalue())

    def test_reconnect_after_group(self):
        first = io.BytesIO(b'200 Ready\r\n211 1 1 1 sci.astro\r\n')
        second = io.BytesIO(b'201 Ready\r\n211 1 1 1 sci.astro\r\n224 OK\r\n.\r\n')
        first.write = io.BytesIO().write
        sent = io.BytesIO()
        second.write = sent.write
        servers = iter([first, second])
        commands = b'GROUP sci.astro\r\nXOVER 1-1\r\n'
        output = io.BytesIO()
        news.session(io.BytesIO(commands), output.write, settings(), lambda: nullcontext(next(servers)))
        self.assertEqual(sent.getvalue(), commands)
        self.assertEqual(output.getvalue().count(b'211 '), 1)
        self.assertIn(b'224 OK', output.getvalue())

    def test_arcade_empty_range_then_populated_group(self):
        arcade = b'GROUP rec.games.video.arcade\r\n'
        atari = b'GROUP rec.games.video.atari\r\n'
        reverse = b'XOVER 5965-5964\r\n'
        overview = b'XOVER 962-968\r\n'
        replies = (b'211 0 5965 5964 rec.games.video.arcade\r\n'
                   b'211 7 962 968 rec.games.video.atari\r\n'
                   b'224 Overview\r\n968\tTitle\r\n.\r\n')
        result, sent = self.exchange(arcade + reverse + atari + reverse + overview, replies)
        self.assertEqual(sent, arcade + atari + overview)
        self.assertIn(b'224 Overview follows\r\n.\r\n211 7', result)
        self.assertEqual(result.count(b'501 '), 1)
        self.assertIn(b'968\tTitle', result)

    def test_zero_estimate_does_not_hide_valid_range(self):
        cmds = b'GROUP test\r\nXOVER 1-3\r\n'
        replies = b'211 0 1 3 test\r\n224 Overview\r\n2\tTitle\r\n.\r\n'
        result, sent = self.exchange(cmds, replies)
        self.assertEqual(sent, cmds)
        self.assertIn(replies, result)


class PostingTests(unittest.TestCase):
    sender = 'reader@example.invalid'
    group = b'GROUP misc.test\r\n'
    headers = (b'From: local@cd-online.co.uk (Private Name)\r\n'
               b'X-Mailer: <CD-Online CDi 0.9>\r\nMime-Version: 1.0\r\n'
               b'Content-Type: text/plain; charset="us-ascii"\r\n'
               b'Newsgroups: misc.test\r\nSubject: Hello\r\n')
    body = b'\r\nHello CD-i\r\n..leading dot\r\n.\r\n'

    def exchange(self, data, post_reply=b'200 ready\r\n340 send\r\n240 accepted\r\n'):
        streams = iter([b'200 ready\r\n211 1 1 1 misc.test\r\n', post_reply])
        sent = []

        def connect():
            stream = io.BytesIO(next(streams))
            sent.append(io.BytesIO())
            stream.write = sent[-1].write
            return stream

        output = io.BytesIO()
        news.session(io.BytesIO(self.group + b'POST\r\n' + data + b'QUIT\r\n'),
                     output.write, settings(post_as=self.sender), connect)
        return output.getvalue(), [s.getvalue() for s in sent]

    def test_post_and_reply(self):
        for refs in (b'', b'References: <thread@example.invalid>\r\n'):
            result, sent = self.exchange(self.headers + refs + self.body)
            self.assertTrue(result.startswith(b'200 '))
            self.assertIn(b'340 Send article\r\n240 ', result)
            self.assertEqual(sent[0], self.group)
            self.assertTrue(sent[1].startswith(b'POST\r\nFrom: reader@example.invalid\r\n'))
            self.assertTrue(sent[1].endswith(self.body))
            self.assertIn(refs, sent[1])
            self.assertNotIn(b'Private Name', sent[1])
            self.assertNotIn(b'cd-online.co.uk', sent[1])

    def test_reject_unsafe_articles(self):
        for headers in [self.headers.replace(b'misc.test', target) for target in
                        (b'other.group', b'misc.test,other.group')] + [
                self.headers + b'Control: cancel <id>\r\n', self.headers + b'Subject: Again\r\n']:
            result, sent = self.exchange(headers + self.body)
            self.assertIn(b'441 ', result)
            self.assertEqual(sent, [self.group])

    def test_refused_or_unknown(self):
        for reply in [b'201 reader\r\n', b'200 ready\r\n440 refused\r\n',
                      b'200 ready\r\n340 send\r\n441 failed\r\n', b'200 ready\r\n340 send\r\n']:
            result, sent = self.exchange(self.headers + self.body, reply)
            self.assertIn(b'441 ', result)
            self.assertNotIn(b'240 ', result)
            self.assertEqual(len(sent), 2)
            if b'340' not in reply:
                self.assertNotIn(b'Subject:', sent[1])
            if reply.endswith(b'340 send\r\n'):
                self.assertIn(b'unknown', result)

    def test_post_requires_selection(self):
        output = io.BytesIO()
        news.session(io.BytesIO(b'POST\r\n'), output.write, settings(post_as=self.sender), self.fail)
        self.assertIn(b'440 ', output.getvalue())

    def test_opt_in_and_links(self):
        for value in (None, '', 'not an address', 'me@test.invalid\r\nBcc: other@test.invalid'):
            if value == '':
                self.assertFalse(settings(post_as=value).post_as)
            else:
                with self.assertRaisesRegex(ValueError, 'post_as'):
                    settings(post_as=value)
        self.assertNotIn(b'post:', news.picker('/news.htm', settings()))
        address = self.sender
        page = news.picker('/news.htm', settings(post_as=address))
        self.assertIn(b'href="post:misc.test"', page)
        self.assertNotIn(address.encode(), page)
        self.assertIn(b'post:comp.sys.cbm', news.picker('/news.htm?group=comp.sys.cbm', settings(post_as=address)))


class NewsSettingsTests(unittest.TestCase):
    def test_required_settings(self):
        with self.assertRaisesRegex(ValueError, 'news'):
            news.Settings.from_config({})
        with open('example.toml', 'rb') as src:
            options = tomllib.load(src)['news']
        for field in ('host', 'group', 'favorites', 'limit', 'post_as'):
            incomplete = options.copy()
            del incomplete[field]
            with self.assertRaisesRegex(ValueError, field):
                news.Settings.from_config({'news': incomplete})

    def test_no_extra_favorites(self):
        page = news.picker('/news.htm', settings(favorites=[], post_as='reader@example.invalid'))
        self.assertNotIn(b'post:', page)

    def test_custom_settings(self):
        from unittest.mock import patch
        settings = news.Settings.from_config({'news': {
            'host': 'news.example.invalid', 'group': r'local[.][a-z]+',
            'favorites': ['local.test'], 'post_as': 'reader@example.invalid', 'limit': 64}})
        self.assertIn(b'post:local.test', news.picker('/news.htm', settings))
        self.assertNotIn(b'misc.test', news.picker('/news.htm', settings))
        self.assertNotIn(b'news:sci.astro', news.picker('/news.htm?group=sci.astro', settings))
        requests = b'GROUP sci.astro\r\nGROUP local.test\r\nPOST\r\nSubject: Test\r\nNewsgroups: local.test\r\n\r\nHi\r\n.\r\n'
        streams = [io.BytesIO(b'200 Ready\r\n211 1 1 1 local.test\r\n'),
                   io.BytesIO(b'200 Ready\r\n340 OK\r\n240 OK\r\n')]
        for stream in streams:
            stream.write = io.BytesIO().write
        output = io.BytesIO()
        with patch('news.connect_news', side_effect=streams) as connect:
            news.session(io.BytesIO(requests), output.write, settings=settings)
        self.assertEqual([c.args for c in connect.call_args_list], [(settings.host,)] * 2)
        self.assertIn(b'500 ', output.getvalue())
        self.assertIn(b'240 ', output.getvalue())

    def test_limit_applies_to_read_and_post(self):
        small = settings(limit=48, post_as='a@test.invalid')
        for command, reply, status in [(b'ARTICLE 1', b'220 OK\r\n', b'400 '),
                                       (b'POST', b'', b'441 ')]:
            data = (b'x' * 25 + b'\r\n') * 2 + b'.\r\n'
            stream = io.BytesIO(b'200 Ready\r\n211 1 1 1 test\r\n' + reply + data)
            stream.write = io.BytesIO().write
            output = io.BytesIO()
            news.session(io.BytesIO(b'GROUP test\r\n' + command + b'\r\n' + data),
                         output.write, small, lambda: stream)
            self.assertIn(status, output.getvalue())

    def test_invalid_config(self):
        for key, value in [('host', 'https://news.example'), ('favorites', 'abc'),
                           ('favorites', ['bad name']), ('group', '['), ('limit', -1),
                           ('limit', True), ('limit', '128 * 1024')]:
            with self.assertRaisesRegex(ValueError, 'news.' + key):
                settings(**{key: value})
        permissive = settings(group='.*')
        self.assertFalse(permissive.valid('bad"><script>'))
