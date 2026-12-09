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

- **UI-006 (owner trial correction, 9 December 2026):** The owner rejected a
  content-wide sidebar and explicitly capped it at **15% of ATerm's total
  available window width**, including after resize, text scaling and manual
  divider movement. Preserve terminal space. Reflow sidebar controls/labels
  within that cap; show process details as wrapped vertical rows with visible
  Process/CPU/RAM sort controls when the full table cannot fit. Retain every
  field, sorting semantics, accessible text and focus. Avoid horizontal scrolling;
  vertical overflow remains accessible within the narrow panel. A manual
  narrower divider is allowed. Do not enlarge the panel to fit wider content.
  Initially reserve space for the bounded resource summary before giving spare
  height to Supervisor; both sections remain manually resizable. This replaces
  spec 018's original equal-height default to avoid unnecessary outer scrolling.

Plan: reuse GTK3 CSS on explicitly tagged chrome and existing renderers. The
constitution check passes under the owner-approved UI-only scope; no new data
store, network service, provider or terminal setting is added by this task.

Acceptance is NOT VERIFIED until integrated native checks pass. HTML ratios
and widget assertions alone are insufficient for UI-005.
