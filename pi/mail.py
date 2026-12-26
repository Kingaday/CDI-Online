"""POP3 and SMTP bridge for CD-Online. The gateway supplies the installed configuration."""
from email import policy
from email.errors import MessageError
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate, make_msgid
import hmac
from itertools import islice
import poplib
import quopri
import re
import smtplib
import socketserver
import ssl

import dial

LIMIT = 256 * 1024


def mailbox(cfg, user, password):
    mail = cfg['mail']
    local_user = mail.get('local_user', cfg['local']['user'])
    accepted = dial.matches(user, local_user) or hmac.compare_digest(user, ('h'+local_user).encode('ascii'))
    if not accepted or not hmac.compare_digest(
            password, mail.get('local_password', cfg['local']['password']).encode('ascii')):
        raise PermissionError
    if not mail['host']:
        return None
    remote = poplib.POP3_SSL(mail['host'], 995, timeout=15, context=ssl.create_default_context())
    try:
        remote.user(mail['user'])
        remote.pass_(mail['password'])
        return remote
    except Exception:
        remote.close()
        raise


def mail_for_player(lines, preview=None):
    """Decode the inline plain-text part, including partial TOP responses."""
    if b'' not in lines:
        return lines
    split = lines.index(b'')
    if split + 1 == len(lines):
        return lines
    try:
        msg = BytesParser(policy=policy.default).parsebytes(b'\r\n'.join(lines) + b'\r\n')
        part = msg.get_body(preferencelist=('plain',))
        if part is None:
            dial.event('POP3 no inline plain text')
            return lines
        encoding = str(part.get('Content-Transfer-Encoding', '')).strip().lower()
        payload = part.get_payload(decode=True)
        if payload is None:
            return lines
        # Some messages still contain encoded line breaks after MIME parsing.
        # Require repeated soft-wrapped newlines so literal "=0A" survives.
        residual = len(re.findall(rb'(?im)=0A=\r?$', payload)) >= 2
        if residual:
            payload = quopri.decodestring(payload)
        elif part is msg and encoding not in ('quoted-printable', 'base64'):
            return lines
        elif encoding not in ('', '7bit', '8bit', 'quoted-printable', 'base64'):
            return lines
        if residual:
            try:
                text = payload.decode('utf-8')
            except UnicodeDecodeError:
                text = payload.decode('latin-1')
            dial.event('POP3 decoded residual quoted-printable')
        else:
            text = payload.decode(part.get_content_charset() or 'latin-1', errors='replace')
    except (ValueError, LookupError, RecursionError, MessageError):
        return lines

    # Keep the original sender, subject and folded headers byte-for-byte.
    result = []
    skip = False
    for row in lines[:split]:
        if not row.startswith((b' ', b'\t')):
            skip = row.partition(b':')[0].lower().startswith(b'content-')
        if not skip:
            result.append(row)
    result.extend([b'Content-Type: text/plain; charset=iso-8859-1',
                   b'Content-Transfer-Encoding: 8bit', b''])
    body = text.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '').removesuffix('\n')
    rows = body.encode('latin-1', errors='replace').split(b'\n')
    # Decoding soft breaks can produce lines longer than the original POP3 wire lines.
    chunks = (row[start:start + 998] for row in rows
              for start in range(0, max(1, len(row)), 998))
    result.extend(islice(chunks, preview))
    return result


# Issue 02 selects TOP n 60 instead of RETR when LIST reports >4096.
PLAYER_MAIL_LIMIT = 4096


def mail_size(lines):
    return sum(len(row) + 2 for row in lines)


