# JevMCP review pilot

ATerm uses JevMCP as an advisory review for [spec 010](../specs/010-terminal-ownership/spec.md), covering saved-layout ownership and terminal recovery. The [reviewed spec map](../specs/010-terminal-ownership/spec_map.json) identifies the implementation associated with each requirement.

| Stage | Action | Record |
| --- | --- | --- |
| Scope a task | Name the current spec and the requirement and acceptance IDs affected. Record a product decision if the task changes an approved behavior. | Spec revision, task ID, requirements and acceptance rows. |
| Develop and review | On the task checkout, run `validate_spec_map` after a spec or map edit. Run `check_spec_drift` for the changed files mapped to spec 010. For a committed PR, pass the explicit list of files changed against its base. | Candidate SHA, mapped scope, counts, and the disposition of flagged claims. |
| Prepare a release | Run the full spec 010 check on the exact candidate. Use the [release checklist](release-checklist.md) for the acceptance, rollback, and sign-off gates. | Candidate SHA, result and evidence for each confirmed difference. |

Use the absolute path of the task checkout as the MCP tool's `project` and `specs/010-terminal-ownership/spec_map.json` as its `map`. If a check has no mapped claims for the task, record the scope as outside the pilot. Use `preview_spec_check` to see the spec sentences and paired excerpts for TypeSafe. Keep live terminal content, local app state, and private evidence out of the check.

Review flagged claims against the source. Check the enforcing code and the actual call order for claims that cross files, depend on GTK or tmux behavior, or describe an excluded action. Record whether the reference needs correction, the shipped code diverges, or the wording needs a product decision. Attach the result to the task or PR evidence.

JevMCP also offers CI failure triage, code-rule review, and checks of PR descriptions against diffs. When piloting those workflows, preview the data for an approved scope before its first external check. Use a reviewed rule map for code-rule review.

## Pilot baseline

The owner approved this project's external spec check on 7 December 2026 after
reviewing the prepared payload scope: the 58 public spec-010 sentences and
their paired source excerpts. Local app state, terminal contents, credentials
and private runtime evidence remain outside that approved payload. The preview
was recorded in the core release artifacts as `spec010-preview-d1e8328.json`.
This consent does not itself establish a successful checker result or release
acceptance; record the exact checked candidate and actual report separately.

On ATerm 1.0.0 at `b6ab9d1`, the refined map produced 59 answers, including 54 for human review and five classified as accurate. Manual review confirmed two wording differences in FR-004. The terminal switcher opens visible tabs, and recovery lives in the separate **View → Recover Terminals** dialog. The recovery list uses a saved-layout name or the session name as its label. The owner approved documenting the shipped UI and label behavior in FR-004.
