# Core UI evidence gates — BL-D6 and BL-D8

Decision packets for two backlog decisions that cannot be decided from code alone.

- **Base:** `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be`
- **Method:** read-only. Current behaviour taken from the code at that commit, existing evidence
  taken from the repository's own records. No application, service, display or tmux action was
  run, and no usability evidence was produced for this document.
- **Status of both items: unchanged — still evidence-needed.** Nothing here approves, schedules
  or implements either feature. The point is to make the missing evidence specific enough that
  the owner can produce or commission it, and to separate what the code already settles from
  what only a person at a keyboard can settle.

---

## BL-D6 — Font size and zoom

### What the code does today

| Surface | Behaviour at this commit | Reference |
|---|---|---|
| Terminal tab | VTE is created without a font setting, so it renders in VTE's default monospace font at the toolkit's default size | `aterm/terminal.py` (no `set_font*` call) |
| Group grid cell | The same live VTE widgets, reparented; they inherit exactly the terminal's font | `aterm/grid.py` |
| File viewer | `Gtk.TextView` with `set_monospace(True)`, i.e. the theme's monospace family and default size, not a chosen one | `aterm/viewer.py:417` |
| Line-number gutter | Labels carrying the `monospace` style class, sized from the view | `aterm/gutter.py:124` |
| Menus, dialogs, navigator | Ordinary proportional UI text; unaffected by any font decision made for terminals or the viewer | `aterm/navigator.py`, `aterm/dialogs.py` |

There is **no font setting and no zoom control anywhere in the application**: no preference,
no shortcut, no per-terminal override, and nothing persisted. Whatever the desktop's font
settings are, ATerm inherits them and offers no way to change them inside the app.

### Consequences that follow from that

1. **ATerm currently inherits its font defaults.** A user can try desktop font/text-scaling
   settings, whose effects depend on the toolkit and desktop. The app provides no independent
   font control; whether the desktop settings solve a particular case needs observation.
2. **Zoom changes the terminal's geometry, not just its look.** A larger font in a fixed-width
   tab yields fewer columns and rows for the same window, so a full-screen TUI (an agent, `vim`,
   `htop`) reflows. In the grid, larger text shrinks the usable cell content without changing the
   number of cells.
3. **The viewer and the terminal would have to be decided together.** They are different
   toolkits-within-toolkits (VTE vs GTK text view); a size chosen for one does not reach the
   other unless the design says so explicitly.
4. **HiDPI is not the same question as font size.** A scaled display already enlarges both;
   a zoom control would compound with it. The evidence case has to name the scale it was taken
   at, or it cannot be compared with another.
5. **Accessibility has a third route** — the desktop's text-scaling setting — and any ATerm
   control would sit beside it, not replace it.

### Evidence that exists

- The behaviour above, readable in code at this commit.
- The backlog decision itself (`backlog-followup-decisions.md`, BL-D6), which states the gate:
  a dated readability case naming the surface, the display scale and a usable target size.
- No dated readability case exists in `tests/acceptance/results.md` or
  `docs/verification-report.md` for either surface. **This is the gap, and it is the whole gate.**

### What the missing evidence must contain

A dated record, produced by a person at a real display, for **each surface separately**:

1. Display server and scale (X11 or Wayland; 100 %, 125 %, 150 %, 200 %).
2. The surface: terminal tab, group grid cell, file viewer, gutter.
3. The default size observed, and the size the person found comfortable, in points.
4. For the terminal: resulting columns × rows in a tab at a stated window size, and the same in a
   grid cell of a stated grid shape.
5. For the viewer: whether the line-number gutter still aligns, and whether any line wraps.
6. Whether the desktop's own text scaling already solved it, which would change the answer.

### Proposed acceptance checks, if the owner later decides to act

- A recorded case per surface per scale, dated, with the numbers above — the gate itself.
- If a zoom control is approved: terminal and viewer resize independently and predictably;
  the terminal reports its new columns/rows; the grid reflows without losing a cell.
- The choice persists across a restart and is visible in the acceptance record.
- A full-screen TUI in a zoomed terminal remains usable, verified with a real program rather
  than a static screenshot.

### Remaining unknowns