def short_letter(remote, n, original_size):
    """Only advertise a shorter size if the whole plain text fits."""
    try:
        lines = remote.top(n, 100)[1]
        size = mail_size(lines)
        if size > LIMIT or b'' not in lines:
            return
        if size != original_size:
            # A partial TOP may contain a complete first alternative followed
            # by HTML. Require its next MIME boundary before trusting the text.
            msg = BytesParser(policy=policy.default).parsebytes(b'\r\n'.join(lines))
            if msg.get_content_type() != 'multipart/alternative' or not msg.is_multipart():
                return
            parts = msg.get_payload()
            if (len(parts) < 2 or parts[0].get_content_type() != 'text/plain'
                    or msg.get_body(preferencelist=('plain',)) is not parts[0]):
                return
        rendered = mail_for_player(lines)
        split = rendered.index(b'')
        if rendered is lines:
            msg = BytesParser(policy=policy.default).parsebytes(b'\r\n'.join(lines))
            if msg.get_content_type() != 'text/plain':
                return
        # Modern transit and signature headers alone can exceed the player limit.
        compact = []
        keep = False
        for row in rendered[:split]:
            if not row.startswith((b' ', b'\t')):
                keep = row.partition(b':')[0].lower() in (
                    b'from', b'to', b'cc', b'reply-to', b'date', b'subject', b'message-id',
                    b'in-reply-to', b'references', b'mime-version', b'content-type',
                    b'content-transfer-encoding')
            if keep:
                compact.append(row)
        compact.extend(rendered[split:])
        if mail_size(compact) <= PLAYER_MAIL_LIMIT:
            return compact
    except (poplib.error_proto, ValueError, LookupError, RecursionError, MessageError):
        return


def pop_session(stream, write, cfg):
    def send(data):
        write(data+b'\r\n')
    # Bound speculative TOP requests and keep compact copies for this login only.
    letters = {}
    checked = set()

    def listed_size(n, size):
        if (PLAYER_MAIL_LIMIT < size <= LIMIT and n not in checked and len(checked) < 8):
            checked.add(n)
            letter = short_letter(remote, n, size)
            if letter is not None:
                letters[n] = letter
                dial.event('POP3 compact letter', size, 'to', mail_size(letter), 'bytes')
        return mail_size(letters[n]) if n in letters else size

    user = remote = None
    ready = False
    send(b'+OK CD-i')
    try:
        while True:
            raw = stream.readline(513)
            if not raw or len(raw) > 512 or not raw.endswith(b'\n'):
                return
            cmd, _, arg = raw.rstrip(b'\r\n').partition(b' ')
            cmd = cmd.upper()
            if cmd == b'QUIT':
                send(b'+OK bye')
                return
            if not ready:
                if cmd == b'USER' and arg:
                    user = arg
                    send(b'+OK')
                elif cmd == b'PASS' and user:
                    remote = mailbox(cfg, user, arg)
                    ready = True
                    send(b'+OK')
                else:
                    send(b'-ERR login required')
                continue
            if cmd == b'STAT':
                count, total = remote.stat() if remote else (0,0)
                send(b'+OK %d %d' % (count,total))
            elif cmd == b'LIST' and not arg:
                lines = remote.list()[1] if remote else []
                send(b'+OK %d messages' % len(lines))
                for item in lines:
                    n, size = map(int, item.split()[:2])
                    send(b'%d %d' % (n, listed_size(n, size)))
                send(b'.')
            elif cmd in (b'TOP',b'RETR',b'LIST') and remote:
                args = arg.split()
                if len(args) != (2 if cmd == b'TOP' else 1) or not all(a.isdigit() for a in args):
                    send(b'-ERR arguments')
                    continue
                n = int(args[0])
                if not n:
                    send(b'-ERR number')
                    continue
                original = int(remote.list(n).split()[2]) if n not in letters else 0
                if cmd == b'LIST':
                    send(b'+OK %d %d' % (n, listed_size(n, original)))
                    continue
                preview = None
                if n in letters:
                    lines = letters[n]
                    if cmd == b'TOP':
                        lines = lines[:lines.index(b'') + 1 + min(int(args[1]), 100)]
                elif cmd == b'TOP':
                    preview = min(int(args[1]), 100)
                    lines = remote.top(n, preview)[1]
                elif original <= LIMIT:
                    lines = remote.retr(n)[1]
                else:
                    send(b'-ERR message too large')
                    continue
                if mail_size(lines) > LIMIT:
                    send(b'-ERR message too large')
                    continue
                if n not in letters:
                    lines = mail_for_player(lines, preview)
                size = mail_size(lines)
                if size > LIMIT:
                    send(b'-ERR message too large')
                    continue
                markers = sum(b'=0A=' in row.upper() for row in lines)
                dial.event('POP3', cmd.decode('ascii'), size, 'bytes, encoded line markers:', markers)
                send(b'+OK %d octets' % size)
                for s in lines:
                    send(b'.'+s if s.startswith(b'.') else s)
                send(b'.')
            elif cmd in (b'NOOP', b'RSET'):
                send(b'+OK')
            else:
                send(b'-ERR read only or unavailable')
    except (OSError, ValueError, poplib.error_proto) as err:
        dial.event('Mailbox error', type(err).__name__)
        send(b'-ERR mailbox unavailable')
    finally:
        if remote:
            remote.close()  # never commit deletions


