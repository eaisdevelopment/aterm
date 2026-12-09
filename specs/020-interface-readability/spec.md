# ATerm interface readability (020)

The owner approved preview revision 2 on 8 December 2026 ("much better -
confirm") and the active delivery goal requests its implementation as a
standalone task. The approved reference and measured palette are recorded in
docs/product/plan/ui-readability-research.md and docs/ui-readability-preview.html.

- **UI-001:** Blue section/group/folder headings, teal field names and table
  headings, semibold key values, supporting context with readable contrast.
  Keep selected-row backgrounds and readable selected text, distinguish selection
  from focus, and preserve the existing + in [project] button and its behavior.
- **UI-002:** Apply styling only to ATerm chrome: navigation/Files rows, labels,
  tab labels, menus, dialogs, resources and management views. Never tag or change
  VTE, Gtk.TextView file contents, terminal fonts/ANSI colors, PTY/session behavior
  or file bytes. No global font/color selectors on windows or terminal ancestors.
- **UI-003:** Resolve light/dark palette from GTK appearance and react to theme
  changes. Respect native HighContrast themes instead of imposing fixed colors.
  Preserve native keyboard focus rings and accessible state labels.
- **UI-004:** Field/value layout uses escaped markup or separate widgets;
  user-controlled names never become markup. Changing numbers do not flash or
  change color unless an already-defined semantic state requires it.
- **UI-005:** Native X11 and Wayland acceptance covers both appearances,
  selected/backdrop/focus states, system scaling and constrained widths. Record
  actual contrast and screenshots. Compare VTE font/colors, viewer bytes, pane
  identity and foreground input before/after; all remain unchanged.

D6 interface text-size controls are a separate requirement (WM-10), not a reason
to style terminal ancestors. The styling module must support that boundary.

- **UI-006 (owner trial, 9 December 2026):** Size the right panel from available
  window space and measured interface text, replacing the fixed narrow default.
  Fit process headings/numeric columns and the bounded resource summary/event
  area without horizontal or outer-panel scrolling at representative desktop
  sizes. Adapt after resize and text-scale changes; preserve a usable terminal
  area, keyboard focus and manual divider changes between geometry changes.
  Long process/ownership names retain their full text in accessible row data
  and tooltips. Bounded process lists can scroll vertically; constrained screens
  retain overflow access rather than forcing the window beyond its display.

Plan: reuse GTK3 CSS on explicitly tagged chrome and existing renderers. The
constitution check passes under the owner-approved UI-only scope; no new data
store, network service, provider or terminal setting is added by this task.

Acceptance is NOT VERIFIED until integrated native checks pass. HTML ratios
and widget assertions alone are insufficient for UI-005.
