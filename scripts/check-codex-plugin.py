"""Check real Codex plugin MCP registration without running a model or copying tokens.

Install this marketplace's yisolib plugin first. Python >=3.11 and a current
Codex supporting app-server plugin APIs are required. Existing config is only
read; all disabling/enabling overrides belong to this temporary process.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib


def check(codex, marketplace):
    home = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex')))
    config = tomllib.loads((home / 'config.toml').read_text())
    args = [codex]
    for name in config.get('mcp_servers', {}):
        args += ['-c', 'mcp_servers.' + name + '.enabled=false']
    plugin_id = 'yisolib@yiso-marketplace'
    for name in config.get('plugins', {}):
        args += ['-c', 'plugins.' + name + '.enabled=' + str(name == plugin_id).lower()]
    args += ['-c', 'plugins.' + plugin_id + '.enabled=true', 'app-server', '--stdio']
    with tempfile.TemporaryFile(mode='w+') as errors:
        process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=errors, text=True)
        sequence = 0
        def call(method, params):
            nonlocal sequence
            sequence += 1
            process.stdin.write(json.dumps({'id': sequence, 'method': method, 'params': params}) + '\n')
            process.stdin.flush()
            for line in process.stdout:
                reply = json.loads(line)
                if reply.get('id') == sequence:
                    if 'error' in reply:
                        raise RuntimeError('Codex API rejected ' + method)
                    return reply['result']
            raise RuntimeError('Codex stopped; check client version and configuration')
        try:
            call('initialize', {'clientInfo': {'name': 'yiso-plugin-registration-check', 'version': '1.0'},
                                'capabilities': {'experimentalApi': True}})
            thread = call('thread/start', {'ephemeral': True, 'cwd': str(marketplace.resolve())})['thread']['id']
            cursor, found = None, []
            while True:
                page = call('mcpServerStatus/list', {'threadId': thread, 'detail': 'toolsAndAuthOnly',
                                                    'limit': 100, 'cursor': cursor})
                found += [row for row in page['data'] if row.get('pluginId') == plugin_id]
                cursor = page.get('nextCursor')
                if not cursor:
                    break
            assert len(found) == 1 and found[0]['name'] == 'yiso_gbrain', 'Plugin registration missing or shadowed'
            print(json.dumps({'status': 'plugin_registered', 'plugin_id': plugin_id,
                              'server': found[0]['name'], 'auth': found[0]['authStatus'],
                              'tools': len(found[0]['tools']),
                              'boundary': 'Registration only; login and data access need separate acceptance.'}))
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--marketplace', type=Path, default=Path(__file__).resolve().parents[1])
    opts = parser.parse_args()
    check(opts.codex, opts.marketplace)
