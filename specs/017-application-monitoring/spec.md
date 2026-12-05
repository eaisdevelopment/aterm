# Application monitoring and Supervisor telemetry

**Target:** ATerm 1.3.0
**Scope decision:** Owner approved F01–F22 and read-only Supervisor telemetry on 5 December 2026. The owner separately confirmed written EAIS authorization for planned source reuse and public redistribution.
**Baseline:** Shipped ATerm 1.2.0. See [baselines and import record](sources.md).

## User scenarios

1. **Use ATerm with monitoring disabled.** Start terminals, switch layouts and projects, close the GUI, and return to the same panes with the service absent, disabled, stopped or unreachable. Default terminal launch preserves the user's ordinary shell and provider profiles.
2. **Connect a monitoring account.** Enable monitoring explicitly. Create an organization and account, complete official provider sign-in in its independent profile, verify the provider-reported identity, and see a live quota observation with timestamp, source and limits. Wrong accounts and expired sign-in have distinct states and a deliberate reconnect path. Collection continues with the GUI closed.
3. **Inspect scope and spending.** Select an account and reporting period, verify the report and compatible totals, and drill down to history, chart and numerical values. Distinguish a subscription allowance from API organization billing. Present unsupported, unavailable and conflicting data explicitly.
4. **Find the existing terminal.** Inspect a process observation and its evidence-backed association. If the location remains verifiable, jump to the existing tab and retain the same pane. Show missing, stale and conflicting associations without guessing.
5. **Read application telemetry in Supervisor.** A local authorized consumer reads app/service health, observed session and pane lifecycle events, and attributable CPU and memory with provenance and freshness. Service loss or restart produces unavailable/stale information and then recovers. The full Supervisor panel and host resource UI retain separate backlog decisions.

## Functional requirements

- **MON-001:** Monitoring is opt-in. Standard GTK/VTE and tmux startup, editing, clipboard, layout ownership, and tab behavior operate independently of any monitoring runtime or AgentMonitor installation.
- **MON-002:** Maintain an ATerm-owned service with independent lifecycle, data root, credentials, transport and lock. Use a private authorized local interface by default. Browser access has an independent session and scopes. A supported LAN configuration requires deliberate enablement.
- **MON-003:** Accounts and organizations are user-created. Provider identity and reported scope are distinct from editable labels. Provider authorization is isolated from the user's ordinary profile and is never required for launching a terminal.
- **MON-004:** Collect supported provider observations with explicit deadlines, cancellation, backoff, leases, bounded concurrency, and visible run outcomes. Viewing stored data leaves collection cadence and provider state intact.
- **MON-005:** Show provider-reported units, windows and timestamps, classify unknown or expired data as unavailable for current decisions, and keep dated last-known observations available. Fresh zero is a valid exhausted reading.
- **MON-006:** Link observations through host/PID/start identity and stable session and pane identifiers. Refuse a jump when evidence is no longer valid. A verified jump submits zero PTY bytes and preserves the existing process and tab.
- **MON-007:** Report exact scoped financial amounts and refuse incompatible aggregation across currency, window or resource. Deduplicate shared pools. Rates and forecasts use only eligible exact observations and explain missing prerequisites.
- **MON-008:** Record alert rule outcomes, deduplicate occurrences, persist acknowledgement and snooze, and show observed recovery. Alert navigation opens an applicable view without changing a process or launching a terminal.
- **MON-009:** Install and update through an isolated, pinned runtime. Provide authenticated health, safe diagnostics, data backup and recovery. Rehearse interrupted update and rollback while preserving live terminal identities.
- **MON-010:** Publish local telemetry through a versioned read-only contract. Include availability, app/service versions, monotonic observation ordering per service instance, observed timestamp, metric unit, and explicit unknown attribution. Bound enumeration, time, event buffering, and retained data, and reject unauthorized requests. The approved metadata excludes credentials, terminal content and input.
- **MON-011:** Validate F01–F22 against the installed candidate. Track source-reported data and simulated evidence separately. See [parity catalogue](parity.json). Validate TEL-01–TEL-03 separately, including a real local consumer, service restart and zero PTY input.

## Exclusions

The extension owns observation and authorized monitoring settings. Existing sessions, terminal lifetimes, application keys and terminal input remain under the current ATerm contract. Automatic prompts, process controls, background use of existing operator credentials, account seeding, shared service state, and unapproved network exposure stay outside this scope.

## Acceptance

- **G0:** Clean install, independent service start/stop, secure local transport and working ATerm with the runtime absent, disabled and offline.
- **G1:** Installed GTK shows an authorized live Claude quota and sourced freshness. Verify wrong account, expiry, reconnect, stale and outage behavior.
- **G2:** Authorized Claude, Codex and Ollama observations match provider behavior and preserve the ordinary profiles.
- **G3:** Under X11 and native Wayland, retain exact pane/process identities through restart and layout switches. Verify read-only navigation and no foreground bytes, including the telemetry consumer boundary.
- **G4:** Match real provider reports to exact scoped chart and table values, including pagination and shared pools.
- **G5:** Verify authorization, expiry and revocation at the actual transport, private upgrade and recovery, and sanitized release evidence.
- **G6:** Record Pass, Fail, Blocked or Not run against the exact installed candidate for every F and TEL row. Obtain the owner’s decision on limitations and publication. Verify source and install artifacts, and same-pane rollback to 1.2.0.
