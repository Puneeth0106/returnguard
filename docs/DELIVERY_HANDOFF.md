# Delivery handoff

Three work dates: December 11, 12 and 15, 2026. Three substantive workflow PRs;
the fourth slot is unused. Private Academy-derived copy with attribution retained.
No supplied redistribution license; see ATTRIBUTION.md.

## Reproduced and fixed

- The original backend wheel omitted routers, services and security subpackages.
  The worker wheel omitted nodes, the prompt loader and seven prompt Markdown files.
  The isolated installed-wheel probe failed with `No module named pipeline.nodes`.
  Recursive package discovery and explicit prompt package data now preserve these
  files through source distribution, wheel build and normal installation.
- Real OPA accepted ten unsafe approval cases: missing stop/veto flags, out-of-range
  numbers, truthy data-quality strings, string confidence and boolean risk. Approval
  now requires explicit boolean safety facts and typed numbers within [0, 1].
  Exact threshold equality still escalates. Worker effects checks remain in place.
- The backend image installs the built wheel rather than relying on editable source.
  Its runtime uses UID 10001, excludes local environment/runtime files, and has a
  standard-library healthcheck. Development Compose bind mounts still override the
  installed application source; the CI image check uses no source bind mounts.

## Reproduce

Use Python 3.13 or 3.14 in a fresh virtual environment, with dependencies and test
commands from README.md. For real policy integration, obtain OPA 1.20.1 from the
[official release](https://github.com/open-policy-agent/opa/releases/tag/v1.20.1),
verify its SHA256, then set `RG_TEST_OPA` to its executable path before pytest.
CI pins and verifies the official Linux executable digest. OPA starts on a random
loopback port and is terminated after the tests. The 15 supplied Rego tests also run.

```sh
python -m build backend --outdir /tmp/returnguard-wheels
python -m build worker --outdir /tmp/returnguard-wheels
python scripts/checks/wheel_contents.py /tmp/returnguard-wheels
python -m pip uninstall -y returnguard-backend returnguard-worker
python -m pip install /tmp/returnguard-wheels/*.whl
python -m pip check
# Run with an absolute probe path and isolated Python imports, away from source.
cd /tmp
python -I /absolute/checkout/scripts/checks/installed_runtime.py
```

Use an empty wheel output folder for each build. The payload check compares every
package Python/prompt file with the corresponding wheel. The installed probe
requires imports from the virtual environment's site-packages and exercises the
actual API lifespan, middleware, OpenAPI routes, metrics and unauthenticated 401,
plus worker nodes/graph/ARQ imports and every local prompt. It substitutes only
Vault configuration reads with loopback test values. It does not contact Vault,
identity, storage, model providers or the database.

```sh
bash scripts/checks/container_smoke.sh
```

This builds the production backend Dockerfile and runs its installed application
as UID 10001 on a read-only filesystem with temporary `/tmp`, plus a read-only test
probe mounted outside the application. Real TCP probes check liveness, security
headers, metrics, schema and unauthenticated access. The test command supplies
controlled configuration by replacing Vault reads; it does not verify the normal
Vault/AppRole boot path or deep readiness. The image's normal Uvicorn command is
retained. Local Docker daemon was unavailable; actual image validation runs in CI.

## Remaining limits

- No full Compose startup, frontend browser, live Vault/AppRole/Keycloak, PostgreSQL
  transaction, Redis delivery, MinIO, model/provider, ML weights or deployment test.
- Source environment templates were excluded during acquisition and still require
  reviewed restoration before full-stack setup. The legacy Academy README's setup
  and performance claims are source documentation rather than verified outcomes.
- The worker ML image, GPU override, MCP server and migration packaging are outside
  the installed backend/worker wheel checks. Wheel prompt loading and worker imports
  do not prove successful graph execution, persisted checkpoints or ML inference.
- Backend migrations remain checkout assets used by the source setup, not wheel
  payload. The backend image retains them under `/app` for Compose migration commands.
- Multipart parsing/body/spool/concurrency bounds, synchronous object storage,
  object-before-database atomicity and duplicate races remain as recorded in README.
- Decision/audit/event writes, concurrent administration, kill-switch timing,
  dead-letter recovery and audit repair remain as recorded in WORKER_VERIFICATION.md.
- No payment is executed by this verification. Source license scope remains unresolved.
