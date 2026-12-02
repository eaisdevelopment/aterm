# Plan for the terminal switcher and keyboard policy

**Delivery** — FEAT-01 implements the approved D-05(2) policy. FEAT-02 requires D-05(1), FEAT-01, ARC-02 and UX-13. Use the UX-12 StateStore vocabulary for the displayed status.

## Constitution check

| Principle | Design check |
| --- | --- |
| I | The switcher implements the MVP project switching capability with the owner's D-05(1) approval. Each future chord and later behavior has its own scope decision. |
| II | Result activation selects an existing tab and keeps the tmux session and pane. All foreground input follows the normal VTE route. |
| III | The switcher uses stable IDs from the in-memory hierarchy and StateStore status. Selection and filter text are ephemeral. |
| IV | Result building and filtering are local in-memory operations. The existing workspace owns any file-tree refresh following an explicit project selection. |
| V | Use real integrated display paths, report native input mechanisms, and trace target widget, terminal ID, PTY bytes and command behavior. |

## Implementation

1. Add the focused-VTE F10 route in `aterm/app.py` and preserve the established clipboard routing in `aterm/terminal.py`. Gio application actions own approved shortcuts. Write the accelerator and key-handler policy check before enabling a new binding.
2. Build a modal GTK search surface in `aterm/terminal_switcher.py`. Supply rows and updates from StateStore in `aterm/app.py`. Use the pure `project_path_context` helper from `aterm/model.py` for repeated names and stable IDs for residual collisions.
3. Keep search, result list and activation on the GTK thread. Bind pending rows to the current layout generation. Explicit activation selects the exact project and terminal through `aterm/navigator.py` and `aterm/workspace.py`. Keep previous focus and any background focus request ordered so Escape restores the original widget even when other completions run.
4. Add the menu entry and the candidate chord only for the approved feature. Verify claimed or forwarded keys before signing D8. Update the interaction contract, the relevant MVP keyboard wording and the delivery ledger alongside the acceptance evidence.

## Verification

Seed six projects with ten terminals each for SC-003. Repeat project basenames in different parent directories and repeat terminal names across projects. In each search, record the expected IDs, filter text, counted key presses and resulting focus. Capture duplicate-name and residual-path collision cases. SC-005 separately records the operator trial or owner usage observation with 24 terminals.

For D8, run repeatable input traces on X11 and native Wayland using isolated configs and tmux servers. Report each program and the observed key route. Use a raw-input fixture for byte identity and verify that tmux retains its prefix. The D7 check uses the live GTK entry. Record the tested revision, display server, input mechanism and owner sign-off.
