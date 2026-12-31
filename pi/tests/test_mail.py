# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""SMTP and POP3 sessions and CD-i message rendering, using simulated mailboxes."""
import io
import unittest
from unittest.mock import Mock, call, patch

import mail


class MailSessionTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {
            'mail': {'host': 'pop.example.org', 'user': 'remote', 'password': 'secret'},
        }

    def test_pop_logs_omit_mailbox_and_message_sizes(self):
        with patch('mail.poplib.POP3_SSL') as tls, patch('sys.stdout', new_callable=io.StringIO) as log:
            remote = tls.return_value
            remote.list.side_effect = [(b'+OK', [b'1 2347'], 8), b'+OK 1 2347']
            remote.retr.return_value = (b'+OK', [b'private letter'], 16)
            commands = b'USER player\r\nPASS secret\r\nLIST\r\nRETR 1\r\nQUIT\r\n'
            mail.pop_session(io.BytesIO(commands), io.BytesIO().write, self.cfg)
        self.assertIn('POP3 LIST\n', log.getvalue())
        self.assertIn('POP3 RETR\n', log.getvalue())
        for private in ('private letter', 'secret', '2347', 'bytes'):
            self.assertNotIn(private, log.getvalue())

    def test_pop3_session(self):
        with patch('mail.poplib.POP3_SSL') as tls:
            remote = tls.return_value
            remote.stat.return_value = (1, 35)
            remote.list.return_value = b'+OK 1 35'
            remote.top.return_value = remote.retr.return_value = (b'+OK', [b'.dot'], 6)
            output = io.BytesIO()
            commands = (b'USER cdo12345\r\nPASS local\r\nSTAT\r\nTOP 1 60\r\n'
                        b'RETR 1\r\nDELE 1\r\nQUIT\r\n')
            mail.pop_session(io.BytesIO(commands), output.write, self.cfg)
            self.assertEqual(tls.call_args.args, ('pop.example.org', 995))
            self.assertTrue(tls.call_args.kwargs['context'].check_hostname)
            remote.pass_.assert_called_once_with('secret')
            remote.dele.assert_called_once_with(1)
            remote.quit.assert_called_once_with()
            self.assertEqual(output.getvalue().count(b'..dot\r\n'), 2)
            self.assertNotIn(b'-ERR', output.getvalue())
            self.assertNotIn(b'secret', output.getvalue())

    def test_player_values_never_reach_provider(self):
        for login in (b'USER anyone\r\nPASS anything\r\n', b'USER\r\nPASS\r\n'):
            with self.subTest(login=login), patch('mail.poplib.POP3_SSL') as tls:
                output = io.BytesIO()
                mail.pop_session(io.BytesIO(login + b'QUIT\r\n'), output.write, self.cfg)
                tls.return_value.user.assert_called_once_with('remote')
                tls.return_value.pass_.assert_called_once_with('secret')
                self.assertNotIn(b'-ERR', output.getvalue())

    def test_incomplete_exchange_never_contacts_provider(self):
        with patch('mail.poplib.POP3_SSL') as tls:
            output = io.BytesIO()
            commands = b'PASS anything\r\nUSER anyone\r\nDELE 1\r\nQUIT\r\n'
            mail.pop_session(io.BytesIO(commands), output.write, self.cfg)
            tls.assert_not_called()
            self.assertEqual(output.getvalue().count(b'-ERR login required'), 2)

    def test_provider_rejection_closes_connection(self):
        with patch('mail.poplib.POP3_SSL') as tls:
            tls.return_value.pass_.side_effect = mail.poplib.error_proto('denied')
            output = io.BytesIO()
            commands = b'USER anyone\r\nPASS anything\r\nDELE 1\r\nQUIT\r\n'
            mail.pop_session(io.BytesIO(commands), output.write, self.cfg)
            tls.return_value.close.assert_called_once_with()
            tls.return_value.dele.assert_not_called()
            self.assertIn(b'-ERR mailbox unavailable', output.getvalue())

    def test_empty_mailbox_no_provider(self):
        self.cfg = {'mail': {'host': ''}}
        with patch('mail.poplib.POP3_SSL') as tls:
            output = io.BytesIO()
            commands = b'USER cdo12345\r\nPASS local\r\nSTAT\r\nLIST\r\nDELE 1\r\nQUIT\r\n'
            mail.pop_session(io.BytesIO(commands), output.write, self.cfg)
            tls.assert_not_called()
            self.assertIn(b'+OK 0 0\r\n+OK 0 messages\r\n.\r\n-ERR', output.getvalue())


