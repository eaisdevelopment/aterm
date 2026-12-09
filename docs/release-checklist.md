# ATerm release checklist

Use this checklist for the exact revision being released. Record the Git SHA,
ATerm version, tester, date, display server, and input method. Put the completed
checklist and the acceptance report in the release evidence.

## Freeze and verify the candidate

- [ ] List the milestone tasks, applicable specs, and recorded owner decisions.
      Record the disposition of every deferred milestone item.
- [ ] Confirm the version in `aterm/__init__.py` matches the changelog heading
      and intended tag. Link release notes to the specs for shipped features.
- [ ] Record the successful tests workflow for the candidate, including the
      X11 suite, native Wayland suite, and application launch and reattach smoke
      test. Run `python3 scripts/mutation_check.py` from an isolated checkout
      and attach the result.
- [ ] Compare `CONFIG_VERSION` to the version in the last stable release. If it
      changed, include a compatibility note naming the backup, supported
      upgrade sources, and the procedure to recover the older configuration.
- [ ] Start with a copy of an older configuration and a private tmux server.
      Upgrade, verify the original configuration backup, restart the GUI, and
      then roll back. Record the configuration versions and compare the same
      session identity, pane ID, and foreground PID before and after each
      transition. Record the result for each supported upgrade source.

## Exercise the integrated app

Run every required row on the exact candidate on X11 and native Wayland. Use
the manual [A–F matrix](specification/ATerm_MVP_Specification.md#10-acceptance-tests)
and the [release rows](../tests/acceptance/release-rows.json). Use the change
map to plan physical keyboard and pointer checks and select regressions.

| Changed area | Rows and scenarios to exercise |
| --- | --- |
| Navigator, project layout, grid, or launch target | A1–A5, B2, B6, C-01, and C-04. Verify keyboard focus and the project shown by the **+** button. |
| VTE, tmux, terminal lifetime, or startup | B1–B7, C1–C7, F1, and F4. Resize a live TUI and verify PTY dimensions and redraw. Compare the same pane and foreground process after normal quit and after killing only the GUI. Kill only the private tmux server for C7. |
| Clipboard, keyboard routing, or history navigation | D1–D7 and the applicable D8 and history rows. Use an external clipboard owner and a harmless input recorder. Verify text, newline handling, and Ctrl+C with and without a selection. |
| Closing, saved layouts, terminal status, or recovery | C1–C7, C-02, C-03, and applicable ownership rows. Cancel and confirm destructive actions. Compare the sessions listed in the dialog with the sessions actually closed. |
| File tree, viewer, or file writes | E1–E7 and the applicable file-edit and dirty-viewer rows. Verify reload, replacement, monitoring cleanup, and consent to discard. |
| Configuration, installation, or packaging | A3, C1–C3, C7, and F1–F4. Check upgrades, rollback, and errors with isolated data. |
| Optional Supervisor application telemetry | Active delivery A0–A4: no provider dependencies, normal app with telemetry absent/offline, actual authorized Unix consumer, health/freshness/resources/events/restart gap and zero PTY input. |
| Heavy-test containment and incident evidence | Active delivery A5: actual separate bounded service, kernel memory/task/swap/runtime limits, successful/failed/timed-out cleanup, unchanged adjacent processes and only explicit safe incident targets. |

- [ ] Preserve the owner's running GUI and sessions. Run destructive checks
      with a private D-Bus, configuration directory, and tmux socket.
- [ ] Run the four [comprehension rows](../tests/acceptance/comprehension.md)
      from the screen and record the operator's answers and owner sign-off.
- [ ] Attach the acceptance trace, performance measurements and accessibility
      spot checks required by the milestone. Record unverified external-agent
      cases with their reasons.
- [ ] Verify the candidate has zero wrong-target actions, edits lost without
      consent, unreachable live sessions, or sessions killed by GUI exit.
- [ ] Validate the JSON report with `tests/acceptance/summarise.py --gate`
      against the full candidate SHA. Resolve missing and stale required rows.
      Record any exception already approved for this release and represented in
      its gate configuration.

For the historical 1.3.0 core telemetry release only, also complete
[A0–A7](product/plan/non-provider-delivery.md) against the same candidate:

- [ ] Record normal launcher mapping separately from alive-only or API-driven
      window checks. State X11/native Wayland and the actual input mechanism.
- [ ] Exercise optional service install, update, stop, removal and retry after
      interrupted durable publication/removal beside a live pane. Preserve
      config bytes, the pane/foreground identity and current attached client.
      Identify injected exceptions separately from SIGKILL or power-loss tests.
- [ ] Record the default collector's idle and 48-session CPU/memory results,
      measurement duration and kernel/service resource limits. An initial or
      unavailable metric is not zero; stale observations remain explicit.
- [ ] Verify no provider UI/backend/credentials/bundles, full Supervisor panel,
      host resource UI or automatic prompts were added under that release.
- [ ] Reconcile all 40 backlog IDs and every current open PR head, preserving
      owners, evidence-gated decisions and explicit next actions. A proposed
      closure is not a remote closure.

For the 1.4.0 sidebar release, apply [SR-01–SR-08](../specs/018-supervisor-resources/spec.md):

- [ ] Record the owner's 8 December 2026 direction to deliver Supervisor and
      resources, and the subsequent publication decision. It supersedes the
      historical panel exclusions above. Provider balances, automatic resource
      warning input and in-place project-folder changes remain deferred.
- [ ] Verify the actual normal app and installer on X11 and native Wayland:
      visible sidebar, explicit Supervisor start, project changes, GUI
      quit/reopen, identical original pane/process births and zero foreground input.
- [ ] Exercise save-before-create, uncertain session state, duplicate recovery
      prevention, stale/partial readings, bounded retained state, PID reuse,
      accessible resource descriptions and sidebar focus during older jobs.
- [ ] Record host/process memory separately, label RSS and attribution limits,
      and attach the actual bounded collector overhead observation.
- [ ] Keep release-scoped functional evidence separate from the historical
      full manual/human catalogue; retain original methods, dates, versions and
      unperformed rows. Do not relabel historical evidence as fresh execution.

For the 1.5.0 workspace/readability milestone, also complete every
[019 WM-01–WM-11](../specs/019-workspace-management/spec.md) row and
[020 UI-01](../specs/020-interface-readability/spec.md) on both displays. These
IDs are mandatory in the additional release-row list; earlier release passes
do not satisfy them. Record native controls separately from fixture setup,
normal entry-point mapping separately from API activation, and configuration
rollback separately from package downgrade. Preserve unexplained failed probes
and their review disposition, even if a later diagnostic passes. Include the
actual installed package/source coexistence receipts and the owner's reading
trial; automated contrast or a rendered preview does not establish that trial.

## Publish and verify

- [ ] Obtain the release decision and run the documented
      [release command](../scripts/ops/README.md) against the verified commit
      on `main`. Confirm the release tag resolves to that commit.
- [ ] Verify the published notes and source archive SHA-256. Confirm the
      completed checklist, acceptance report and pinned installation
      instructions are available from the release.
- [ ] Record the separate decisions on public `.deb` distribution and moving
      `stable`. If a stable move is authorized, use `scripts/ops/move-stable.sh`
      and verify the remote tag. Otherwise record the unchanged checkpoint;
      publication alone does not authorize either action.
