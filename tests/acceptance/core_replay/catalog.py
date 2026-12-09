"""Complete release inventory; driver receipts never replace missing milestone evidence."""

from __future__ import annotations

from typing import NamedTuple

from common import HERE, MILESTONE_IDS, NEW_IDS, load_json


FEATURE_FILTER = (
    "menu_load_prunes_only_after_complete_discovery or stale_load_discovery_cannot_replace_the_current_layout or "
    "failed_ownership_cleanup_can_retry or layout_load_over_capacity_keeps_current_tabs_and_disk_state or "
    "recovery_discards_stale_or_dismissed_verification or a_terminal_cannot_have_two_ownership_records or "
    "outside_ownership_limit_preserves_the_last_valid_config or marks_path_uses_metadata_without_terminal_text_or_tmux_commands"
)


class Job(NamedTuple):
    name: str
    runner: str
    arguments: tuple[str, ...]
    logs: tuple[str, ...]
    unit: bool = False
    contract: bool = False
    blocked: str | None = None


def jobs(backend: str) -> list[Job]:
    selected = []

    def add(name, folder, operation, stems, *extra, runner="run.py", unit=False, contract=False, blocked=None):
        selected.append(Job(name, folder + "/" + runner, (operation, *extra),
                            tuple(f"{folder}/{backend}-{stem}.log" for stem in stems.split()), unit, contract, blocked))

    add("workspace", "inherited/workspace", "workspace", "workspace-exercise workspace-restart")
    for name in ("lifecycle", "clipboard", "files", "config-error", "f4b", "grid", "pointer", "programs", "owner"):
        add(name, "inherited/" + name, name, name)
    add("agents", "inherited/agents", "agents", "agents", blocked="Live authenticated agent cases require a separate explicit owner operation; no provider code or credentials supplied")
    add("features-keys", "inherited/features", "keys", "keys")
    add("features-viewer", "inherited/features", "viewer", "viewer")
    add("features-activity", "inherited/features", "exercise", "exercise restart")
    add("features-unit", "inherited/features", "pytest", "pytest", "-p", "no:cacheprovider",
        *(f"tests/unit/test_{name}.py" for name in ("activity", "activity_observer", "history_keyboard", "history_wheel", "live_activity")), unit=True)
    add("verified-created", "inherited/lifecycle-live-verified", "lifecycle", "lifecycle")
    add("key-policy", "keys", "key-regression", "keys", runner="direct-run.py")
    add("policy-unit", "policy", "pytest", "pytest", "-p", "no:cacheprovider", "tests/unit/test_key_policy.py", unit=True)
    add("switcher-targets", "switcher", "targets", "targets")
    add("switcher-contract", "switcher-contract", "contract", "contract", contract=True)
    add("switcher-lifecycle", "switcher-contract", "lifecycle", "lifecycle", contract=True, unit=True)
    add("ownership-created", f"exact-features/{backend}-created", "ownership", "created-create created-restart")
    add("ownership-lifecycle", f"exact-features/{backend}-ownership-trace", "ownership", "ownership-load ownership-restart")
    add("manual-marks", f"exact-features/{backend}-marks-trace", "marked", "marked-exercise marked-restart")
    add("ownership-unit", "exact-features/focused", "pytest", "pytest", "-vv", "-p", "no:cacheprovider",
        "tests/unit/test_config.py", "tests/unit/test_layouts_controller.py", "tests/unit/test_recovery.py",
        "tests/unit/test_recovery_controller.py", "tests/unit/test_state.py", "-k", FEATURE_FILTER, unit=True)
    add("strict-compatibility", backend + "-compat", "compatibility", "compatibility")
    add("continuity", "newer", "continuity", "continuity-initial continuity-restart")
    for name in ("normal-launch", "terminal-menu", "files-menu", "overview", "history-find", "config-recovery", "navigator", "viewer-navigation", "containment"):
        add(name, "newer", name, name)
    return selected