class ServerDeletionTests(unittest.TestCase):
    def setUp(self):
        self.remote = Mock()

    def exchange(self, commands):
        output = io.BytesIO()
        with patch('mail.mailbox', return_value=self.remote):
            mail.pop_session(io.BytesIO(b'USER u\r\nPASS p\r\n' + commands), output.write, {})
        return output.getvalue()

    def test_multiple_deletions_commit_only_on_quit(self):
        result = self.exchange(b'DELE 3\r\nDELE 1\r\nQUIT\r\n')
        self.assertTrue(result.endswith(b'+OK\r\n+OK\r\n+OK bye\r\n'))
        self.assertEqual(self.remote.method_calls, [call.dele(3), call.dele(1), call.quit()])

    def test_disconnect_without_quit(self):
        self.exchange(b'DELE 2\r\n')
        self.assertEqual(self.remote.method_calls, [call.dele(2), call.close()])

    def test_reset_restores_access(self):
        self.remote.list.return_value = b'+OK 1 200'
        result = self.exchange(b'DELE 1\r\nLIST 1\r\nRSET\r\nLIST 1\r\nQUIT\r\n')
        self.assertIn(b'-ERR number\r\n+OK\r\n+OK 1 200', result)
        self.assertEqual(self.remote.method_calls, [call.dele(1), call.rset(), call.list(1), call.close()])

    def test_bad_numbers_and_duplicates(self):
        result = self.exchange(b'DELE 0\r\nDELE -2\r\nDELE 1 2\r\nDELE 1\r\nDELE 1\r\nQUIT bad\r\n')
        self.assertEqual(result.count(b'-ERR'), 5)
        self.remote.dele.assert_called_once_with(1)
        self.remote.quit.assert_not_called()

    def test_provider_rejection(self):
        self.remote.dele.side_effect = mail.poplib.error_proto('refused')
        result = self.exchange(b'DELE 2\r\nQUIT\r\n')
        self.assertIn(b'-ERR deletion refused', result)
        self.remote.quit.assert_not_called()

    def test_no_success_or_retry_on_lost_confirmation(self):
        self.remote.quit.side_effect = OSError('disconnected')
        result = self.exchange(b'DELE 1\r\nQUIT\r\n')
        self.assertIn(b'-ERR deletion not confirmed', result)
        self.assertNotIn(b'+OK bye', result)
        self.remote.quit.assert_called_once_with()
        self.remote.dele.assert_called_once_with(1)


