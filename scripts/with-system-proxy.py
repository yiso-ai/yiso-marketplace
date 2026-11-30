"""Run one command with existing system HTTP proxies, without changing settings.

Useful when a CLI ignores macOS system proxy configuration. Existing explicit
HTTP_PROXY/HTTPS_PROXY values take precedence. Proxy URLs and credentials are
never printed; the command receives them only in its process environment.
"""
import os
import sys
import urllib.request

if __name__ == '__main__':
    command = sys.argv[1:]
    if command and command[0] == '--':
        command = command[1:]
    if not command:
        raise SystemExit('Usage: python3 scripts/with-system-proxy.py <command> [args...]')
    environment = os.environ.copy()
    for protocol, value in urllib.request.getproxies().items():
        key = protocol.upper() + '_PROXY'
        if protocol in ('http', 'https', 'no') and not environment.get(key):
            environment[key] = value
    os.execvpe(command[0], command, environment)