def rules() -> dict:
    matrix = load_json(HERE / "inherited-checks.json")
    mapping = {"features/keys": "features-keys", "features/viewer": "features-viewer",
               "features/exercise": "features-activity", "features/restart": "features-activity",
               "features/pytest": "features-unit", "keys/keys": "key-policy", "policy/pytest": "policy-unit",
               "switcher/targets": "switcher-targets", "switcher-contract/contract": "switcher-contract",
               "switcher-contract/lifecycle": "switcher-lifecycle", "lifecycle-live-verified/lifecycle": "verified-created",
               "workspace/workspace-exercise": "workspace", "workspace/workspace-restart": "workspace"}
    for row in matrix.values():
        for source in row["sources"]:
            stem = source.pop("stem")
            source["job"] = mapping.get(stem, stem.split("/")[0])
            folder, name = stem.split("/")
            source["log"] = ("" if folder in {"keys", "policy", "switcher", "switcher-contract"} else "inherited/") + folder + "/{backend}-" + name + ".log"
    ownership = ["aterm/recovery_controller.py", "aterm/layouts_controller.py", "aterm/app.py", "aterm/config.py",
                 "aterm/model.py", "aterm/recovery.py", "aterm/state.py", "aterm/tmux.py", "aterm/workspace.py"]
    marks = ["aterm/marked.py", "aterm/navigator.py", "aterm/state.py", "aterm/workspace.py", "aterm/config.py"]

    def source(job, log, *checks):
        return {"job": job, "log": log, "checks": list(checks)}

    created = "exact-features/{backend}-created/{backend}-created-create.log"
    recovered = "exact-features/{backend}-created/{backend}-created-restart.log"
    load = "exact-features/{backend}-ownership-trace/{backend}-ownership-load.log"
    recovery = "exact-features/{backend}-ownership-trace/{backend}-ownership-restart.log"
    manual = "exact-features/{backend}-marks-trace/{backend}-marked-exercise.log"
    after = "exact-features/{backend}-marks-trace/{backend}-marked-restart.log"
    unit = "exact-features/focused/{backend}-pytest.log"
    additions = {
        "010/SC-001": [source("ownership-created", created, "terminal.created-after-save", "terminal.created-record-persisted", "ownership.retained", "ownership.same-pane-after-quit"),
                       source("ownership-created", recovered, "ownership.same-pane-before-recovery", "recovery.same-terminal-reattached", "recovery.same-pane", "recovery.durable-ownership"),
                       source("ownership-lifecycle", recovery, "recovery.empty-layout", "recovery.empty-load-disabled", "recovery.add-project")],
        "010/SC-002": [source("ownership-created", recovered, "recovery.no-close-or-kill"),
                       source("ownership-lifecycle", recovery, "ownership.archive-not-adopted", "bulk.scope", "bulk.visible-ended", "bulk.unlisted-pane-survives")],
        "010/SC-003": [source("ownership-lifecycle", recovery, "recovery.order", "recovery.failed-write", "recovery.prior-association", "recovery.no-create-or-kill")],
        "010/SC-004": [source("strict-compatibility", "{backend}-compat/{backend}-compatibility.log", "@schema")],
        "010/SC-005": [source("ownership-unit", unit, "@ownership-tests"), source("ownership-lifecycle", load, "ownership.retained")],
        "007/SC-001": [source("manual-marks", manual, "mark.saved-label", "mark.group-counts", "mark.write-rollback"), source("manual-marks", after, "mark.explicit-clear")],
        "007/SC-002": [source("manual-marks", manual, "mark.jump-focus", "mark.list-order", "mark.list-focus", "mark.view-keeps-marks")],
        "007/SC-003": [source("manual-marks", after, "mark.restart", "mark.retained", "mark.hidden-excluded", "mark.recovered-label", "mark.explicit-clear", "mark.same-panes")],
        "007/SC-004": [source("ownership-unit", unit, "@marks-tests"), source("manual-marks", manual, "mark.no-tmux-operations", "mark.no-pty-input"), source("manual-marks", after, "mark.clear-no-tmux", "mark.no-pty-input")],
        "007/SC-005": [source("manual-marks", manual, "mark.keyboard-view-menu", "mark.list-order", "mark.list-focus", "mark.saved-label", "mark.group-counts")],
    }
    for name, sources in additions.items():
        matrix[name] = {"paths": marks if name.startswith("007/") else ownership, "sources": sources}
    newer = {
        "016/SC-001": [("continuity", "continuity-initial", ("open_file", "dirty", "cancel_keeps_window", "cancel_keeps_unsaved_text", "save_candidate_is_dirty")),
                       ("continuity", "continuity-restart", ("restore_project_tabs", "missing_file_reported", "discarded_edit_remains_discarded", "saved_edit_returns", "quit_preserves_pane"))],
        "016/SC-002": [("continuity", "continuity-initial", ("drag_pointer", "drag_reordered", "mixed_order", "active_tab_preserved")),
                       ("continuity", "continuity-restart", ("mixed_order_after_restart", "named_layout_order", "same_pane"))],
        "016/SC-003": [("terminal-menu", "terminal-menu", ("labels.normal", "rename.menu", "rename.dialog-clicked-name", "rename.keeps-active-tab", "rename.cancel", "rename.only-clicked", "rename.same-panes", "labels.long-accessible"))],
        "016/SC-004": [("files-menu", "files-menu", ("projects.alphabetical", "projects.order-after-rename", "files.same-five-actions", "files.clipboard", "files.selection-unchanged", "files.no-open-or-expand"))],
        "016/SC-005": [("containment", "containment", ())],
        "016/SC-006": [],
        "008/SC-006": [("overview", "overview", ("overview.native-display", "overview.no-pty-input", "overview.input-after-jump"))],
        "009/SC-006": [("history-find", "history-find", ("find.display", "find.literal-field", "find.next", "find.previous", "find.same-pane", "find.still-no-program-input", "find.replacement-unmodified"))],
        "BL-A3/Type-ahead": [("navigator", "navigator", ("navigator.prefix", "navigator.duplicate-next", "navigator.duplicate-previous", "terminal.no-prefix-bytes", "terminal.input-after-activation"))],
        "BL-D3/Viewer navigation": [("viewer-navigation", "viewer-navigation", ("viewer.find-first", "viewer.find-next", "viewer.find-previous", "viewer.line-jump", "viewer.navigation-keeps-edits", "terminal.no-viewer-bytes"))],
        "BL-D12/Viewer wrap": [("viewer-navigation", "viewer-navigation", ("viewer.wrap-default", "viewer.wrap-enabled", "viewer.wrap-first-line", "viewer.wrap-reflow", "viewer.wrap-logical-gutter", "viewer.wrap-copy", "viewer.save-original-bytes", "viewer.wrap-reset-on-reopen"))],
        "BL-P2/Startup restore": [("config-recovery", "config-recovery", ("cancelled.files-kept", "cancelled.panes-kept", "restored.unreadable-kept", "restored.exact-copy", "restored.backup-exact-fixture", "restored.panes-kept"))],
    }
    for name, cases in newer.items():
        matrix[name] = {"paths": ["aterm/app.py", "aterm/workspace.py", "aterm/config.py", "aterm/model.py"],
                        "sources": [source(job, "newer/{backend}-" + log + ".log", *checks) for job, log, checks in cases]}
    for name in ("C-01", "C-02", "C-03", "C-04", "008/SC-005"):
        matrix[name]["pending_condition"] = "Fresh uncoached person/owner observations and verbatim answers are absent; screenshots and scripted labels do not satisfy them"
    for name in ("B4", "D8", "008/SC-002"):
        matrix[name]["pending_condition"] = "Authenticated live Claude/Codex terminal cases were not run; no credentials, login automation or provider exception supplied"
    matrix["016/SC-005"]["pending_condition"] = "Actual comparable v1.0 success/cancel/failure/timeout teardown evidence is not supplied; current containment is supporting only"
    matrix["016/SC-006"]["pending_condition"] = "Needs exact-candidate installed/new-row evidence plus actual pinned v1.0 rollback receipt; no v1.2 substitution"
    # These retained 1.3 drivers do not exercise the 1.5 workspace/readability
    # requirements. Keep each new requirement visible and unperformed; only
    # independently recorded exact-candidate feature evidence can satisfy it.
    for name in sorted(MILESTONE_IDS):
        matrix[name] = {"paths": ["aterm", "specs/019-workspace-management", "specs/020-interface-readability"],
                        "sources": [],
                        "pending_condition": "Requires separate exact-candidate workspace/readability native and installed-app receipts on this display; retained core jobs do not satisfy this requirement"}
    if len(matrix) != 98 or not (NEW_IDS | MILESTONE_IDS) <= set(matrix):
        raise ValueError("incomplete 196-pair replay plan")
    return matrix
