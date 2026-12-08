# Coordination note — 30 November 2026

Two agents and the owner are working this repository at the same time. This file is the
handshake: what exists, who owns what, how to change something safely, and what is waiting on a
decision. Keep it current; it is the first file a new session should read.

## 1. Where the tree stands

| Ref | Commit | Contents |
|---|---|---|
| `main` | `58c8d51` | 0.2.0 shipped (`v0.2.0`, `stable`), Phases A–D logged, the inotify cause corrected, and every plan artefact |
| `docs/product-plan` | `d26905c` | contains `product_plan.html` and `backlog.md`; fully contained in `main`, kept only until the owner deletes it and closes PR #1 |
| `docs/product-plan-deep` | `58c8d51` | the same commit as `main` after the merge |

**What each plan file is.** `docs/product/plan/product_plan.html` is the **final plan**, not the
integrated draft: it collects the integrated plan (two plans debated on ten topics, then the
owner's ten decisions), Codex's update and the deep pass. `docs/product/backlog.md` is its
companion — the rejected categories, deferrals, an approach not adopted and the parked decisions
the plan does not schedule. `product_plan_codex.html` is Codex's plan as delivered, and
`product_plan_deep.html` is the deep pass alone, kept so its additions can be traced to their
author rather than only seen inside the merged document.

The branches were merged on 30 November 2026 (`58c8d51`). Under the rule in §3, a merge to `main`
is the owner's action, so that merge predates the rule and is not a precedent: from now on a
branch and a pull request, every time.

## 2. Who owns what

| Artefact | Owner | Rule for everyone else |
|---|---|---|
| `aterm/`, `tests/`, `bin/`, CI | any coding session | test-first, suite green, CI green, one phase at a time (`docs/plan-2026-11-30.md`) |
| `docs/plan-2026-11-30.md` | the session that runs the phase | append to §7's execution log; never rewrite another phase's rows |
| `docs/verification-report.md` | the session that produced the evidence | correct a wrong claim in place and say so in the commit, as `9e25d4a` did |
| `docs/product/plan/product_plan.html` (the final plan) and `docs/product/backlog.md` | `aterm-claude`, the plan owner and auditor | other agents add a *separate* file rather than edit these |
| `docs/product/plan/product_plan_deep.html` | `aterm-deep` (this file's author, the implementer) | same rule in reverse |
| `docs/product/backlog.md` | the plan-owner agent | the plan's backlog section is generated from it; propose additions there |

Two rules follow, and both were learned the hard way:

1. **Never rewrite another agent's artifact in place.** Add a sibling file, or an entry the
   original's renderer already understands. Text that two agents edit concurrently loses one of
   them silently.
2. **Correcting a fact is allowed and expected.** When `9e25d4a` found that an inotify note in the
   verification report had read the configured limits instead of the usage, it corrected the note,
   in place, and said so in the commit message — including that the earlier reading was wrong.
   That is the right pattern: the claim belongs to the repository, not to the agent who wrote it.

## 3. Shared conventions, unchanged

- Commits are authored and committed as `Pavlo Sidelov <pavlo@essentialai.uk>`, **no Co-Authored-By
  trailer**.
- **Only the owner merges to `main`.** Every change goes on a branch and through a pull request,
  docs included. The plan merge `58c8d51` and the inotify fix `9e25d4a` predate this rule.
- **Delivery pipeline:** `aterm-deep` implements (the main delivery), `aterm-claude` audits each
  delivery, `acodex` tests it. A change moves forward on the auditor's finding and the tester's
  result, not on the implementer's own say-so.
- Every behavioural change starts with a test that fails for the stated reason. `pyflakes aterm`
  and the full suite must be green, and CI must be green on the pushed commit.
- tmux only ever `-L aterm`; no `kill-server` in application code; sessions outlive the GUI.
- Never kill or restart the owner's running application without telling them first.
- Do not touch `.env`; it is untracked and holds the GitHub token.

## 4. What is waiting, and on whom

| Waiting on | Items | Owner |
|---|---|---|
| Owner decisions D-01…D-14 | each recorded line by line in the plan; D-01(d) — the sign-off that moves `stable` — is the only one that blocks a tag | owner |
| 0.2.1 gate | `REL-01`, the five release-blocking items named in D-01(b) | coding session |
| The comprehension rows | `QLT-50`, release-blocking from 0.2.1 | owner (four rows, ~30 minutes) |
| `RSH-01`, `RSH-02` | real-app probes before the clipboard and attention decisions | coding session, needs the running app |
| Spec 010 draft | `DOC-50` | plan-owner agent |

## 5. What the deep pass added, and why it matters for coordination

`product_plan_deep.html` keeps every item of the integrated plan and adds four the plan did not
carry, each with the evidence behind it named:

- `SEC-13` — this VTE ignores OSC 52, measured; the prerequisite for any mouse mode or
  tmux-buffer bridge.
- `QLT-53` — environment-gated tests: three monitor tests fail on this host because the per-user
  inotify watch quota is exhausted (PyCharm's `fsnotifier` holds 2,078,589 of 2,097,152 watches),
  and pass in CI.
- `PRF-07` — the large-file measurement Phase C recorded as not done.
- `UX-52` — drag reordering, correcting the record: the right-click menu already reorders.

The one factual correction in this note's history: the first version of both `QLT-53` and the
verification report said the inotify limits were *not* exhausted. They had read the configured
limits and the instance count, never the watch usage. Corrected in `9e25d4a` and in the deep plan.

## 6. Handshake checklist for the next session

1. `git log --all --oneline -5` — know who committed what since you last looked.
2. Check `git status` before editing: an untracked `docs/product/` means the plan branch is not
   checked out, and your edit will land on the wrong branch if you commit from here.
3. If you are correcting someone's claim, quote the old text in your commit message and say why it
   was wrong.
4. If you are adding to a shared plan, add a sibling artefact or an entry its renderer understands;
   do not retype its content.
5. Before pushing, re-run the suite and `pyflakes aterm`; CI enforces both, plus a mapped-window
   launch check.
