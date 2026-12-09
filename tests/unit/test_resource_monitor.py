"""Guard attribution and bounded state without reading or changing a real terminal."""

from dataclasses import replace

import pytest

from aterm import resource_monitor as resources
from aterm.resource_monitor import Pane, Process, ResourceSampler, attribute, parse_panes, project_level
from aterm.supervisor_state import SUPERVISOR_PROJECT, current_supervisor, register_supervisor
from aterm.config import serialize_config, validate_config_data
from aterm.model import AppState, MAX_OUTSIDE_LAYOUT, OutsideTerminal, Terminal


def write_process(proc, pid, *, parent=1, start=10, ticks=100, pages=10, name="python (worker)"):
    directory = proc / str(pid)
    directory.mkdir(exist_ok=True)
    fields = ["0"] * 30
    fields[0], fields[1] = "S", str(parent)
    fields[11], fields[12], fields[19], fields[21] = str(ticks), "0", str(start), str(pages)
    (directory / "stat").write_text(f"{pid} ({name}) " + " ".join(fields))


@pytest.fixture
def proc(tmp_path):
    (tmp_path / "stat").write_text("cpu 100 0 20 800 80 0 0 0 0 0\n")
    (tmp_path / "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 0 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
    (tmp_path / "loadavg").write_text("1.25 2.0 3.0 1/2 10\n")
    return tmp_path


def test_process_identity_and_metrics_are_one_stat_read(proc):
    write_process(proc, 7, name="worker (nested)")
    process = resources.read_process(7, proc)
    assert process.name == "worker (nested)"
    assert process.start_ticks == 10
    assert process.rss == 10 * resources.PAGES
    assert resources.read_process(8, proc) is None


def test_attribution_never_crosses_a_reused_parent_pid():
    shell = Process(7, 20, 1, "bash", 100, 2)
    child = Process(8, 21, 7, "agent", 200, 4)
    pane = Pane("aterm_t_test", "%1", 7, 3, 0)
    owners = {pane.session: ("p_test", "Project / Terminal")}
    rows = attribute({7: shell, 8: child}, (pane,), owners)
    assert rows[8].project_id == "p_test"
    rows = attribute({7: replace(shell, start_ticks=22), 8: child}, (pane,), owners)
    assert rows[8].project_id is None
    assert rows[8].owner == "Unassigned"


def test_partial_or_malformed_tmux_answers_are_not_complete(monkeypatch):
    valid = "aterm_t_a\t%1\t7\t3\t0\n"
    panes, complete = parse_panes(valid)
    assert complete and panes[0].history_bytes == 0
    assert not parse_panes(valid + valid)[1]
    assert not parse_panes(valid + "arbitrary user title\t%2\t8\t3\t0\n")[1]
    monkeypatch.setattr(resources, "MAX_PANES", 1)
    assert len(parse_panes(valid + "aterm_t_b\t%2\t8\t3\t0\n")[0]) == 1
    assert not parse_panes(valid + "aterm_t_b\t%2\t8\t3\t0\n")[1]


def test_cpu_deltas_zero_memory_and_reused_identity(proc, monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(resources.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(resources, "read_panes", lambda _: ((), True))
    write_process(proc, 7, ticks=100)
    sampler = ResourceSampler(proc)
    first = sampler.sample(None, {}, 7)
    assert first.processes[0].cpu is None
    assert first.memory_available == 0 and first.swap_total == 0
    clock[0] += 5
    write_process(proc, 7, ticks=100 + resources.TICKS * 5)
    second = sampler.sample(None, {}, 7)
    assert second.processes[0].cpu == 100
    clock[0] += 5
    write_process(proc, 7, start=200, ticks=99999)
    assert sampler.sample(None, {}, 7).processes[0].cpu is None


def test_partial_source_preserves_identity_baseline_and_no_absence_events(proc, monkeypatch):
    write_process(proc, 7)
    response = [(Pane("aterm_t_a", "%1", 7, 3, 0),), True]
    monkeypatch.setattr(resources, "read_panes", lambda _: tuple(response))
    sampler = ResourceSampler(proc)
    sampler.sample(None, {}, 0)
    before = sampler.pane_identities.copy()
    count = sampler.event_count
    response[:] = [(), False]
    sample = sampler.sample(None, {}, 0)
    assert sampler.pane_identities == before
    assert sampler.event_count == count
    assert not sample.tmux_complete
    response[:] = [(Pane("aterm_t_a", "%1", 7, 3, 0),), True]
    write_process(proc, 7, start=100)
    sampler.sample(None, {}, 0)
    # WM-09 records the previous identity's disappearance and the new detection.
    assert sampler.event_count == count + 2


def test_process_baseline_and_event_ring_stay_bounded(proc, monkeypatch):
    monkeypatch.setattr(resources, "read_panes", lambda _: ((), True))
    monkeypatch.setattr(resources, "MAX_PROCESSES", 2)
    for pid in range(7, 10):
        write_process(proc, pid)
    sampler = ResourceSampler(proc)
    assert not sampler.sample(None, {}, 0).process_complete
    assert len(sampler.previous) == 2
    for index in range(40):
        sampler._event(str(index))
    assert len(sampler.events) == 32
    for path in proc.glob('[0-9]*/stat'):
        path.unlink()
        path.parent.rmdir()
    sampler.sample(None, {}, 0)
    assert sampler.previous == {}


def test_resource_thresholds_do_not_turn_unknown_into_low():
    assert project_level(None, 0)[0] == "Unknown"
    assert project_level(0, 0)[0] == "Low"
    assert project_level(50, 0)[0] == "Elevated"
    assert project_level(0, 4 * 2**30)[0] == "High"


def test_unreadable_surviving_identity_marks_process_scan_partial(proc, monkeypatch):
    write_process(proc, 7)
    (proc / '7' / 'stat').write_text('unreadable identity')
    monkeypatch.setattr(resources, 'read_panes', lambda _: ((), True))
    sample = ResourceSampler(proc).sample(None, {}, 0)
    assert sample.processes == ()
    assert not sample.process_complete
    assert 'Process scan partial' in sample.note


def test_supervisor_is_persisted_before_use_and_survives_schema4_roundtrip():
    state = AppState()
    saved = []
    terminal = register_supervisor(state, lambda current: saved.append(serialize_config(current)))
    assert saved[0]['outside_layout'][0]['id'] == terminal.id
    restored = validate_config_data(saved[0])
    assert current_supervisor(restored).session_name == terminal.session_name
    assert restored.groups == []


def test_failed_supervisor_save_rolls_back_and_old_ownership_is_retained():
    state = AppState()
    first = register_supervisor(state, lambda _: None)
    def fail(_):
        raise OSError("disk full")
    with pytest.raises(OSError):
        register_supervisor(state, fail)
    assert current_supervisor(state) is first
    new = register_supervisor(state, lambda _: None)
    assert current_supervisor(state) is new
    assert [entry.terminal for entry in state.outside_layout] == [first, new]


def test_supervisor_inventory_limit_refuses_before_save():
    state = AppState(outside_layout=[OutsideTerminal(Terminal(f't_{i}', 'Old'),
                                                     SUPERVISOR_PROJECT, 'Supervisor panel')
                                    for i in range(MAX_OUTSIDE_LAYOUT)])
    with pytest.raises(ValueError, match="inventory is full"):
        register_supervisor(state, lambda _: pytest.fail("must not save"))
