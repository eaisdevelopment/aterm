# Approved core telemetry scope amendment

**1.4.0 follow-up:** The owner-required Supervisor and resource panels are delivered in 1.4.0 under [specification 018](../../../specs/018-supervisor-resources/spec.md). The earlier scope and evidence below remain historical; automatic resource-warning input and project-folder changes remain deferred.

**Subsequent scope correction — 8 December 2026:** [Owner direction](owner-scope-correction-2026-12-08.md) rejects the claimed deferral of BL-D14/BL-D18; both panels remain required and unimplemented. BL-D19 automatic warnings and BL-D8 folder changes are explicitly deferred. This document retains the historical published release scope and evidence; it is not the current authority to defer the panels.

Authority: the owner approved read-only application telemetry for Supervisor on
5 December 2026 and, on 7 December, deferred provider/agent balance monitoring
while setting the remaining core-release goal. The active goal explicitly
requires independent TEL-01–TEL-03 with app/service health, session/pane events,
attributable CPU/memory, freshness, bounded overhead, authorized read-only Unix
access and restart recovery. Scope and source authority are already recorded;
no new sign-in or provider approval is a prerequisite.

Constitution version 2.6.0 becomes 2.7.0 because principle I gains a narrow
approved local-service exception. MVP §1.2 points to the same contract. The
change does not authorize a general database/backend, cloud service, provider
account management, terminal control or automatic prompts. The full Supervisor
panel and host resource UI remain deferred. Configuration stays at schema 4.

The app publishes only its process identity/version and invocation-time
heartbeats asynchronously in private runtime storage. An independently installed
service reads permitted OS and dedicated-server metadata, retains bounded
cached observations, and supplies the authorized local consumer. Service
failure and unavailable/unsafe storage remain isolated from GUI startup and
terminal lifetime. The service reads no terminal content, commands, environment
or credentials and submits no terminal input.

Review the [exact contract](../../../specs/017-application-monitoring/supervisor-telemetry.md)
and [active acceptance](non-provider-delivery.md) for the limits and proof.
The broader provider implementation is preserved in its original branch and
is absent from this candidate. All other deferred, rejected and evidence-gated
backlog items retain their dispositions.
