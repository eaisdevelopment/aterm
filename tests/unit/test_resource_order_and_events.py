"""WM-05/09: sort observations before limiting; preserve truthful event associations."""

from dataclasses import replace

import pytest

from aterm import resource_monitor as resources
from aterm.resource_monitor import Process, ResourceSampler, sorted_processes
from tests.unit.test_resource_monitor import write_process


def process(pid, *, cpu=None, rss=0, name="python"):
    return Process(pid, 10, 1, name, rss, 100, cpu)


def test_cpu_sort_finds_consumers_outside_twenty_largest_rss_rows():
    rows = tuple(process(i, cpu=float(i), rss=1000-i) for i in range(1, 31))
    assert [p.pid for p in sorted_processes(rows, "cpu", True)][:3] == [30, 29, 28]
    assert len(sorted_processes(rows, "cpu", True)) == 20
    assert [p.pid for p in sorted_processes(rows, "rss", True)][:3] == [1, 2, 3]


@pytest.mark.parametrize("descending", [False, True])
def test_unknown_cpu_is_last_and_zero_is_a_real_reading(descending):
    rows = (process(3), process(2, cpu=0), process(1, cpu=100))
    expected = [1, 2, 3] if descending else [2, 1, 3]
    assert [p.pid for p in sorted_processes(rows, "cpu", descending)] == expected


def test_numeric_sort_and_ties_are_stable_and_names_are_case_insensitive():
    rows = (process(4, rss=20, name="z"), process(3, rss=100, name="Alpha"),
            process(2, rss=20, name="beta"), process(1, rss=20, name="alpha"))
    assert [p.pid for p in sorted_processes(rows, "rss", False)] == [1, 2, 4, 3]
    assert [p.pid for p in sorted_processes(rows, "rss", True)] == [3, 1, 2, 4]
    assert [p.pid for p in sorted_processes(rows, "name", False)] == [1, 3, 2, 4]


def test_invalid_sort_does_not_silently_fall_back():
    with pytest.raises(ValueError):
        sorted_processes((), "formatted-memory")


def test_events_freeze_labels_and_keep_raw_ids_in_explicit_diagnostics(tmp_path, monkeypatch):
    write_process(tmp_path, 7)
    pane = resources.Pane("aterm_t_build", "%70", 7, 3, 0)
    response = [(pane,), True]
    monkeypatch.setattr(resources, "read_panes", lambda _: tuple(response))
    sampler = ResourceSampler(tmp_path)
    first = sampler.sample(None, {pane.session: ("p_web", "Website / Build")}, 0)
    event = first.events[0]
    assert "Website / Build: terminal detected" in event.text()
    assert "%70" not in event.text() and "aterm_t_build" not in event.text()
    assert "%70" in event.text(diagnostic=True)
    sampler.sample(None, {pane.session: ("p_web", "Renamed / New tab name")}, 0)
    assert sampler.events[0] == event
    response[:] = [(), False]
    assert sampler.sample(None, {}, 0).events == (event,)
    response[:] = [(), True]
    last = sampler.sample(None, {}, 0).events[-1]
    assert last.label == "Renamed / New tab name"
    assert last.message == "terminal no longer detected"
    assert "ended" not in last.text() and "crash" not in last.text()


def test_changed_pane_identity_keeps_old_and_new_associations_separate(tmp_path, monkeypatch):
    write_process(tmp_path, 7)
    original = resources.Pane("aterm_t_old", "%1", 7, 3, 0)
    response = [(original,), True]
    monkeypatch.setattr(resources, "read_panes", lambda _: tuple(response))
    sampler = ResourceSampler(tmp_path)
    sampler.sample(None, {original.session: ("p_old", "Old / Shell")}, 0)
    new = replace(original, session="aterm_t_new")
    response[:] = [(new,), True]
    events = sampler.sample(None, {new.session: ("p_new", "New / Shell")}, 0).events
    assert [(e.label, e.message) for e in events] == [
        ("Old / Shell", "terminal detected"),
        ("Old / Shell", "terminal no longer detected"),
        ("New / Shell", "terminal detected"),
    ]


def test_unknown_terminal_and_control_characters_are_not_guessed(tmp_path, monkeypatch):
    write_process(tmp_path, 7)
    pane = resources.Pane("aterm_t_a", "%1", 7, 3, 0)
    monkeypatch.setattr(resources, "read_panes", lambda _: ((pane,), True))
    assert ResourceSampler(tmp_path).sample(None, {}, 0).events[0].label == "Unassigned terminal"
    label = ResourceSampler(tmp_path).sample(None, {pane.session: ("p", "Web\nsite")}, 0).events[0].label
    assert label == "Web site"
