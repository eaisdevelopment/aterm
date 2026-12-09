# ATerm interface readability — research and proposed direction

Date: 8 December 2026. Published baseline inspected:
`3fc5c1919b96bd27a41a161717b1787fa999133d` (1.4.0).

The owner reports that the interface's mostly uniform black/white text is hard
to scan and asks for research into color, boldness and emphasis. The owner
explicitly limits this work to **ATerm's interface**. This is research and a
reviewable design study, not a shipped application change or a new release.

## Scope

Include group/project and file lists, terminal/file **tab labels**, panel
headings, resource labels and values, event metadata, menus, dialogs and focus
indicators. Exclude VTE-rendered terminal content, ANSI colors, terminal fonts,
shell/application output, tmux settings, process/session behavior, and file
contents. A global window font/color rule would risk crossing this boundary.

The existing BL-D6 font/zoom packet concerns additional surfaces and remains
historical context. This dated interface readability report supports investigating
UI emphasis; it does not authorize terminal zoom or a terminal palette change.
BL-D25 tab indicators and BL-D32 named events are separate pending requests.
The preview uses illustrative status/event labels without claiming those features
have shipped. The existing layout, event semantics and resource thresholds are
not implementation changes in this research branch.

## Local findings

- `aterm/app.py` already gives panel headings bold markup. It does not provide a
  consistent hierarchy for all other surfaces.
- `aterm/navigator.py` renders group and project names through the same renderer.
  Additional status summaries use `<small>`, without a coordinated role system.
- `aterm/resource_view.py` creates freshness, host metrics, application metrics,
  session counts and event text with the same `_label` helper. Names, labels,
  changing numbers and timestamps consequently have similar visual emphasis.
- `aterm/workspace.py` and `aterm/terminal_status.py` provide tab names and status
  labels. Tab-label styling is a valid interface surface; the embedded VTE is not.
- `aterm/activity.py`, `aterm/resource_monitor.py` and `aterm/resource_view.py`
  contain fixed blue/green/amber/red/gray colors. They do not select different
  foreground colors for light, dark and selected backgrounds.
- Current colors alone do not prove current UI text fails contrast. For example,
  the small activity dot is a graphic, while the adjacent text inherits GTK colors.
  The fixed colors would mostly fall below 4.5:1 if reused as normal-size text
  against white or the proposed dark panel. Do not simply color whole rows with
  those values. Selected backgrounds need their own checks as well.

This is source inspection. The owner's exact active GTK theme, physical display,
brightness, eyesight and preferred reading size were not measured. No configured
knowledge vault was found in the repository's documented/common locations;
project records and primary design/accessibility sources provide the grounding.
Runtime configuration and credentials are N/A: no live app/profile is used.

## Research findings and their application