class Mail(socketserver.StreamRequestHandler):
    timeout = 90

    def handle(self):
        dial.event('POP3 connection')
        pop_session(self.rfile, self.wfile.write, self.server.cfg)


def mailbox_address(value):
    """One ASCII mailbox, without display names, routing or SMTP options."""
    if not isinstance(value, str) or not value.isascii() or len(value) > 254:
        return False
    local, _, domain = value.partition('@')
    return (len(local) <= 64 and '.' in domain
            and re.fullmatch(r"[a-zA-Z0-9_+%'=-]+(?:[.][a-zA-Z0-9_+%'=-]+)*", local)
            and all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
                    for label in domain.split('.')))


def smtp_configured(cfg):
    host = cfg.get('smtp_host')
    return bool(isinstance(host, str) and re.fullmatch(r'[A-Za-z0-9.-]+', host)
                and mailbox_address(cfg.get('user')) and cfg.get('password'))


def smtp_login(cfg):
    server = smtplib.SMTP_SSL(cfg['smtp_host'], 465, timeout=15,
                              context=ssl.create_default_context())
    try:
        server.login(cfg['user'], cfg['password'])
    except Exception:
        server.close()
        raise
    return server


def smtp_error(stage, err):
    # Provider error text can contain mailbox addresses. Log only the code.
    code = getattr(err, 'smtp_code', None)
    if isinstance(err, smtplib.SMTPRecipientsRefused):
        code = next(iter(err.recipients.values()))[0]
    dial.event('SMTP', stage, type(err).__name__, code or 'no status')
    return code


def check_smtp(cfg):
    if not smtp_configured(cfg):
        print('Set smtp_host, user (full email address) and password under [mail]')
        return 1
    try:
        server = smtp_login(cfg)
    except (OSError, ValueError) as err:
        smtp_error('login failed', err)
        return 1
    server.close()
    print('SMTP TLS login OK. No message sent.')
    return 0


def outgoing_message(data, sender, recipient):
    # Issue 02 emits X-Sender, To and From using its obsolete account.
    # Construct fresh headers and take the sole target from the envelope.
    headers, sep, body = data.partition(b'\r\n\r\n')
    if not sep or b'\x00' in data:
        raise ValueError('Malformed message')
    subject = None
    for row in headers.split(b'\r\n'):
        key, colon, value = row.partition(b':')
        if not colon:
            raise ValueError('Malformed header')
        if key.lower() == b'subject':
            if subject is not None:
                raise ValueError('Duplicate subject')
            subject = value.strip().decode('latin-1')
        if key.lower() == b'content-type' and value.split(b';')[0].strip().lower() != b'text/plain':
            raise ValueError('Only plain text supported')
    msg = EmailMessage(policy=policy.SMTP)
    msg['From'] = sender
    msg['To'] = recipient
    msg['Subject'] = subject or ''
    msg['Date'] = formatdate(usegmt=True)
    msg['Message-ID'] = make_msgid(domain=sender.split('@')[1])
    msg.set_content(body.decode('latin-1'), charset='utf-8', cte='quoted-printable')
    return msg


