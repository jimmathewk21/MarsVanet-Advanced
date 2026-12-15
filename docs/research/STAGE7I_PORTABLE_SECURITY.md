# Stage 7I portable security validation

The scope is the standalone Windows simulator and its optional private
loopback publication workers. Native controller services, switch actuation,
wireless association, and production enrollment and credentials require
separate qualification. The Stage 6 deterministic serving and research
restrictions continue to apply.

## Assets, identities and trust

| Boundary | Trusted component or capability | Protected assets and untrusted inputs |
| --- | --- | --- |
| Local dashboard and API | Operator and any process permitted to connect directly on the same host. The browser may originate requests to this exact local origin. | Simulated run control, logical rules, settings, resource availability, local reports and projected evidence. HTTP framing, addresses, request context, JSON and query fields enter as untrusted values. There is no local user login. |
| Controller authority | One `SimEngine` and its controller-side maintenance code. An ownership stamp binds subject, run, association epoch, RSU and controller incarnation. | M1–M3 serving decisions, mitigation deadlines, independent rate budgets, evidence admission, and modeled ownership. A dashboard preview, a handover receipt or an intelligence record conveys no native action capability. |
| Publisher and replica | A scoped grant and dedicated reader capability. A private connected socket and its ephemeral session key are handed to the chosen child. | Serving values, optional research and advisory summaries and evidence provenance. The controller checks destination scope before serialization. The receiver independently checks authentication, revision, provenance, scope, expiry and classification. |
| Vehicle and application evidence | Simulator-assigned endpoint, modeled association and application episode. Research adjudication is separately scoped. | Vehicle safety reports, claims, observations, origin and confidence. Location or motion similarity is insufficient for trust transfer. These identities have no deployed credential binding. |
| Worker placement | Shared mode trusts all code in the controller process. Grouped workers trust all threads and memory in their own process. Independent workers have separate process failure domains. | Each channel has a separate stream, key, scopes, cache and queue. A single channel failure can be contained. Group process failure invalidates all hosted channels. Workers handling intelligence have no serving authority. |

