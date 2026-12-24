import io
import unittest

import news


class ReaderTests(unittest.TestCase):
    def exchange(self, request, replies=b''):
        server = io.BytesIO(b'200 Ready\r\n' + replies)
        sent = io.BytesIO()
        server.write = sent.write
        output = io.BytesIO()
        news.session(io.BytesIO(request), output.write, server)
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
                news.session(io.BytesIO(), self.fail, io.BytesIO(banner))
            self.assertNotIn('private detail', str(caught.exception))

    def test_reply_diagnostics(self):
        with self.assertRaisesRegex(OSError, 'GROUP status: peer closed'):
            self.exchange(b'GROUP sci.astro\r\n')
        with self.assertRaisesRegex(OSError, 'XOVER data after .*peer closed'):
            self.exchange(b'XOVER 1-3\r\n', b'224 OK\r\n')
