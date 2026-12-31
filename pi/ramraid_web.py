# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""CD-i RAM RAID pages, redial controls and score reports."""
import re

import dial
import league

RAMRAID_HOME = b"""<html><title>RAM RAID</title><body><center>
<b>RAM RAID</b><br>CD-Online League<p><!--league-->
</center></body></html>\r\n"""

RAMRAID_ERROR = b"""<html><title>RAM RAID</title><body><center>
<b>RAM RAID</b><p>The network game could not connect.<br>
Check the Pi game journal.<p>
<a href="http://10.77.0.1/ram.htm">Back to RAM RAID</a>
</center></body></html>\r\n"""


def report(route, query, session):
    # cdi_maze 0xf22..0x10da. The last check covers only the first 31 bytes.
    rating = None
    if route == '/cgi-bin/gamend.pl' and re.fullmatch(
            r'[0-9]{6}4[0-9][a-zA-Z0-9]{5}27[0-9][a-zA-Z0-9]{5}31[0-9]9[0-9]{11}', query):
        check = 0
        for i, char in enumerate(query[:31]):
            if i in (7, 15, 23) and int(char) != check % 10:
                break
            check ^= ord(char)
        else:
            if int(query[35]) == check % 10:
                rating = query[25:28]
    dial.event('RAM RAID report', route, 'query length', len(query),
               'rating found' if rating else 'no recognised rating')
    if rating and query[8] == 'r':
        return session.report(query)
    message = 'Power rating ' + rating if rating else 'No recognised power rating.'
    return (f'<html><title>RAM RAID Report</title><body><center>'
            f'<b>RAM RAID Report</b><p>{message}<br>Local test only. No score saved.<p>'
            '<a href="http://10.77.0.1/ram.htm">Back to RAM RAID</a>'
            '</center></body></html>\r\n').encode('ascii')


HOME_ROUTES = {'/maze/homepage', '/maze/homepage.html', '/ram.htm', '/maze/cancel.htm'}
REPORT_ROUTES = {'/cgi-bin/gamend.pl', '/cgi-bin/maze/endgame.pl'}
# Cached unranked launch links reopen the league without arming a call.
ROUTES = HOME_ROUTES | REPORT_ROUTES | league.ROUTES | {'/maze/launch.htm', '/maze/neterr.html'}


def handles(route):
    return route in ROUTES or route.startswith('/maze/join/')


def render(session, route, query):
    if route in REPORT_ROUTES:
        return report(route, query, session)
    if route == '/maze/neterr.html':
        dial.event('RAM RAID network error page')
        return RAMRAID_ERROR
    if route == '/maze/cancel.htm':
        dial.take_redial()
        dial.event('RAM RAID redial cancelled')
    dial.event('RAM RAID registration request' if route.startswith('/maze/join/')
               else 'RAM RAID homepage ' + route)
    return session.render(route, query, RAMRAID_HOME)
