"""Register this host's fixed launcher without disturbing other entries (restart dashboard to load)."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

home = Path.home()
bin_dir = home / '.local/bin'
config = home / '.local/share/sparkdash/config/llm-launchers.json'
profile = 'glm53-flare-dual'
start = 'sparkdash-flare-orbit-start.sh'
stop = 'sparkdash-flare-orbit-stop.sh'
row = {'id': profile, 'name': 'GLM-5.3-Flash NVIDIA FP4 · Flare Orbit TP2', 'enabled': True,
       'dir': str(bin_dir), 'port': 8000, 'notes': 'Orbit glm53-flash · 双 Spark / 双轨 RoCE',
       'startScript': start, 'stopScript': stop}
try:
    data = json.loads(config.read_text())
    rows = data['launchers']['spark-696e']
except (OSError, ValueError, KeyError, TypeError) as exc:
    raise SystemExit(f'Cannot read launcher registry: {exc}') from exc
for script, action in [(start, 'switch'), (stop, 'stop-profile')]:
    file = bin_dir / script
    body = f'#!/bin/sh\nexec "$HOME/.local/bin/spark-model" {action} {profile}\n'
    if file.exists() and file.read_text() != body:
        raise SystemExit(f'refusing to replace {file}')
    if not file.exists():
        with file.open('x') as f:
            f.write(body)
        file.chmod(0o700)
for i, item in enumerate(rows):
    if item['id'] == profile:
        rows[i] = {**item, **row}
        break
else:
    rows.append(row)
with NamedTemporaryFile(mode='w', dir=config.parent, delete=False) as f:
    f.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
os.replace(f.name, config)
