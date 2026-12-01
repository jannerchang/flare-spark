#!/usr/bin/env python3
"""Orbit adapter for the existing spark-model launcher contract (no Docker fallback)."""
import json
import subprocess
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

HOME = Path.home()
CLI = HOME / '.local/bin/flare'
GROUP = 'glm53-flash'
NODES = ['spark-696e', 'spark2']
MODEL = 'GLM-5.3-Flash-NVIDIA-FP4-Flare'


def orbit(*args, timeout=6):
    return subprocess.check_output([CLI, 'orbit', *args, '--cluster', 'sparks'],
                                   text=True, timeout=timeout)


def state():
    lines = orbit('ls').splitlines()
    # `orbit ls` can exit 0 even when a node is unreachable. Retained exited
    # runs are not live ranks. Both live ranks must belong to the same run.
    summary = [s.split(': ', 1)[1].split(';', 1)[0] for s in lines
               if s.startswith(f'persistent {GROUP}: ')]
    rows = [s.split() for s in lines if s.split()[:1] == [GROUP]]
    if (f'cluster sparks' not in lines or any('unreachable:' in s for s in lines)
            or not any(s.split()[:4] == ['NAME', 'GROUP', 'NODE', 'RANK'] for s in lines)
            or any(len(r) < 6 or r[5] not in ('running', 'exited') for r in rows)):
        raise ValueError('cannot confirm both Orbit nodes')
    live = [r for r in rows if r[5] == 'running']
    if not live and summary == ['stopped']:
        return 'stopped'
    if summary == ['running'] and live:
        if (len(live) == 2 and len({r[1] for r in live}) == 1 and
                {(r[2], r[3]) for r in live} == {(NODES[0], '0'), (NODES[1], '1')}):
            return 'running'
        return 'partial'
    raise ValueError('unknown Orbit group state')


def api_ready():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open('http://127.0.0.1:8000/v1/models', timeout=2) as response:
            return any(m.get('id') == MODEL for m in json.load(response)['data'])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def preflight():
    with (HOME / '.config/flare/orbit.toml').open('rb') as f:
        cfg = tomllib.load(f)
    group, = (g for g in cfg['group'] if g['name'] == GROUP)
    node, path = group['core'].split(':', 1)
    if (cfg['cluster']['sparks']['nodes'] != NODES or group['nodes'] != NODES or
            node != NODES[0] or not Path(path).is_absolute() or not Path(path).is_file()):
        raise ValueError('invalid saved group placement or missing core')
    if state() == 'partial':
        raise ValueError('Orbit group has incomplete ranks')


def run(action):
    if action == 'preflight':
        preflight()
        return 0
    current = state()
    if action == 'status':
        if current == 'running' and api_ready():
            return 0
        return 3 if current == 'stopped' and not api_ready() else 1
    if action == 'stop':
        if current != 'stopped':
            orbit('stop', GROUP, timeout=180)
        if state() != 'stopped' or api_ready():
            raise ValueError('Flare stop not confirmed; refusing model switch')
        return 0
    if action != 'start':
        raise ValueError('expected preflight, status, start or stop')
    if current == 'partial':
        raise ValueError('incomplete Orbit group: stop before restarting')
    if current == 'stopped':
        preflight()
        orbit('run', '--name', GROUP, '--detach', timeout=300)
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        if state() != 'running':
            raise ValueError('Orbit ranks not running after launch')
        if api_ready():
            return 0
        time.sleep(2)
    raise ValueError('Orbit model API did not become ready')


if __name__ == '__main__':
    try:
        sys.exit(run(sys.argv[1] if len(sys.argv) == 2 else 'status' if len(sys.argv) == 1 else 'invalid'))
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        sys.exit(f'Flare Orbit: {exc}')
