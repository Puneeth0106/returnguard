# ReturnGuard

Academy-derived e-commerce return review application with a Next.js shop,
FastAPI API and governed LangGraph worker. This working copy currently verifies
the return-photo and worker governance/recovery boundaries, real OPA policy
evaluation, installed wheel runtime and the backend container probe. See [attribution and license scope](ATTRIBUTION.md).

![ReturnGuard architecture](docs/images/architecture.png)

## Verified photo path

- Read at most 8 MiB plus one rejection byte from the parsed upload, then close it.
- Reject unsupported, unreadable or oversized images before storage writes.
- Cap decoded images at 20 million pixels before loading; reject Pillow bomb warnings/errors.
- Decode off the event loop, use only the first frame and re-encode a fresh JPEG without metadata.
- Preserve existing ownership, duplicate checks, return/photo/outbox recording and queue behavior.

114 tests cover real Pillow transforms, bounded reads and real multipart FastAPI
requests. HTTP tests replace identity, database, storage, queue and email adapters.
Worker unit tests run the actual gate and review job with controlled database,
audit, graph and queue adapters. An optional 31-test integration suite starts
real OPA 1.20.1, exercises the worker HTTP client and verifies policy/grant parity.
They do not validate live Keycloak, PostgreSQL, MinIO, Redis or worker delivery.

## Verified governance and recovery

- Global and category kill switches combine; category tuning cannot disable the global stop.
- Missing global flags force human review. Zero risk stays zero; invalid or non-finite
  risk/confidence and thresholds cannot permit automatic approval.
- Require a typed OPA route/reasons object and explicit data-quality success.
  Enforce approval safety facts again before effects. Boolean grants require literal true.
- Run the blocking OPA request in a thread with its existing five-second timeout.
- Recover failures during claimed setup and event emission. After a persisted decision,
  an end-event failure cannot schedule another review or overwrite that decision.
- Stop executing the graph beyond three counted attempts; retain the dead-letter path.

See [worker verification and limits](docs/WORKER_VERIFICATION.md).

## Run the focused checks

Use Python 3.13 or newer in an isolated environment:

```sh
python -m pip install -e ./backend -e ./worker pytest==9.2.0 ruff==0.17.7 build==1.6.1
python -m pip check
python -m pytest tests -q
ruff check backend/app/services/images.py backend/app/routers/returns.py worker/pipeline/{governance,jobs,db,opa}.py scripts/checks tests
python -m compileall -q backend worker
```

Without `RG_TEST_OPA`, 83 unit tests run and the 31 real-OPA cases skip. CI
requires the checksum-verified OPA executable and runs all 114 tests on
Python 3.13 and 3.14, then builds and installs both wheels away from source. Backend dependencies install locally
on 3.13. The supplied full-stack setup guide is preserved in
[the Academy README](docs/ACADEMY_README.md); its claims are source documentation,
not verified results for this copy. Environment templates were excluded during
acquisition and must be reviewed/restored before full-stack setup. Do not run the
paid smoke scripts as part of the focused checks.

## Delivery scope

[The delivery plan](docs/DELIVERY_PLAN.md) tracks three substantial work dates.
Day 1 delivered the upload foundation. Day 2 delivered worker governance and
failure recovery. Day 3 adds strict policy inputs, complete wheels, isolated
runtime checks and a nonroot backend container probe. See the
[delivery handoff](docs/DELIVERY_HANDOFF.md) for reproduction and remaining limits.

The photo read limit applies after Starlette parses multipart data. It does not
bound the total inbound request, multipart spool disk usage or concurrent decodes.
Proxy/server body and concurrency limits remain necessary for deployment.
Synchronous storage writes can still block the event loop. Storage happens before
the database transaction, so a database failure can orphan an object. Duplicate
checks are not an atomic reservation. Full-stack startup, provider calls, database
transactions, real identity verification and browser behavior remain unverified.
