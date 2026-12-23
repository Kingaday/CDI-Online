"""One private RD02-D400 call. Run from the installed systemd unit."""
import os
import subprocess
import sys
import tomllib
import dial


def negotiate(port, cfg):
    # pppd inherits the already connected tty. Do not reopen it or cycle DTR.
    command = [
        '/usr/sbin/pppd', 'nodetach', 'nopersist', 'logfd', '2',
        'ifname', 'cdi0', '10.77.0.1:10.77.0.2',
        'modem', 'nocrtscts', 'noauth', 'nodefaultroute', 'noproxyarp',
        'noipv6', 'noccp', 'novj', 'noaccomp', 'nopcomp',
        'default-asyncmap', 'mtu', '576', 'mru', '576',
        'lcp-echo-interval', '0', 'lcp-echo-failure', '0',
        'lcp-max-configure', '12', 'ipcp-max-configure', '12',
    ]
    if cfg['modem'].get('ppp_debug', False):
        command.append('debug')
    port.flush()
    dial.event('Text login accepted. Starting PPP negotiation on cdi0')
    result = subprocess.run(command, stdin=port.fileno(), check=False)
    dial.event('pppd exit status', result.returncode)
    if result.returncode:
        raise SystemExit(result.returncode)


def main():
    if os.getuid() != 0:
        raise SystemExit('Use the cdi-ppp service')
    config = '/etc/cdi.toml'
    with open(config,'rb') as f:
        cfg = tomllib.load(f)
    if cfg['local']['password'] in ('','CHANGE_ME') or not cfg['local']['user']:
        raise SystemExit('Set a local ID and password')
    if not os.access('/usr/sbin/pppd', os.X_OK):
        raise SystemExit('Install the ppp package')
    # The Internet-facing client and legacy servers run without root privileges.
    with subprocess.Popen([sys.executable, '-u', '/opt/cdi/gateway.py', config, '--serve'],
                          user='cdi', group='cdi', extra_groups=[], stdout=subprocess.PIPE,
                          text=True) as services:
        try:
            if services.stdout.readline().strip() != 'ready':
                raise RuntimeError('Gateway services failed to bind')
            dial.call(cfg, handoff=negotiate)
        finally:
            services.terminate()


if __name__ == '__main__':
    main()
