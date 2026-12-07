"""Read a bounded current snapshot for an explicitly known PID and/or exact unit.

Never enumerate processes/units, inspect tmux, read command lines/environment,
read journals/terminal contents or infer historical pane attribution from a PID.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _test_safety import (
    SafetyError, directory_fd, group_path, process_identity, query_unit, read_at, unit_name,
)


ENUMS = {
    "LoadState": {"loaded", "not-found", "error", "bad-setting", "masked", "merged", "stub"},
    "ActiveState": {"active", "inactive", "activating", "deactivating", "failed", "reloading", "refreshing"},
    "SubState": {"running", "exited", "dead", "failed", "start", "start-pre", "start-post", "stop",
                 "stop-sigterm", "stop-sigkill", "stop-post", "final-sigterm", "final-sigkill", "auto-restart"},
    "Result": {"success", "resources", "protocol", "timeout", "exit-code", "signal", "core-dump",
               "watchdog", "start-limit-hit", "oom-kill", "exec-condition", "skip-condition"},
    "OOMPolicy": {"continue", "stop", "kill"},
}
NUMBERS = ("MainPID", "ExecMainCode", "ExecMainStatus", "MemoryCurrent", "MemoryPeak",
           "TasksCurrent", "CPUUsageNSec")


def unit_evidence(unit: str) -> dict:
    values = query_unit(unit_name(unit))
    evidence = {"unit": unit, "state": "observed", "properties": {}}
    for key, allowed in ENUMS.items():
        evidence["properties"][key] = values.get(key) if values.get(key) in allowed else None
    for key in NUMBERS:
        value = values.get(key, "")
        evidence["properties"][key] = int(value) if re.fullmatch(r"[0-9]{1,20}", value) else None
    group = values.get("ControlGroup")
    evidence["properties"]["ControlGroup"] = str(group_path(group)) if group else None
    # Only evidence from an exact, current group is suitable for current correlation.
    if group and group_path(group).name != unit:
        evidence["properties"]["ControlGroup"] = None
    return evidence


def pid_evidence(pid: int, proc: Path = Path("/proc")) -> dict:
    before = process_identity(pid, proc)
    directory = directory_fd(proc / str(pid))
    try:
        status = {}
        for line in read_at(directory, "status", 32768).decode().splitlines():
            key, separator, value = line.partition(":")
            if separator and key in ("Uid", "Gid", "PPid", "State", "VmRSS", "VmSize", "Threads"):
                if key in status:
                    raise SafetyError("ambiguous process status")
                status[key] = value.strip()
        uid = status.get("Uid", "").split()
        if len(uid) != 4 or any(value != str(os.getuid()) for value in uid):
            raise SafetyError("PID is not owned by this UID")
        evidence = {"pid": pid, "state": "observed", "start_ticks": before[0], "cgroup": before[1],
                    "uid": os.getuid(), "process_state": None}
        state = status.get("State", "").split()
        if state and state[0] in ("R", "S", "D", "Z", "T", "t", "X", "x", "K", "W", "P", "I"):
            evidence["process_state"] = state[0]
        for key in ("PPid", "Threads"):
            value = status.get(key, "")
            evidence[key] = int(value) if re.fullmatch(r"[0-9]{1,20}", value) else None
        for key in ("VmRSS", "VmSize"):
            match = re.fullmatch(r"([0-9]{1,20}) kB", status.get(key, ""))
            evidence[key + "_KiB"] = int(match[1]) if match else None
        for key, low, high in (("oom_score", 0, 2000), ("oom_score_adj", -1000, 1000)):
            value = read_at(directory, key, 64).decode().strip()
            evidence[key] = int(value) if re.fullmatch(r"-?[0-9]{1,5}", value) and low <= int(value) <= high else None
        if process_identity(pid, proc) != before:
            raise SafetyError("PID changed during evidence collection")
        return evidence
    finally:
        os.close(directory)


def collect(pid: int | None, unit: str | None, *, proc: Path = Path("/proc")) -> dict:
    if pid is None and unit is None:
        raise SafetyError("an explicit PID or exact unit is required")
    if pid is not None and (type(pid) is not int or not 1 <= pid <= 2**31 - 1):
        raise SafetyError("invalid explicit PID")
    if unit is not None:
        unit_name(unit)
    result = {"version": 1, "pane_attribution": "unknown", "historical_oom_victim": "unknown",
              "pid_unit_relation": "unknown"}
    for name, identifier, reader in (("process", pid, lambda: pid_evidence(pid, proc)),
                                     ("unit", unit, lambda: unit_evidence(unit))):
        if identifier is not None:
            try:
                result[name] = reader()
            except (OSError, ValueError, SafetyError):
                result[name] = {"requested": identifier, "state": "unavailable"}
    process = result.get("process", {})
    unit_data = result.get("unit", {})
    group = unit_data.get("properties", {}).get("ControlGroup")
    if process.get("state") == "observed" and group:
        if group_path(process["cgroup"]).is_relative_to(group_path(group)):
            result["pid_unit_relation"] = "same current unit cgroup; historical linkage unknown"
        else:
            result["pid_unit_relation"] = "different current cgroups"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--unit")
    args = parser.parse_args(argv)
    try:
        evidence = collect(args.pid, args.unit)
    except SafetyError:
        print("Provide an explicit valid PID and/or one literal service/scope unit.", file=sys.stderr)
        return 2
    print(json.dumps(evidence, sort_keys=True, indent=2))
    return 0 if all(evidence.get(key, {}).get("state") != "unavailable" for key in ("process", "unit")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
