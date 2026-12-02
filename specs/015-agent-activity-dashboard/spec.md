# Agent activity dashboard (015)

**Status** — Owner-directed implementation, 2026-12-02.

**Delivery order** — First feature delivery after 0.2.2, ahead of the remaining roadmap.

## Operator goal

When several agents are running across projects, I can see which terminals have
gone quiet, which have produced recent text, and how long ago I last submitted
input. I can go straight to a terminal to decide whether to let it run, give it
input, or investigate repeated activity.

## Monitoring

- Each terminal tab has a **Monitor activity** toggle. The operator enables it
  for terminals where they run agents such as Claude, Codex, Ollama, or Gemini.
  New and existing terminals default to off. ATerm saves the setting per terminal
  and applies it across restarts. Turning it off stops observation and removes
  the terminal from the dashboard immediately.
- Count a newly displayed line of text or a change to the text of an existing
  line in the live terminal. A new line resets the timer even if it repeats a
  previous line. Count the first text update after any period of quiet as soon as
  it occurs.
- Ignore cursor blinking or movement, styling-only changes, scrolling through
  history, switching tabs or projects, and text reflow caused by resizing. A
  redraw of the same text leaves the clock alone. Compare rendered text locally.
  Keep any comparison data bounded and temporary. Store per-terminal
  preferences with no captured terminal text or submitted input in settings
  or logs.
- Observe attached terminals even in hidden tabs and projects. Begin a fresh
  observation interval from a text baseline on enable, startup, or reattach.
  Time before a baseline is available is unobserved. If a monitored terminal
  detaches or its state cannot be verified, show **Activity unavailable**.
  Show **Ended** for an ended session. These rows have a neutral indicator
  and do not accrue quiet time.

## Activity indicators

Measure elapsed time from the latest text update, or from the start of observation
if there has been no update. Use an elapsed-time clock so changes to the system
clock leave the thresholds accurate.

| Elapsed time | Colour | Label |
| --- | --- | --- |
| Under 60 seconds after a text update | Blue | Recent activity |
| Under 60 seconds before the first text update | Neutral | Watching |
| 60 to under 300 seconds | Green | Quiet |
| 300 to under 600 seconds | Yellow | Quiet 5m+ |
| 600 seconds or more | Red | Quiet 10m+ |

Every observed row shows the elapsed time and its label. Where the timer is based
on the observation start, the row says **No update observed** alongside the
elapsed time. The colours describe recency. The operator decides whether a quiet
agent needs input or whether a terminal with recent updates merits investigation.

Record the most recent plain Enter sent by the operator through ATerm while
monitoring is enabled. Display its age as **Since last Enter**, or a dash when
unobserved. This gives the operator context for terminals with ongoing output.
The first version leaves the decision about how long is too long to the operator.

## Dashboard

- Provide one **Activity Dashboard** entry in the main UI. Show a single list of
  monitored terminals across projects. Each row shows the project and terminal
  name, activity label, elapsed time, and time since last Enter. Include the group
  name where project names would be ambiguous.
- Sort red, yellow, green, then blue. Within each quiet band put the longest
  quiet period first. Within blue put the oldest known submission first, followed
  by terminals without a recorded submission. Put neutral rows at the bottom.
- Activating a row opens its project and selects the matching terminal using the
  standard navigation path. Timer and badge updates leave focus where the
  operator put it. Opening a row does not reset its timer or send input.
- Keep project rows in their usual order. Give each project with monitored
  terminals a badge matching the highest-priority indicator among its terminals.
  Supply the corresponding status and terminal name in the tooltip and
  accessible description.

## Optional idle prompt

The terminal tab menu offers **Slave driver** when **Monitor activity** is
enabled. The toggle is off by default and saved per terminal. Turning monitoring
off also turns Slave driver off. After 600 seconds without new text, ATerm
submits the following prompt to the live terminal and sends Enter.

> Did you finish your job? Why are you idle? Sync with peers and colleagues in Slack. Check your pipeline.

Send once per quiet period. New text starts a fresh countdown, and a new
attachment starts from a fresh baseline. Delivery works in background tabs
without changing focus or the operator's **Since last Enter** timer.

## Acceptance

Run these checks on the integrated app on X11 and Wayland, with an isolated
configuration and tmux server. Use a controlled clock for exact threshold tests
and exercise the same behaviour with live shell and agent output.

| Check | Expected result |
| --- | --- |
| Turn monitoring on for an agent terminal and leave a regular shell off. Restart ATerm. | Only the agent terminal appears. Its preference persists and its observation starts from a fresh baseline. |
| Cross 60, 300, and 600 seconds of quiet. Produce a new line after 600 seconds. | The indicators switch at each threshold. The new line immediately resets the row to blue. Project badges track the highest-priority monitored row. |
| Produce new text in a hidden project, and change a line in place in an agent's terminal UI. | Both count as updates. Switching projects, resizing, scrolling, and cursor blinking alone leave the timer unchanged. |
| Press Enter in one monitored terminal and leave another printing without input. | The first terminal's submission timer updates. The other reports its recent text activity and displays a dash for its unobserved input age. |
| Detach, reattach, and end a monitored terminal. | Detached and ended sessions have neutral states. Reattach creates a fresh baseline and keeps the original session. |
| Check a mixed dashboard using the keyboard. Activate a red row. | Priority and elapsed time are readable without colour. The correct terminal opens even when names repeat. Sorting and updates do not redirect input or reset the clock. |

## Roadmap decision

On 2026-12-02 the owner directed implementation of these tasks before the
remaining roadmap. This revises product-plan decision **D-04(d)** and backlog
item **BL-R4** for opt-in observation of text recency. The dashboard uses
observed events and leaves judgments about agent progress, prompt state, or
loops to the operator.
