#!/usr/bin/env bash
# Real production backend image; controlled Vault configuration in the probe.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
image="returnguard-backend-check:${GITHUB_RUN_ID:-local}"
name="returnguard-backend-check-${GITHUB_RUN_ID:-$$}"
cleanup() {
  docker logs "$name" 2>/dev/null || true
  docker rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker build -t "$image" "$root/backend"
test "$(docker image inspect --format '{{.Config.User}}' "$image")" = '10001:10001'
docker run -d --name "$name" --read-only --tmpfs /tmp \
  -p 127.0.0.1::8000 \
  -v "$root/scripts/checks/installed_runtime.py:/checks/installed_runtime.py:ro" \
  "$image" python -I /checks/installed_runtime.py serve-backend
port=$(docker port "$name" 8000/tcp | awk -F: '{print $NF}')
python - "$port" <<'PY'
import json
import sys
import time
import urllib.error
import urllib.request
base = f'http://127.0.0.1:{sys.argv[1]}'
for _ in range(90):
    try:
        with urllib.request.urlopen(base + '/health', timeout=2) as response:
            assert json.load(response) == {'status': 'ok'}
            assert response.headers['X-Frame-Options'] == 'DENY'
        break
    except (OSError, urllib.error.URLError):
        time.sleep(1)
else:
    raise RuntimeError('Backend container failed to become live')
with urllib.request.urlopen(base + '/openapi.json', timeout=2) as response:
    assert '/returns' in json.load(response)['paths']
with urllib.request.urlopen(base + '/metrics', timeout=2) as response:
    assert response.status == 200
try:
    urllib.request.urlopen(base + '/returns', timeout=2)
except urllib.error.HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError('Unauthenticated return access must be refused')
print('Actual nonroot, read-only backend container HTTP probes passed')
PY
docker exec "$name" python -c "from pathlib import Path; assert not any(p.name.startswith('.env') for p in Path('/app').rglob('*'))"
