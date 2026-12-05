# Application monitoring implementation plan

The approved scope is in [spec.md](spec.md) and the authoritative team assignments and dependencies are in [the execution register](../../docs/product/plan/1.3.0-execution-and-backlog.md). Keep one writer per integration surface and independent review per ticket.

1. **KT01–KT04.** Prove the pinned backend in a bounded disposable Ubuntu environment. Package a distinct runtime and service. Exercise the first actual authenticated request from GTK off the UI thread and verify terminal independence. Freeze the narrow runtime API and packaging decisions before broad import.
2. **KT05–KT08.** Integrate registry, official Claude authorization, live quota, background collection and GTK states. Demonstrate the first usable installed build and re-estimate.
3. **KT09–KT23.** Run provider coverage, verified linkage and billing in parallel where dependencies clear. Add operations, alerts, access and attribution coverage. Maintain separate provider and ATerm profiles.
4. **TEL-01–TEL-03.** Settle a local authorized read-only contract. Implement actual app telemetry with bounded collection. Verify it from the Supervisor contract consumer on X11 and native Wayland.
5. **KT24.** Freeze the exact candidate and complete parity, release, rollback and operator evidence. Keep a separate public Debian and stable checkpoint decision.

## Constitution check

The narrow owner-approved exception is expressly recorded in principle I. Service and monitor failure are isolated from normal VTE and tmux operations. Existing config/schema 4 and terminal lifetime remain independent of monitoring storage. Monitor code must not enumerate pane contents, inject input, or terminate existing panes. Public assets and operational evidence omit personal data and credentials.
