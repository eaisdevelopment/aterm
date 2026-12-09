"""WM-01 refuses stale, incomplete or unowned session management targets."""

from dataclasses import replace
import sys

import pytest

from aterm import management
from aterm.management import bounded_metadata, inventory_argv, parse_inventory, verified_owned_selection
from aterm.resource_monitor import Process


SERVER = Process(12, 100, 1, "tmux: server", 2048, 10)
OWNERS = {"aterm_t_build": "Website / Build"}
LISTING = "R\t12\t99\nS\t$0\taterm_t_build\t100\t12\t1\nP\t$0\t%1\t1024\t4\t10000\nC\taterm_t_build\t99\nE\n"


def inventory(text=LISTING, owners=OWNERS, server=SERVER):
    return parse_inventory(text, owners, lambda _: server, boot_seconds=100)


def test_inventory_retains_verified_server_and_counts_without_commands():
    observed = inventory()
    assert observed.complete and observed.present
    assert observed.server == SERVER
    row = observed.sessions[0]
    assert row.owned and row.label == "Website / Build"
    assert (row.clients, row.attached, row.panes, row.history_bytes) == (1, 1, 1, 1024)
    assert observed.server_started == 99
    assert row.pane_details[0].history_limit == 10000 and row.pane_details[0].history_lines == 4
    assert observed.uptime is not None
    args = inventory_argv("/usr/bin/tmux")
    assert args[:4] == ["/usr/bin/tmux", "-N", "-L", "aterm"]
    assert all(word not in " ".join(args) for word in ("capture-pane", "pane_current_command", "send-keys", "new-session"))


def test_unknown_sessions_are_visible_but_inspect_only():
    observed = inventory(owners={})
    assert observed.complete
    assert observed.sessions[0].label == "Unknown ownership"
    assert not observed.sessions[0].owned
    assert not verified_owned_selection(observed, observed, "aterm_t_build")


@pytest.mark.parametrize("text", [
    LISTING + LISTING,
    LISTING + "P\t$4\t%4\t0\n",
    LISTING.replace("C\taterm_t_build\t99\n", ""),
    LISTING.replace("\t1024", "\t-1"),
    LISTING.replace("S\t$0", "S\tbad"),
    LISTING.replace("P\t$0\t%1\t1024\t4\t10000\n", ""),
    LISTING + "garbled\n",
])
def test_incomplete_or_ambiguous_listing_refuses_actions(text):
    partial = inventory(text)
    assert not partial.complete
    assert not verified_owned_selection(inventory(), partial, "aterm_t_build")


def test_pid_reuse_identity_change_and_lost_ownership_refuse_selection():
    before = inventory()
    assert verified_owned_selection(before, inventory(), "aterm_t_build")
    assert not verified_owned_selection(before, inventory(server=replace(SERVER, start_ticks=101)), "aterm_t_build")
    assert not verified_owned_selection(before, inventory(LISTING.replace("\t100\t12", "\t101\t12")), "aterm_t_build")
    assert not verified_owned_selection(before, inventory(owners={}), "aterm_t_build")
    assert not verified_owned_selection(before, inventory(server=None), "aterm_t_build")


def test_oversized_listing_stays_partial(monkeypatch):
    monkeypatch.setattr(management, "MAX_ROWS", 1)
    assert not inventory().complete


def test_running_empty_server_is_verified_without_inventing_sessions():
    observed = inventory('R\t12\t99\nE\n')
    assert observed.complete and observed.present and not observed.sessions
    assert observed.server == SERVER and observed.server_started == 99


def test_bounded_client_reads_both_streams_and_preserves_exit_code():
    result = bounded_metadata([sys.executable, "-c", "import sys; print('out'); print('err',file=sys.stderr); sys.exit(7)"])
    assert (result.returncode, result.stdout, result.stderr) == (7, "out\n", "err\n")


def test_bounded_client_refuses_excess_output(monkeypatch):
    with pytest.raises(ValueError, match="output limit"):
        bounded_metadata([sys.executable, "-c", "print('x'*1000)"], max_bytes=100)


def test_bounded_client_terminates_only_its_timed_out_read_client():
    with pytest.raises(TimeoutError):
        bounded_metadata([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.05)


def test_real_inventory_does_not_create_a_missing_server_or_change_existing_panes(live_server, tmp_path):
    absent = management.read_inventory(live_server.tmux, {})
    assert absent.present is False and absent.complete and not absent.sessions
    live_server.new_session("aterm_t_management", str(tmp_path))
    pane = live_server.pane_pid("aterm_t_management")
    first = management.read_inventory(live_server.tmux, {"aterm_t_management": "Website / Build"})
    assert first.complete and first.server is not None
    assert len(first.sessions) == 1 and first.sessions[0].owned
    assert first.sessions[0].panes == 1 and first.sessions[0].clients == 0
    second = management.read_inventory(live_server.tmux, {"aterm_t_management": "Website / Build"})
    assert verified_owned_selection(first, second, "aterm_t_management")
    assert live_server.pane_pid("aterm_t_management") == pane
