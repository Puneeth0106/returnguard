# Worker governance and recovery verification

Day 2 runs the actual governance gate, OPA client and review job. Tests replace
external boundaries rather than replacing those modules. Before the changes,
25 of 29 governance checks and seven of 11 job checks failed on unchanged main.
Fourteen OPA HTTP/grant boundary checks were then added. All 83 project tests pass.

The source converted risk zero into one, let category flags bypass the global
kill switch, accepted malformed policy objects and truthy grant results, and
could retry or overwrite a saved decision after final tracing failed. Claimed
setup and event failures also escaped recovery. These behaviors now have tests.

Global flags are required. Category rows tune thresholds and automation level;
the global or category kill switch always stops automation. Missing category rows
inherit global settings. Invalid decision numbers use conservative defaults.
OPA owns routing; the effects boundary also checks the required approval facts,
including explicit data-quality success, approval proposal, permitted automation
level, risk/confidence thresholds, no high-value flag and no critic veto.

The review job checks the persisted status before retry recovery. A status other
than in_review is preserved and reported as post_finalization_error. This also
preserves an info_requested result. Error telemetry is best effort so its failure
does not stop the retry/dead-letter recovery path. The fourth claimed attempt
cannot invoke the graph.

## Limits

Day 3 adds real OPA 1.20.1 evaluation and worker HTTP-client integration,
including complete tool/model grant parity. Ten unsafe direct policy approvals
for missing flags or malformed values were reproduced and corrected. The gate
still rechecks safety facts at the effects boundary. Both installed wheels now
include their subpackages and all seven local prompt files. Installed runtime
checks import actual worker nodes, graph and ARQ settings with controlled Vault
configuration. They do not execute provider/model calls or deliver queue jobs.
See DELIVERY_HANDOFF.md for the backend container probe and exact limits.
SQL transactions, Redis delivery, real identity/storage and full-stack startup
remain unverified.

Decision, audit, QA sample and event writes remain separate operations. If audit
fails after status persistence, the status is preserved but audit repair is still
needed. Status inspection and recovery writes are not one transaction; concurrent
administrative changes and process death can still race. Dead-letter insertion
and escalation are also separate commits. Database outages during recovery can
still strand a claim until startup recovery or operator action. Telemetry is not
a transactional delivery guarantee. Existing startup reclaim timing and queued
job deduplication need full integration validation. No payment is executed.

Feature flag reads are separate statements, not a locked snapshot. A kill-switch
change after the read can race a final write. Strict real-time stopping requires
transactional rechecking with the write. The OPA thread uses the HTTP client's
five-second timeout; coroutine cancellation does not terminate an active thread.
