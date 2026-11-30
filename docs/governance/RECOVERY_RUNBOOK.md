# Recovery runbook

| Situation | Persisted state | What to do | Never do |
|---|---|---|---|
| Step failed (permanent) | state `RECOVERY_REQUIRED`; steps table shows completed/failed steps | Fix cause; EXEC_OPERATOR `run` resumes (steps are idempotent) | Declare irreversible steps rolled back |
| Process killed mid-step | step row `INTENT`; retirement `EXECUTING` | Restart stack; `run` re-drives the INTENT step after re-reading state | Edit the DB by hand |
| Run lease left by dead process | lock `LEASE:<id>` | Automatically stolen when owner pid is dead | Delete locks while a run is alive |
| Stale plan | retirement back to `ASSESSING`; approvals `INVALIDATED` | Re-assess, re-approve | Reuse old approvals |
| Unexpected brownout consumer | retirement `BLOCKED`; admission restored; agent `DEPRECATED`; observed-only dependency registered | Owner resolves the consumer; re-assess | Force through |
| Need the agent back after retirement | agent `RETIRED`; archive manifest | `POST /restore` (BUSINESS_OWNER + SECURITY_REVIEWER): verifies archive sha256, dependency compatibility, issues **new** grant/identity/deployment | Reactivate the revoked grant (`AUTOMATIC_RESTORATION_FORBIDDEN`) |
| Registry/runtime drift | `consistency.detect` | Reconcile by governed action | Silently overwrite either side |
| Permanent purge of archive copies | `archive.state ARCHIVED` | Out of scope here: **not authorized**; logic exists only for isolated synthetic fixtures (flag `purge_authorized=SYNTHETIC_FIXTURE_ONLY`, retention elapsed, DATA_STEWARD + BUSINESS_OWNER, no legal hold) | Purge in the main estate |

Restoration limits: restores **verified artifacts** and **newly authorized credentials**; it does not restore data that was irreversibly removed, and it does not reverse completed synthetic accounting effects.