class MailRenderingTests(unittest.TestCase):
    def test_eclipso_style_preview_and_full(self):
        rows = [b'From: user@example.org', b'Subject: Test', b'Content-Type: text/plain;',
                b' charset=utf-8', b'Content-Transfer-Encoding: quoted-printable', b'',
                b'Hello=0A=', b'caf=C3=A9=0A=', b'.dot=3D']
        with patch('mail.mailbox') as mailbox:
            remote = mailbox.return_value
            remote.list.return_value = b'+OK 1 200'
            remote.top.return_value = remote.retr.return_value = (b'+OK', rows, 200)
            output = io.BytesIO()
            mail.pop_session(io.BytesIO(b'USER u\r\nPASS p\r\nTOP 1 2\r\nRETR 1\r\nQUIT\r\n'),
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
        self.assertEqual(mail.mail_for_player(rows)[-2:], [b'one', b'two'])
        rows += [b'--xyz', b'Content-Type: text/html', b'', b'<b>Duplicate</b>', b'--xyz--']
        self.assertEqual(mail.mail_for_player(rows)[-2:], [b'one', b'two'])

    def test_unencoded_literal_or_unknown_charset(self):
        rows = [b'Subject: Literal', b'', b'Keep =0A=']
        self.assertEqual(mail.mail_for_player(rows), rows)
        rows[:0] = [b'Content-Type: text/plain; charset=unknown123',
                    b'Content-Transfer-Encoding: quoted-printable']
        self.assertEqual(mail.mail_for_player(rows), rows)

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
            result = mail.mail_for_player(headers + wire)
            self.assertEqual(result[result.index(b'') + 1:], expected)
            self.assertEqual(mail.mail_for_player(headers + wire, 2)[-2:], expected[:2])

    def test_no_decoding_of_header_or_lone_marker(self):
        rows = [b'Subject: =0A=', b'', b'Literal =0A=', b'Keep =E9']
        self.assertEqual(mail.mail_for_player(rows), rows)

    def test_short_letter_list_and_retr_agree(self):
        rows = [b'From: Test', b'Subject: Hello', b'X-Transit: hidden', b' folded',
                b'Content-Type: multipart/alternative; boundary=xyz', b'', b'--xyz',
                b'Content-Type: text/plain', b'Content-Transfer-Encoding: quoted-printable',
                b'', b'Greetings from Belgium.', b'--xyz', b'Content-Type: text/html', b'', b'<html>']
        with patch('mail.mailbox') as mailbox:
            remote = mailbox.return_value
            remote.list.return_value = (b'+OK', [b'1 45126'], 9)
            remote.top.return_value = (b'+OK', rows, 0)
            output = io.BytesIO()
            mail.pop_session(io.BytesIO(b'USER u\r\nPASS p\r\nLIST\r\nLIST 1\r\nRETR 1\r\nQUIT\r\n'),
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
        self.assertIsNone(mail.short_letter(remote, 1, 5000))
        rows = [b'Received: ' + b'x' * 800] * 6 + rows
        remote.top.return_value = (b'+OK', rows, 0)
        self.assertEqual(mail.short_letter(remote, 1, mail.mail_size(rows)), rows[-3:])
        rows += [b'y' * 800] * 6
        self.assertIsNone(mail.short_letter(remote, 1, mail.mail_size(rows)))

    def test_compact_folded_reply_address(self):
        rows = [b'From: "A very long name"', b' <sender@example.org>',
                b'Reply-To: Jane <reply@example.org>', b'Subject: Hello', b'', b'Test']
        self.assertEqual(mail.compact_headers(rows), [
            b'From: sender@example.org', b'Reply-To: reply@example.org',
            b'Subject: Hello', b'', b'Test'])

    def test_long_preamble(self):
        headers = [b'Content-Type: multipart/mixed; boundary=b', b'']
        rows = headers + [b'x'*50] * 100
        full = rows + [b'--b', b'Content-Type: text/plain', b'', b'Hi', b'--b--']
        remote = Mock()
        remote.top.side_effect = [(b'+OK', rows, 0), (b'+OK', full, 0)]
        result = mail.short_letter(remote, 1, mail.mail_size(full))
        self.assertEqual(result[-1], b'Hi')
        self.assertLess(mail.mail_size(result), 4096)

    def test_base64_body(self):
        rows = [b'Content-Transfer-Encoding: base64', b'', b'SGVsbG8K']
        self.assertEqual(mail.mail_for_player(rows)[-1], b'Hello')


class SendingTests(unittest.TestCase):
    cfg = {'smtp_host': 'smtp.example.org', 'user': 'real@example.org', 'password': 'secret'}
    envelope = (b'HELO old.host\r\nRSET\r\nMAIL FROM:<cdo12345@cd-online.co.uk>\r\n'
                b'RCPT TO:<test+tag@example.net>\r\n')
    data = (b'DATA\r\nX-Sender: cdo12345@cd-online.co.uk (CD-i)\r\n'
            b'Mime-Version: 1.0\r\nContent-Type: text/plain; charset="us-ascii"\r\n'
            b'To: ignored@example.net\r\nFrom: old@example.net\r\nSubject: Caf\xe9\r\n'
            b'X-Mailer: <CD-Online CDi 0.9>\r\n\r\nHello\r\n..dot\r\n.\r\n')

    def setUp(self):
        patcher = patch('mail.smtplib.SMTP_SSL')
        self.tls = patcher.start()
        self.addCleanup(patcher.stop)
        self.server = self.tls.return_value

    def exchange(self, request, cfg=None):
        output = io.BytesIO()
        with patch('sys.stdout', new_callable=io.StringIO) as log:
            mail.smtp_session(io.BytesIO(request), output.write, self.cfg if cfg is None else cfg)
        for private in ('secret', 'test+tag', 'real@example', 'Hello', 'old.host'):
            self.assertNotIn(private, log.getvalue())
        return output.getvalue()

    def test_issue02(self):
        result = self.exchange(self.envelope + self.data + b'QUIT\r\n')
        self.assertEqual([x[:4] for x in result.splitlines()],
                         [b'220 ', b'250 ', b'250 ', b'250 ', b'250 ', b'354 ', b'250 ', b'221 '])
        self.assertEqual(self.tls.call_args.args, ('smtp.example.org', 465))
        self.assertTrue(self.tls.call_args.kwargs['context'].check_hostname)
        self.server.login.assert_called_once_with('real@example.org', 'secret')
        self.server.send_message.assert_called_once()
        args, kwargs = self.server.send_message.call_args
        self.assertEqual(kwargs, {'from_addr': 'real@example.org', 'to_addrs': ['test+tag@example.net']})
        msg = args[0]
        self.assertEqual(str(msg['Subject']), 'Café')
        self.assertEqual(str(msg['From']), 'real@example.org')
        self.assertEqual(str(msg['To']), 'test+tag@example.net')
        self.assertEqual(msg.get_content().splitlines(), ['Hello', '.dot'])
        self.assertNotIn(b'cd-online.co.uk', msg.as_bytes())
        self.server.close.assert_called_once()

    def test_display_name_in_reply(self):
        envelope = self.envelope.replace(b'<test+tag@example.net>', b'<Jane <test+tag@example.net>>')
        result = self.exchange(envelope + self.data)
        self.assertIn(b'250 Message accepted', result)
        self.assertEqual(self.server.send_message.call_args.kwargs['to_addrs'], ['test+tag@example.net'])

    def test_ambiguous_reply_refused(self):
        envelope = self.envelope.replace(b'<test+tag@example.net>', b'<a@test.org,b@test.org>')
        self.assertIn(b'501 Invalid recipient', self.exchange(envelope + self.data))
        self.tls.assert_not_called()

    def test_check_only(self):
        self.assertEqual(mail.check_smtp(self.cfg), 0)
        self.server.send_message.assert_not_called()
        self.server.close.assert_called_once()

    def test_no_submission(self):
        self.assertIn(b'421 ', self.exchange(self.envelope, {}))
        self.assertIn(b'503 ', self.exchange(self.envelope + b'RSET\r\nDATA\r\n'))
        self.assertIn(b'501 ', self.exchange(self.envelope.replace(b'test+tag@', b'x,y@')))
        self.assertIn(b'552 ', self.exchange(self.envelope + b'RCPT TO:<b@example.net>\r\n'))
        self.assertIn(b'552 ', self.exchange(self.envelope + b'DATA\r\n' + b'x'*1002))
        self.assertIn(b'554 ', self.exchange(self.envelope + b'DATA\r\ninvalid\r\n.\r\n'))
        self.exchange(self.envelope + self.data[:-3])
        self.tls.assert_not_called()

    def test_login_refused(self):
        self.server.login.side_effect = mail.smtplib.SMTPAuthenticationError(535, b'secret')
        self.assertIn(b'451 ', self.exchange(self.envelope + self.data))
        self.server.send_message.assert_not_called()
        self.server.close.assert_called_once()

    def test_delivery_refused(self):
        self.server.send_message.side_effect = mail.smtplib.SMTPRecipientsRefused(
            {'test+tag@example.net': (550, b'unknown')})
        self.assertIn(b'550 ', self.exchange(self.envelope + self.data))

    def test_disconnect_no_replay(self):
        self.server.send_message.side_effect = mail.smtplib.SMTPServerDisconnected('lost')
        self.assertIn(b'451 Outcome unknown', self.exchange(self.envelope + self.data))
        self.server.send_message.assert_called_once()


if __name__ == '__main__':
    unittest.main()
