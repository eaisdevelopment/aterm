# Supervisor and local resource sidebar

Owner direction: 8 December 2026. BL-D14 and BL-D18 are required delivery work.
Provider balances, automatic resource-warning input (BL-D19), and in-place
project-folder changes (BL-D8) remain deferred. This specification implements
the visible panels omitted from 1.3.0–1.3.2; it does not relabel those releases.

## Visible behaviour

- The normal application opens with a right sidebar spanning the workspace's
  height: **Supervisor** above, **Resources & Events** below. The owner's
  9 December readability trial supersedes the initial equal-height default:
  allocate enough height to the bounded resource summary where space allows,
  and cap sidebar width at 15% as specified by UI-006 in spec 020. Both dividers
  remain adjustable within that width cap. **View → Supervisor and Resources** hides/shows the sidebar without
  closing its session. Existing saved window geometry remains respected.
- **Start Supervisor** explicitly opens an ordinary shell. No provider login,
  agent template, launch preset or automatically typed command is involved.
  A previously recorded live Supervisor reconnects on application startup.
  An ended or unverified session is labelled accordingly; uncertainty never
  authorizes a replacement. After a verified end, an explicit Start creates
  a new identity and retains previous ownership for recovery.
- Supervisor is independent of project selection and saved layouts. Ownership
  is atomically persisted before creation using schema 4's existing outside
  terminal inventory, under the reserved project identity `p_aterm_supervisor`.
  It is available through terminal recovery on older compatible versions.
  In this version the current Supervisor's recovery row explains that it is
  already in the panel and disables duplicate recovery into a project tab.
  Closing the GUI destroys only its attachment client. **Quit and Close All
  Sessions** retains its documented current-layout scope; Supervisor is outside
  that layout. The panel tooltip and guide explain using `exit` to end it.
- No background operation steals keyboard focus. User input goes to the
  focused terminal; resource sampling never sends terminal input.

## Resource observations

- Sample off the GTK thread every five seconds, with at most one sample in
  flight. Read host CPU busy percentage, 1/5/15-minute load, RAM total and
  available, and swap total/free. RAM used is total minus available.
- Show the current ATerm process RSS, tmux server RSS, reported pane-history
  storage, session/pane counts, and the 20 largest resident processes. Process
  rows show PID, kernel process basename, CPU delta, RSS, and verified current
  project/terminal attribution or **Unassigned**. Do not read argv, environment,
  terminal contents, clipboard, entered commands or agent state.
- Process CPU uses monotonic deltas with PID/start ticks as identity; 100% is
  one logical CPU. The first delta is unavailable, not zero. Host CPU is an
  aggregate percentage. RSS and summed project RSS explicitly include shared
  pages; neither is presented as unique physical RAM or a memory-leak diagnosis.
- Follow current parent ancestry only from verified pane PID/start ticks.
  Missing, reparented, unreadable or ambiguous processes remain unassigned.
  Changing layouts invalidates in-flight attribution, including colliding
  project IDs with different terminals.
- Show independent project resource indicators using the existing green,
  yellow and red colours, distinct from activity badges. Text/accessibility
  and tooltips identify **Low**, **Elevated**, **High**, or **Unknown**.
  Elevated means CPU ≥50% of one core or summed RSS ≥2 GiB; high means CPU
  ≥100% of one core or summed RSS ≥4 GiB. These presentation thresholds report
  consumption, not a fault, leak, agent progress or automatic action.
- Age readings while the window stays open. After 15 seconds, or on a sampling
  failure, retain existing numbers with **Stale** and unknown project indicators.
  Unavailable metrics remain explicit. A partial tmux answer cannot report a
  fresh zero count or absence events.
- Record observed pane identity transitions only after successful complete
  observations. Retain 32 timestamped events and a per-run event count; show
  the most recent three. Observations are not historical process-death causes.
- Bound enumeration to 8,192 process entries and 1.5 seconds of enumeration,
  ancestry to 128 links, tmux to 1,024 pane rows / 128 KiB / two seconds, and
  visible rows to 20. Retain only the preceding process baseline. Partial
  results are labelled; a closed widget discards late results.

## Acceptance

| Check | Required evidence |
| --- | --- |
| SR-01 | Normal mapped app, visible/resizable sidebar within UI-006's width cap and content-aware height allocation; reversible View toggle. |
| SR-02 | Explicit Supervisor start persists before creation; failed save creates no session; ambiguous state refuses replacement. |
| SR-03 | Supervisor identity survives GUI quit/reopen and project changes, alongside the original project pane/process. |
| SR-04 | Actual foreground reader receives zero bytes during creation, monitoring, project switching and restart; keyboard focus preserved. |
| SR-05 | Real procfs/tmux readings; zero versus unavailable; CPU identity/delta, bounded churn and history; no stale PID attribution. |
| SR-06 | Stale ageing, failed/partial sources, layout replacement and late destruction callbacks are exercised. |
| SR-07 | Project usage indicators have independent accessible descriptions; no automatic warning input. |
| SR-08 | Measured collector CPU/RSS and finite test scope cleanup, with the measured fixture and duration recorded. |

Exercise live panel behaviour on X11 and native Wayland with private config,
tmux, D-Bus and displays. Use bounded services or disposable containers; no
owner terminal, profile or service may be changed by acceptance tests.
