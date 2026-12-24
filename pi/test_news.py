from contextlib import nullcontext
import io
import unittest

import news


class ReaderTests(unittest.TestCase):
    def exchange(self, request, replies=b''):
        sent = io.BytesIO()
        output = io.BytesIO()

        def connect():
            server = io.BytesIO(b'200 Ready\r\n' + replies)
            server.write = sent.write
            return server

        news.session(io.BytesIO(request), output.write, connect)
        return output.getvalue(), sent.getvalue()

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
        self.assertNotIn(b'<script>', news.picker('/news.htm?group=%3Cscript%3E'))

    def test_long_article_line(self):
        article = b'220 3 <id>\r\n\r\n' + b'x' * 9000 + b'\r\n.\r\n'
        result, _ = self.exchange(b'ARTICLE 3\r\n', article)
        self.assertIn(article, result)

    def test_greeting_diagnostics(self):
        for banner, reason in [(b'', 'peer closed'), (b'400 private detail\r\n', 'status 400'),
                               (b'bad\n', 'missing CRLF'), (b'x' * 8193, 'exceeds')]:
            with self.assertRaisesRegex(OSError, 'Mixmin greeting.*' + reason) as caught:
                news.session(io.BytesIO(b'GROUP sci.astro\r\n'), io.BytesIO().write,
                             lambda: nullcontext(io.BytesIO(banner)))
            self.assertNotIn('private detail', str(caught.exception))

    def test_reply_diagnostics(self):
        with self.assertRaisesRegex(OSError, 'GROUP status: peer closed'):
            self.exchange(b'GROUP sci.astro\r\n')
        with self.assertRaisesRegex(OSError, 'XOVER data after .*peer closed'):
            self.exchange(b'XOVER 1-3\r\n', b'224 OK\r\n')

    def test_local_greeting_without_upstream(self):
        output = io.BytesIO()
        news.session(io.BytesIO(b'MODE READER\r\nQUIT\r\n'), output.write, self.fail)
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
        news.session(io.BytesIO(commands), output.write, lambda: nullcontext(next(servers)))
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
