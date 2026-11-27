# Deleting groups (004)

**Status:** approved 2026-11-27 by the project owner; implemented.
**Decision owner:** project owner.
**Relationship to the MVP:** specification §3.1 states that "no destructive group-deletion
workflow is required". Required, but not forbidden — the owner hit the gap when a stray empty
group could not be removed from the navigator.

## Problem

Groups can be created and renamed but never removed, so a typo in a group name leaves a
permanent entry. The owner encountered one and had no way to clear it.

## Decision

| Decision | Choice | Rejected alternative |
|---|---|---|
| Which groups can be deleted | Only empty ones | Deleting a group with projects, cascading or silently reparenting them |
| Confirmation | Modal confirm naming the group | Immediate deletion from the context menu |
| What a delete changes | Only `config.json` and the navigator | Moving, touching or re-creating project directories, sessions or tabs |

A group holding projects is refused with an explanation. Removing its projects first already
exists, and moving a project between groups is unchanged, so no new data-loss path is added.

## Functional requirements

- **FR-1** The navigator offers **Delete Group** on a group's context menu.
- **FR-2** An empty group is deleted after a confirmation that names it and states that
  projects, files and sessions are unaffected.
- **FR-3** A group containing projects is refused, with a message saying so; nothing changes.
- **FR-4** The deletion is persisted through the normal atomic config write and reflected in the
  navigator immediately. Cancelling or a failed write changes nothing.
- **FR-5** Deleting a group never touches the filesystem outside the config file, never ends a
  session, and never removes a project.

## Acceptance

| Check | Result |
|---|---|
| Delete an empty group from the context menu | PASS — gone from navigator and `config.json` after restart |
| Try to delete a group with projects | PASS — refused with "Group is not empty" |
| Cancel the confirmation | PASS — group remains |
| Unknown group id | PASS — no change |

Covered by `tests/unit/test_group_deletion.py` (4 tests).
