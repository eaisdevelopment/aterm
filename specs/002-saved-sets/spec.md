# Saved sets (002)

**Status:** implemented 2026-11-27 as an owner-approved post-MVP extension.
**Decision owner:** project owner.
**Relationship to the MVP:** the MVP keeps one auto-saved hierarchy in
`config.json`. This feature adds explicit, named layouts so the owner can save
and restore a project/terminal arrangement deliberately. It does not replace
automatic persistence.

## Problem

The MVP's single configuration is reliable, but it offers no deliberate
snapshot: experimenting with a different set of projects overwrites the one
hierarchy, and recovery depends on whatever tmux sessions still exist. The owner
asked for named sets that can be saved and loaded explicitly.

## Decisions

| Decision | Choice | Rejected alternative |
|---|---|---|
| Set model | Multiple named sets | One overwrite-only snapshot |
| Missing tmux session on load | Show it as ended; never recreate | Start a replacement shell |
| Effect of loading | Replace the current metadata | Merge into the current list |
| Storage | One JSON file per set under `<config dir>/sets/` | Embed sets in `config.json` |

These preserve the existing invariants: a session is never replaced, project
files are untouched, and loading metadata performs no destructive tmux action.

## Functional requirements

- **FR-1** The user can save the current groups, projects, terminal display
  names, terminal identities, session names and display order under a name.
- **FR-2** Saving a name that already exists overwrites that set after explicit
  confirmation.
- **FR-3** The user can list saved sets, load one, and delete one after explicit
  confirmation.
- **FR-4** Loading replaces the visible groups, projects and terminals with
  the named layout. The same atomic configuration write keeps ownership
  records for omitted terminals whose sessions are live or unknown. After
  persistence succeeds, ATerm detaches the old VTE clients and reconciles the
  loaded layout on the dedicated tmux server. The recovery and capacity rules
  are specified in [spec 010](../010-terminal-ownership/spec.md).
- **FR-5** A loaded terminal whose session is absent is shown as ended and is
  never recreated. A live session is reattached to the same process.
- **FR-6** Sets contain metadata only: no commands, prompts, credentials,
  process memory, or file contents.
- **FR-7** Set files are written atomically with mode `0600`; an invalid or
  corrupt set is skipped when listing and reported as an error if selected.
- **FR-8** The feature must not add a background project watcher, indexing, or
  any other MVP-excluded capability.

## Storage

```text
$XDG_CONFIG_HOME/aterm/
├── config.json
└── sets/
    └── set_<16 hex>.json    # {"name": "...", "groups": [...], "project_order": "alphabetical"}
```

The group schema is identical to `config.json` and is validated by the same
`validate_config_data` path.

## Acceptance

| Check | Result |
|---|---|
| Save the current layout under a new name | PASS — file created; menu refreshed |
| Save the same name again | PASS — same file replaced after confirmation |
| Load a different set | PASS — navigator/config replaced; old tabs destroyed; old tmux session still live |
| Load the original set | PASS — session reattached with the same creation time and pane |
| Delete a set | PASS — file removed; projects/files/sessions unaffected |
| Corrupt/missing set | PASS — listing skips; loading reports an error |
| No tmux creation/kill during load | PASS — unit test spies `run_metadata` |
| Real project, 3 sessions, close/reopen | PASS — `sleep`/`tail`/`sleep` in the ATerm and alfa projects; after save, empty-set load, close, reopen, and restore, session creation times, pane PIDs, commands and cwds were identical; only attachment count changed 0→1 |
| Multi-project navigator | PASS — both projects visible after the navigator pane was given a 220 px minimum height |

Evidence: `tests/acceptance/evidence/saved-sets-*.png`.

## Non-goals

- Saving running processes or restoring their memory.
- Storing commands, agent prompts, or launch templates.
- Automatic set switching, cloud sync, or a background watcher.


WM-06 / D27-D28 extension (8 December 2026): layouts also persist the explicit
alphabetical/manual project display mode. Their project arrays retain manual
order in both modes. Older layouts without the field retain alphabetical display.
This metadata does not change ownership, liveness or the load transaction.