| Primary source | Finding | Application to ATerm |
| --- | --- | --- |
| [GNOME typography](https://developer.gnome.org/hig/guidelines/typography.html) | System fonts, restrained variants and weights, and relative styles support readable desktop UI. | Keep the user's UI font and scale. Establish a small hierarchy; avoid an all-bold or all-color interface. |
| [GNOME UI styling](https://developer.gnome.org/hig/guidelines/ui-styling.html) | Follow system appearance where appropriate and test high contrast. | Support light/dark through role values and respect accessibility themes. New appearance settings are not required by this proposal. |
| [Carbon productive typography](https://www.carbondesignsystem.com/building-blocks/foundations/typography/style-strategies) | Work-focused interfaces need compact, task-oriented typography. | Keep names and tables compact; use weight, alignment and spacing before large display type. |
| [Carbon color roles](https://www.carbondesignsystem.com/building-blocks/foundations/color/tokens) | Primary, secondary, helper and interaction text have separate roles. | Give labels, values, timestamps and selections predictable roles across panels. Do not copy tokens without checking their actual background. |
| [WCAG 2.2 text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) | Normal text has a 4.5:1 minimum; large text has a 3:1 exception. | Use 4.5:1 for all readable UI text, including supporting information; do not treat small bold labels as large text. |
| [Enhanced contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-enhanced.html) | Normal text can target 7:1 for stronger accessibility. | Aim for at least 7:1 on primary names/values, while preserving useful hierarchy. |
| [Use of color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) | Meaning cannot depend on color alone. | Preserve written state labels, shapes and selection indicators; keep resource and activity meanings distinct. |
| [Non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) | Essential control/state cues need 3:1 against adjacent colors. | Check focus rings, selected indicators and meaningful status glyphs, not every decorative divider. |

WCAG is used here as an explicit design/testing reference for the desktop UI.
These contrast measurements are not a claim of full WCAG conformance.
Current GNOME examples often use GTK4/libadwaita: ATerm remains GTK3. Reuse
GTK3 theme colors and widget states rather than introducing a toolkit migration.
[GTK3 CSS reference](https://docs.gtk.org/gtk3/css-overview.html).

## Recommended first direction: balanced hierarchy

| Element | Proposed emphasis | Why |
| --- | --- | --- |
| Panel titles and group headers | Blue heading role, semibold 600, existing scale | Makes the interface structure easy to scan. |
| Selected project and active tab name | Primary/selected foreground, semibold, a visible selection mark | Identifies the current work independently of hue. Selection and actual keyboard focus remain different states. |
| Other project/file/tab names | Primary text, regular 400 | Keeps everyday content readable without competing with the current selection. |
| Important metric values | Primary text, semibold, aligned/tabular digits | Numbers stand out from their labels and remain stable while updating. Only key readouts get this weight; entire process tables stay regular. |
| Field names and table headers | Teal field role; distinct from neutral values | Makes names such as CPU, RAM and State immediately distinguishable from their values. |
| Units and contextual descriptions | Secondary text, regular, same useful base size | Organizes information without making it faint. |
| Timestamps, paths and supporting details | Supporting tone, regular; retain 4.5:1 or better | Reduces prominence without making information unreadable. Do not achieve this by arbitrary opacity. |
| Links and active indicators | Restrained blue accent | Makes interaction recognizable; preserve non-color cues. |
| Resource/activity/operation statuses | Small semantic accent plus explicit label/shape | Preserves meaning without coloring all text or making normal measurements look like errors. |

For dark appearance, stronger emphasis is lighter text; for light appearance it
is darker text. Brighter is not a universal readability rule. Avoid pure-white
emphasis everywhere, decorative rainbow file names, all-capital headings, italics,
unreadable gray placeholders and color changes on every metric refresh.

Existing activity colors describe **recency**, and resource colors describe
**consumption**. Neither is proof of health, progress or a fault. Their semantic
mapping must not be changed by a styling pass. Fresh/stale/unknown information
stays readable; unknown is not the same as an inactive/disabled control.

## Reference palette for the design study

These are measured starting values for the schematic preview, not a replacement
for every installed GTK theme. A future GTK implementation must resolve theme
roles and check actual normal/selected/backdrop backgrounds. Honor high-contrast
themes instead of forcing these reference colors over them.

| Role | Light | Dark |
| --- | --- | --- |
| Main surface | `#F7F8FA` | `#191D24` |
| Panel surface | `#FFFFFF` | `#202630` |
| Raised/readout surface | `#EEF1F5` | `#2A3240` |
| Primary text | `#202833` | `#E8EDF4` |
| Secondary text | `#4B586A` | `#B5C0CE` |
| Supporting text | `#59687A` | `#9AA7B7` |
| Section/group headings | `#23488F` | `#A7C5FF` |
| Field names/table headers | `#0E6864` | `#7ED6CF` |
| Accent/focus | `#1D4ED8` | `#8AB4FF` |
| Selected surface | `#E5EDFF` | `#273B59` |
| Selected text | `#153E9D` | `#DBEAFE` |
| Green status variant | `#166534` | `#86D99E` |
| Amber status variant | `#854D0E` | `#F6CC78` |
| Red status variant | `#B42318` | `#FFABAB` |

## Concrete preview and verification

[Open the local interactive comparison](../../ui-readability-preview.html).

It provides light/dark and flat/balanced/stronger controls using the same sample.
Flat is a schematic comparison, not a screenshot of the installed app. Stronger
raises secondary text to primary and uses 700-weight headings; balanced uses
regular 400 and semibold 600. The preview has no external assets or network calls,
provider connection, file operations or terminal widget. Its inert application
controls are clearly illustrative. The terminal area is explicitly excluded.

The preview uses 14 CSS px for reproducible browser inspection. This is not a
proposal to hard-code a 14px GTK font or to change any terminal font. Actual GTK
work should inherit system settings and express necessary variations relatively.

Browser inspection exercised the controls and checked 93 enabled text-bearing
elements against their actual opaque ancestor backgrounds per theme/treatment:

| Appearance/treatment | Lowest sampled text contrast | Lowest sampled primary contrast | Below 4.5:1 |
| --- | --- | --- | --- |
| Light / balanced | 5.03:1 | 7.74:1 | 0 |
| Light / stronger | 5.03:1 | 7.74:1 | 0 |
| Dark / balanced | 5.27:1 | 7.41:1 | 0 |
| Dark / stronger | 5.27:1 | 7.41:1 | 0 |

The browser measurement uses WCAG sRGB relative luminance and contrast. It does
not measure glyph antialiasing, physical brightness or human reading performance.
Disabled mock actions are excluded from this enabled-text sample. This is a
focused audit of the study, not a complete application accessibility audit.
Results are retained in [the contrast record](ui-readability-contrast.json).
Light and dark were visually inspected at 1380×1120. A 920px viewport also had
no horizontal document overflow. Theme/treatment buttons updated the intended
state and weights; there were no external resource requests in the inspected page.

## Owner review: revision 2

The owner liked the selected-item backgrounds but found the text colors too
subtle and identified the missing existing Add Terminal control. Revision 2:

- Restores **+ in Website** above the tab strip, matching the existing
  `_sync_add_terminal_button()` label in `aterm/app.py`. This illustrative
  preview button does not create a terminal.
- Uses blue for section/group headings and folder names, teal for field names
  and column headers, and neutral semibold text for key values. Headings remain
  visibly structural; they are not links. Supporting text stays quieter.
- Separates State / Not started, Data / Fresh, Project / Website and resource
  names / values. Color is supplemented by weight, position and labels.
- Preserves both selected background and selected text colors from revision 1.

Both appearances were visually inspected. At 920px width the Add Terminal
control remained inside the workspace and above the tabs, with no horizontal
document overflow. Field and value computed colors differ in both appearances.
The four-state contrast record above and the accompanying JSON describe revision
2; all 93 sampled enabled text elements meet 4.5:1. No external resource requests
were observed. These checks concern the HTML study, not native GTK rendering.

The review copies are kept together in `/home/dev/temp/`: the interactive
`aterm-ui-preview.html`, light/dark PNGs, `aterm-ui-readability.md` and
`aterm-ui-contrast.json`. Revision 1 copies are preserved with `-v1` suffixes.
User-facing review files should remain easy to reach from the home folder.

## Implementation boundaries and future acceptance

Owner decision, 8 December 2026: **revision 2 design approved**, with the reply
“much better - confirm”. Preserve its blue headings, teal field names, semibold
values, selection backgrounds and existing **+ in [project]** control. Approval
applies to ATerm interface styling only. It does not change terminal styling,
approve unrelated features or establish native implementation/release acceptance.

No `aterm/` source, installed application, profile, tmux server or terminal was
modified. Only research files and the self-contained preview are added.

Acceptance checks for implementing the approved direction:

1. Start with native theme roles, two weights and small local text-layout changes.
   Tag only ATerm-owned labels, tab-label containers and cell renderers. Do not
   add global window/font/color rules or selectors reaching VTE/file-content views.
2. GTK tree renderers must handle selected/backdrop states explicitly; clear or
   replace foreground overrides when the theme needs to draw selected text.
   Check status glyphs on every background, including selected rows.
3. Separate metric labels/values and apply the same hierarchy consistently across
   navigator, Files, tab strips, resource tables, event metadata and dialogs.
   This is not approval for new panels, sorting, actions or provider UI work.
4. Verify native X11 and Wayland with light, dark and high-contrast themes, active
   and inactive windows, selected rows and keyboard focus. Test system text/display
   scaling at 100/150/200% and narrow widths. No clipping or loss of keyboard routing.
5. Confirm terminal fonts/colors, PTY input, pane/process identity and file contents
   remain unchanged. Styling must not imply a new action or alter state semantics.
6. Run a short owner reading trial: identify the selected project, active tab,
   largest RAM consumer, stale status and event's project/tab. Record preference
   between balanced and stronger at the actual display and scale.

Recommended starting point: **balanced**. A universal optimum cannot be inferred
from contrast ratios alone. The owner approved the revised preview. Native GTK
rendering, high-contrast behavior and a structured reading trial remain
**not verified**; a production change/release is not claimed by this research.