Both sender and receiver use the standard-library HMAC-SHA-256 and
`compare_digest`. The direction byte, authenticated frame contents and
ordered per-direction sequence belong to the particular socket and ephemeral
key. The parent is responsible for spawning and binding the endpoint. The
key demonstrates session membership, with no external certificate or remote
OS identity attestation. Recovery opens a new stream and key for a new
connection. Normal shutdown and failure retire the channel and drop the
sender's key reference. Python and the OS provide no verified zeroization.
No key is persisted, logged, returned by the dashboard, or written to a
benchmark artifact. The loopback channel provides integrity and authentication
with no transport encryption. A compromised child can misuse the keys and
receipts accessible in its process. Authority and actuation remain separate.
[Python HMAC documentation](https://docs.python.org/3.12/library/hmac.html)

## Findings and corrections

| Finding | Severity and affected boundary | Correction and residual exposure |
| --- | --- | --- |
| Dashboard host and origin checks covered Stage 5 only. | Medium. Other dashboard views and controls relied on loopback and JSON without the same explicit browser boundary. | Apply exact loopback host and browser request-context checks to dashboard assets and GET/POST routes. No permissive CORS header. Reject embedding and restrict browser cross-origin resource use. Trusted non-browser localhost clients can still operate the app. |
| POST body reads and several response writes held the engine lock. | Medium availability. Slow request I/O could delay simulator work. | Parse bodies before taking the lock and write responses afterward. The listener accepts only `127.0.0.1`, allows 24 concurrent requests, applies a three-second idle socket timeout and a three-second body deadline, and enforces a 32 KiB JSON limit. Reject ambiguous lengths, unsupported body framing, duplicate JSON fields, nonfinite values and excess query fields. A sustained set of local clients can still occupy available HTTP slots. |
| Some off-scope publication offers were rejected only after reaching the intended receiver process. | Medium confidentiality. An incorrectly selected channel could receive serialized data outside its grant even though the cache rejected it. | Reject mismatched grant identity or out-of-scope keys at the sender before queueing or encoding. Preserve receiver-side admission independently. Stale replica copies remain subject to existing withdrawal and freshness deadlines. |
| Untyped enforcement and handover inputs had incomplete boundary checks. | Low. Trusted adapter misuse could raise an error or confuse typed authority metadata. | Reject malformed authority objects before state or backend calls. Keep request/receipt distinctions, expiration, scope, supported actions and the existing action watermark. |

The HTTP checks apply to the direct IPv4 local service. The allowed browser
origins use the exact listener port with `127.0.0.1` or `localhost`. A supplied
Origin or Referer must agree with that origin, and supplied Fetch Metadata
must indicate same-origin or an ordinary navigation. Absent browser headers
preserve command-line clients. Browser-context checks complement the JSON
content type and loopback binding. They do not identify a local process.
Rendering uses text for external values, and the one `innerHTML` assignment
in `app.js` clears the page title with a constant empty string. [OWASP request verification guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

## Validation matrix

Test names below refer to the repository's `tests` package. Entries marked
passed are scoped to the assertions in the fixtures and accompanying source
inspection.

| Requirement | Evidence | Result |
| --- | --- | --- |
| Same-origin access, request forgery boundary, report confinement and normal standalone navigation | `integration.test_http_api.HttpTests.test_dashboard_scope_and_response_headers`, `test_stage5_opt_in_local_scope_reset_and_persistence`, `integration.test_startup.StartupTests`, and `frontend/test_dashboard_ui.js` | **Passed** for supported localhost requests and rejected foreign browser context. Per-user local authentication is outside the supported model. |
| HTTP parsing, bounded requests and serving independence | `test_bounded_request_data_validation`, `test_dashboard_slots_are_bounded_and_released`, `test_post_body_read_and_response_do_not_hold_engine_lock`, `test_rejected_updates_leave_state_and_profile_unchanged`, and profile rollback tests in `integration.test_http_api` | **Passed** for bounds and lock separation. Host-wide availability remains outside the supported model. |
| Frame integrity, directional order, freshness and session membership | `unit.test_intelligence_transport.FrameTests`, `ProcessTests.test_separate_process_scope_order_recovery_timing_and_cleanup`, `test_sender_keeps_foreign_scope_data_off_channel_and_releases_key` | **Passed** for wrong key, direction, sequence, frame limits, stale clock samples and private session cleanup. Deployed process identity and credential provisioning are **deferred to native validation**. |
| Subject and regional scope, explicit research class, snapshots and evidence ordering | `unit.test_rsu_intelligence.PublicationTest`, `SimulatorPublicationTest`, `unit.test_intelligence_transport.ProcessTests`, `unit.test_rsu_worker_group.WorkerGroupTests.test_scope_capacity_and_channel_failure_are_independent` | **Passed**. Unauthorized offers emit zero frame bytes. Old records and wrong readers cannot become serving inputs. |
| Stale authority, duplicate decisions, action authorization and receipts | `unit.test_enforcement_boundary.EnforcementBoundaryTest`, `unit.test_handover.HandoverTest`, `unit.test_rsu_recovery.RSURecoveryTests.test_handover_interrupts_batch_and_rejects_late_confirmed_snapshot` | **Passed** for portable decisions, fencing and modeled probes. Independent packet treatment and the native owner-to-switch boundary are **deferred to native validation**. |
| Evidence and identity continuity, duplicate/re-encoded evidence and confidence | `unit.test_m4_messages.ApplicationIngressTests`, `unit.test_m4_evidence_collection`, `unit.test_adaptive_trust`, `unit.test_stage5`, `unit.test_handover.HandoverTest.test_duplicate_claim_and_m4_advisory_across_rsus` | **Passed** for modeled identity, provenance, duplicate controls and evidence classification. Actual vehicle cryptographic enrollment is deferred. Resistance to coordinated dishonest M4 witnesses remains **partially validated**. [Stage 6 closure](STAGE6_CLOSURE.md) |
| Bounded recovery, rekey, late and obsolete messages, group capacity and worker exit | `unit.test_rsu_recovery.RSURecoveryTests`, `unit.test_rsu_worker_group.WorkerGroupTests`, `unit.test_intelligence_transport.ProcessTests.test_slow_worker_limits_queue_and_serving_continues` | **Passed** for controlled loss, queue exhaustion, scoped recovery, authentication failure, retry exhaustion and owned process cleanup. Durable recovery and enforcement on controller loss are **deferred to native validation**. |
| Dependency and credential hygiene | Zero required dependencies in `pyproject.toml`, optional live stack in `requirements.txt`, filename-only tracked source scan, installed audit-tool inspection and guarded Windows startup | **Partially validated**. No credential signature matches in scanned portable paths. No ecosystem advisory scan or certification of installed system packages. |
| Arbitrary compromise, hostile privileged host, fully compromised grouped worker or controller | Trust and authority inspection of the actual workers and controller | **Outside the supported threat model**. The portable architecture does not enforce OS-level scope separation inside one worker process or recover authority from a compromised controller. |

### Dependency and release boundary

The inspected Windows CPython 3.12.7 environment has no `pip`, `pip-audit`
or OSV scanner. The portable manifest declares no mandatory third-party
runtime packages. SUMO/TraCI is optional. Ryu, Mininet-WiFi and Open vSwitch
belong to deferred native work. Local source and public interpreter release
notes were inspected, but a package-by-package advisory match for the
optional native stack remains inconclusive. The test interpreter predates
upstream 3.12 security releases. A patched interpreter and qualification of
deployed dependencies are required for an operational security claim. This
does not prevent a scoped Stage 7J portable evaluation. [CPython 3.12.7 release record](https://www.python.org/downloads/release/python-3127/)

Reproduce from the repository root on Windows, optionally setting
`$env:RUN_NATIVE_SUMO='1'` for installed Windows SUMO:

```powershell
python -B -m unittest discover -v
node --test tests/frontend/test_dashboard_ui.js
python -B -m scripts.check_replay
python -B -c "from scripts.benchmark_stage7i import main; main()"
```

Stage 7J portable evaluation can use the verified boundaries after user
authorization. Native acceptance still needs least-privilege enrolled
controller/RSU/vehicle identities, deployed key rotation and revocation,
network isolation, switch actuation evidence, an approved controller-loss
policy and correlated receiver evidence. No VM or host setting change is
needed for portable validation. [Timing and resource measurements](../development/PERFORMANCE_BUDGET.md#stage-7i-portable-security-overhead)

## Acceptance record

Windows validation ran 421 Python tests in one discovery suite with installed
Windows SUMO enabled, and 31 dashboard tests. Both returned zero, and all
four deterministic replay fingerprints matched. Matched loopback handover
workloads preserved legacy and adaptive forwarding, safety delivery and flood
denial. The real server startup from two working directories passed with worker
and Linux networking imports blocked. A live visual check was inconclusive:
headless Chrome could not start its GPU process and the desktop browser
automation session expired before loading the local dashboard. No native Linux
tests were run. No unresolved repository finding rated high was identified in
the assessed portable boundary. Host/runtime patch status, deployed credential
and switch boundaries and research limitations remain scoped as above.
