"""Freeze a bounded allowlist for an explicitly requested management export."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import time

from aterm.management import Inventory
from aterm.resource_monitor import LifecycleEvent

MAX_DIAGNOSTIC_BYTES = 1024 * 1024


def diagnostic_bytes(inventory: Inventory | None, events: tuple[LifecycleEvent, ...]) -> bytes:
    """No terminal contents, argv, paths, clipboard, environment or credential reads."""
    server = inventory.server if inventory is not None else None
    data = {'version': 1, 'exported_at': datetime.now(timezone.utc).isoformat(),
            'source': 'ATerm dedicated tmux server',
            'present': inventory.present if inventory is not None else None,
            'complete': bool(inventory is not None and inventory.complete),
            'sample_age_seconds': max(0, time.monotonic() - inventory.captured) if inventory is not None else None,
            'note': inventory.note if inventory is not None else 'No inventory sample available',
            'server': {'pid': server.pid, 'start_ticks': server.start_ticks, 'rss_bytes': server.rss,
                       'cpu_ticks': server.ticks, 'started': inventory.server_started,
                       'uptime_seconds': inventory.uptime} if server is not None else None,
            'sessions': [{'session_id': row.identity.session_id, 'session_name': row.identity.name,
                          'created': row.identity.created, 'label': row.label, 'owned': row.owned,
                          'clients': row.clients, 'pane_count': row.panes, 'history_bytes': row.history_bytes,
                          'panes': [{'pane_id': pane.id, 'history_lines': pane.history_lines,
                                     'history_limit': pane.history_limit, 'history_bytes': pane.history_bytes}
                                    for pane in row.pane_details]}
                         for row in inventory.sessions] if inventory is not None else [],
            'events': [{'timestamp': event.timestamp, 'label': event.label, 'message': event.message,
                        'pane_id': event.pane, 'session_name': event.session} for event in events[-32:]]}
    payload = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()
    if len(payload) > MAX_DIAGNOSTIC_BYTES:
        raise ValueError('Diagnostics exceed the 1 MiB export bound; nothing was written')
    return payload
