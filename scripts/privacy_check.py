#!/usr/bin/env python3
"""Fail closed on personal paths, emails, credentials, OAuth IDs, and private IPs."""
import argparse
import hashlib
import ipaddress
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

COMMIT_IDENTITY = 'Yiso Maintainers <maintainers@users.noreply.github.com>'
GITHUB_PAGES_IPV4 = {
    '185.199.108.153',
    '185.199.109.153',
    '185.199.110.153',
    '185.199.111.153',
}
PUBLIC_IPV4_RE = re.compile(r'(?<![\d.vV])(\d{1,3}(?:\\?\.\d{1,3}){3})(?![\d.])')


def git(*args):
    return subprocess.check_output(['git', *args])


def normalize(value):
    return unicodedata.normalize('NFKC', value).casefold()


def has_disallowed_public_ipv4(text):
    for match in PUBLIC_IPV4_RE.finditer(text):
        candidate = match.group(1).replace('\\.', '.')
        if candidate in GITHUB_PAGES_IPV4:
            continue
        try:
            addr = ipaddress.IPv4Address(candidate)
        except ValueError:
            continue
        if addr.is_global and not addr.is_multicast and not addr.is_reserved:
            return True
    return False


def findings(raw):
    text = normalize(raw.decode('utf-8', 'replace'))
    found = set()
    if re.search(r'/users/(?!developer(?:/|\b)|example(?:/|\b))[a-z0-9_.-]+', text):
        found.add('personal-home-path')
    if re.search(r'[a-z0-9._%+-]+@(gmail|outlook|hotmail|qq|163|126)\.com\b|[a-z0-9._%+-]+@[^\s<>]+\.local\b', text):
        found.add('personal-email-or-host')
    if re.search(r'-----begin (?:rsa |ec |openssh )?private key-----|\b(?:gbm_|gbrain_)[a-z0-9_-]{28,}|\bsk-[a-z0-9]{24,}\b', text):
        found.add('private-credential')
    if has_disallowed_public_ipv4(text):
        found.add('concrete-public-ip')
    for value in re.findall(r'\boauth_[a-f0-9]{32}\b|\b(?:images|member|public-image)-[a-f0-9]{20,64}\b', text):
        suffix = value.split('_', 1)[-1] if value.startswith('oauth_') else value.rsplit('-', 1)[-1]
        if len(set(suffix)) > 1:
            found.add('concrete-personal-account-id')
    return sorted(found)


def check_author():
    problems = []
    for kind in ('AUTHOR', 'COMMITTER'):
        raw = git('var', 'GIT_' + kind + '_IDENT').decode().strip()
        identity = raw.rsplit('>', 1)[0] + '>'
        if identity != COMMIT_IDENTITY:
            problems.append('non-anonymous-' + kind.lower())
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--staged', action='store_true')
    mode.add_argument('--all', action='store_true')
    mode.add_argument('--message-file', type=Path)
    args = parser.parse_args(argv)
    problems = []
    if args.message_file:
        issues = findings(args.message_file.read_bytes())
        if issues:
            problems.append(('commit-message', issues))
    else:
        staged = args.staged or not args.all
        names = (git('diff', '--cached', '--name-only', '--diff-filter=ACMR', '-z') if staged else git('ls-files', '-z')).split(b'\x00')
        for raw_path in names:
            if not raw_path:
                continue
            path = raw_path.decode()
            issues = findings(raw_path)
            if Path(path).suffix.casefold() in {'.bundle', '.zip', '.db', '.sqlite', '.sqlite3', '.dump', '.pem', '.key', '.p12', '.pfx'}:
                issues.append('private-runtime-or-archive-file')
            raw = git('show', ':' + path) if staged else Path(path).read_bytes()
            issues = sorted(set(issues + findings(raw)))
            if issues:
                label = 'path-sha256:' + hashlib.sha256(raw_path).hexdigest()[:12] if findings(raw_path) else path
                problems.append((label, issues))
        if staged:
            issues = check_author()
            if issues:
                problems.append(('commit-identity', issues))
    if problems:
        for label, issues in problems[:40]:
            print('Privacy check refused: ' + label + ' [' + ', '.join(issues) + ']', file=sys.stderr)
        return 1
    print('Privacy check passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
