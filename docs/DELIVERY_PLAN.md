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
