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

## Publish and verify

- [ ] Obtain the release decision and run the documented
      [release command](../scripts/ops/README.md) against the verified commit
      on `main`. Confirm the release tag resolves to that commit.
- [ ] Check the draft notes and verify the SHA-256 for the published source
      archive. Attach the completed checklist and acceptance report.
- [ ] Verify the published release and pinned installation instructions.
- [ ] Record the owner's sign-off for the rollback checkpoint and move
      `stable` with `scripts/ops/move-stable.sh`. Check the remote tag.