def submit(cfg, recipient, data):
    try:
        msg = outgoing_message(data, cfg['user'], recipient)
    except (ValueError, MessageError):
        return b'554 Invalid plain text message'
    try:
        server = smtp_login(cfg)
    except (OSError, ValueError) as err:
        smtp_error('login failed', err)
        return b'451 Provider login unavailable'
    try:
        # Never retry automatically. A lost final reply can mean acceptance.
        server.send_message(msg, from_addr=cfg['user'], to_addrs=[recipient])
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused) as err:
        code = smtp_error('submission refused', err)
        if code and 500 <= code < 600:
            return b'550 Provider rejected message'
        return b'451 Provider temporarily unavailable'
    except (OSError, ValueError) as err:
        smtp_error('outcome unknown', err)
        return b'451 Outcome unknown, check before retrying'
    finally:
        server.close()
    dial.event('SMTP provider accepted message')
    return b'250 Message accepted'


def smtp_session(stream, write, cfg):
    def reply(status):
        write(status + b'\r\n')

    if not smtp_configured(cfg):
        reply(b'421 Sending disabled')
        return
    reply(b'220 CD-i mail ready')
    greeted = started = False
    recipient = None
    while True:
        raw = stream.readline(513)
        if not raw:
            return
        if len(raw) > 512 or not raw.endswith(b'\n'):
            reply(b'500 Invalid command')
            return
        command, _, arg = raw.rstrip(b'\r\n').partition(b' ')
        command = command.upper()
        if command == b'QUIT':
            reply(b'221 Bye')
            return
        if command in (b'HELO', b'EHLO', b'RSET'):
            greeted = greeted or command != b'RSET'
            started = False
            recipient = None
            reply(b'250 OK')
        elif command == b'NOOP':
            reply(b'250 OK')
        elif command == b'MAIL':
            if not greeted or started:
                reply(b'503 Bad command sequence')
            elif not re.fullmatch(rb'FROM:\s*<[^<>\r\n]*>', arg, re.I):
                reply(b'501 Invalid sender')
            else:
                started = True
                reply(b'250 Sender OK')
        elif command == b'RCPT' and started:
            match = re.fullmatch(rb'TO:\s*<([^<>]+)>', arg, re.I)
            address = match[1].decode('ascii', 'replace') if match else ''
            if recipient:
                reply(b'552 Only one recipient supported')
            elif not mailbox_address(address):
                reply(b'501 Invalid recipient')
            else:
                recipient = address
                reply(b'250 Recipient OK')
        elif command == b'DATA' and recipient and not arg:
            dial.event('SMTP receiving message')
            reply(b'354 End with a single dot')
            data = bytearray()
            while True:
                row = stream.readline(1002)
                if not row:
                    return
                if row == b'.\r\n':
                    break
                if (len(row) > 1001 or len(data) + len(row) > LIMIT
                        or not row.endswith(b'\r\n')):
                    reply(b'552 Invalid or oversized message')
                    return
                data.extend(row[1:] if row.startswith(b'..') else row)
            result = submit(cfg, recipient, bytes(data))
            started = False
            recipient = None
            reply(result)
        elif command in (b'RCPT', b'DATA'):
            reply(b'503 Bad command sequence')
        else:
            reply(b'502 Unsupported command')


class SMTP(socketserver.StreamRequestHandler):
    timeout = 120

    def handle(self):
        dial.event('SMTP connection')
        try:
            smtp_session(self.rfile, self.wfile.write, self.server.cfg['mail'])
        except OSError as err:
            dial.event('SMTP player disconnected', type(err).__name__)
