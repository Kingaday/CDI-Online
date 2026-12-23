"""Run as cdi before starting either modem service. Never dial or answer."""
import json
from pathlib import Path
import subprocess
import sys
import tomllib

import dial


def checks(cfg, routes):
    local = cfg['local']
    if not local['user'].isascii() or not local['user'].isdigit():
        yield 'Use a numeric subscriber ID for the Version 2 Aberdeen test.'
    password = local['password']
    if password in ('', 'CHANGE_ME') or not password.isascii() or not password.isprintable():
        yield 'Choose a printable local ASCII password in /etc/cdi.toml.'
    if cfg['modem']['answer'] == 'tone' and cfg['modem']['baud'] < 115200:
        yield 'Set 115200 baud for the RD02-D400 voice mode.'
    for route in routes:
        if route.get('dev') == 'cdi0' or route.get('type') == 'local' or (
                route.get('dev') and not route.get('gateway')):
            yield 'Address conflict: check existing routes to 10.77.0.1 and 10.77.0.2.'
            break


def main():
    import serial.tools.list_ports
    with open('/etc/cdi.toml','rb') as src:
        cfg = tomllib.load(src)
    if sys.platform != 'linux':
        raise SystemExit('Run this check on the Pi.')
    for path in ('/sys/class/net/cdi0','/run/cdi-gateway.active'):
        if Path(path).exists():
            raise SystemExit('Stop the gateway before probing.')
    if not Path('/dev/net/tun').is_char_device():
        raise SystemExit('Missing /dev/net/tun. Try sudo modprobe tun and repeat the check.')
    routes = []
    for ip in ('10.77.0.1','10.77.0.2'):
        result = subprocess.run(['/usr/sbin/ip','-j','route','get',ip],capture_output=True)
        if result.returncode == 0:
            routes.extend(json.loads(result.stdout))
        else:
            print('Could not verify the route to', ip, 'while offline.')
    errors = list(checks(cfg,routes))
    if errors:
        raise SystemExit('\n'.join(errors))
    device = Path(cfg['modem']['device'])
    ports = serial.tools.list_ports.comports()
    if not any(Path(p.device).resolve() == device.resolve() for p in ports):
        raise SystemExit('Check modem device. Serial ports found: '+', '.join(p.device for p in ports))
    print('SLIP prerequisites checked. Testing AT commands on',device)
    dial.call(cfg,probe=True)


if __name__ == '__main__':
    main()
