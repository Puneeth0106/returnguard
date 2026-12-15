# Delivery plan

Work on three distinct local dates. Open at most four workflow PRs in all states,
including later-closed PRs. Fewer PRs are preferred; do not create filler work.

1. Day 1: audit supplied source/license/duplicates, install backend dependencies,
   bound photo reads/pixels, add real multipart and image regressions plus CI.
2. Day 2: inspect actual worker governance, policy verdicts and failure/retry
   behavior. Reproduce useful failures and add controlled-adapter regressions.
3. Day 3: integration/runtime/container checks as feasible, packaging/setup fixes,
   final architecture and handoff with measured limits.

Source files are preserved separately. No live provider credentials or configured
runtime files belong in Git. Upstream attribution and unresolved license scope
are recorded in ATTRIBUTION.md. Keep this working copy private.

Day 2 delivered on December 12: global/category kill switch enforcement, typed OPA
verdicts/grants, zero-risk and invalid-number handling, and worker recovery that
preserves persisted outcomes. All 83 local tests pass. Live services and packaging
remain Day 3 work; see WORKER_VERIFICATION.md for transactional limits.

Day 3 delivered on December 15: recursive backend/worker package discovery,
packaged prompt data, built-wheel HTTP/import/lifespan probes, typed and bounded
OPA approval inputs with real policy/client integration, and a nonroot production
backend image using a wheel. CI verifies the actual backend image with explicit
controlled Vault configuration. Architecture image remains accurate at component
level and is retained. See DELIVERY_HANDOFF.md for evidence and remaining limits.