- Whether the owner wants one size for the whole app or per-surface control.
- Whether the answer is "a preference" or "follow the desktop setting and document it" — the
  cheapest correct outcome may be the second, and it should be considered before the first.
- Whether agents in terminals have a *different* readability need from code in the viewer; no
  evidence either way.

---

## BL-D8 — Change a project folder

### What the code does today

| Behaviour | Fact at this commit | Reference |
|---|---|---|
| Project identity | A project is an `id` plus a `name` plus an absolute `path`; the id is generated when the project is created | `aterm/config.py:286`, `aterm/layout_editor.py:226-239` |
| Adding a project | Allocates a new id and takes `os.path.abspath(path)`; the name defaults to the directory's basename | `aterm/layout_editor.py:226-239` |
| Removing a project | Refused while it has terminal tabs; refused if it has unsaved viewer edits; otherwise removes the metadata only | `aterm/layout_editor.py:145-163` |
| Changing the folder | **There is no such operation.** The path is fixed for the life of the project; the only routes today are remove-and-add, which loses the id | (absence: no path setter) |
| Open file viewers | Keyed by absolute path; an open viewer keeps pointing at the file it opened | `aterm/viewer_controller.py` |
| Running shells | Live tmux sessions are addressed by session name; a new shell receives its initial working directory when started | `aterm/tmux.py` |
| Saved layouts | Each layout carries the project paths it had when saved | `aterm/layouts_controller.py` |
| Files pane | Shows the selected project's configured root | `aterm/app.py` |

### Consequences that follow from that

1. **Today the only way to point a project at new files is remove-and-add**, which gives a new
   id. Anything that referenced the old id — a saved layout, an ownership record, a terminal's
   association — no longer matches. The project "moves" as a new one.
2. **Editing project metadata does not change an existing process's working directory.** Shells
   may change their own directory, and a filesystem rename may change the pathname of their
   current directory. ATerm must not imply that a metadata edit submits a `cd` or relocates an
   existing shell or foreground process. Its configured path governs newly started terminals.
3. **Open viewers are already absolute.** They would keep working after a root change if the
   files still exist at their own paths, and keep failing honestly if they do not.
4. **The distinction that must be settled first is intent:** "the files moved on disk" versus
   "this project should point at a different checkout". They look the same to the app and have
   different correct answers.

### Evidence that exists

- The behaviour above, readable in code at this commit.
- The backlog decision (`backlog-followup-decisions.md`, BL-D8) states the scope question and the
  candidate rules for a root-only change.
- No dated record exists of an operator actually needing this, and no case in the acceptance
  records exercises a path change. **This is the gap.**

### What the missing evidence must contain

1. A dated description of the real situation: files moved, or a different checkout, or both.
2. What the operator expects to happen to running shells, to open file tabs, and to saved layouts
   in that situation — in their words, not the app's.
3. Whether the old directory still exists after the change.
4. Whether any saved layout is expected to keep working afterwards, and which one.

### Proposed acceptance checks, if the owner later approves a root-only change

- The project id survives the change; a saved layout that referenced it still does.
- The new root is validated before anything is written; a missing, unreadable or file-not-directory
  target leaves the original root, the workspace and the open viewers untouched.
- A failed configuration write leaves the original root in force.
- Existing shells keep running with their original working directory, and the UI says so.
- Existing viewers keep their absolute targets; a dirty buffer is never discarded.
- New terminals open in the new root.
- Previously saved layouts keep the paths they captured, and the difference is explained where
  the operator meets it.

### Remaining unknowns

- Whether "move the files" is in scope at all, or explicitly out.
- Whether an operator would rather edit the path than remove and re-add, if the cost is losing
  the id — that is a preference, not a fact, and no evidence exists either way.
- How a path change should interact with ownership records (spec 010) that key on sessions and
  projects.

---

## What this packet deliberately does not do

- It does not produce or imply usability evidence. Both items remain **evidence-needed**.
- It does not choose a design, a control, or a preference location.
- It changes no code and adds no test.

## Next step

For each item, either the owner produces the dated record described above — in which case the
decision becomes decidable — or the item stays where it is, with this packet as the statement of
what is missing. No further engineering work is justified by the current evidence.
