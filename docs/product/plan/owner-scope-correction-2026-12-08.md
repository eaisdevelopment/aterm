# Owner scope correction — 8 December 2026

The owner corrected the feature inventory: “explain why 1 and 2 not in this release? I dint defer it. 3 and 7 defer to next releases.” The numbered references are the feature inventory presented immediately before that instruction.

This direction supersedes earlier planning statements that the owner deferred the full Supervisor and host resource panels. Those statements were carried into the non-provider goal and release records by Codex; they must not be used as authority to exclude either panel from the remaining delivery. Deferring provider balances does not defer local system monitoring.

| Inventory item | Backlog ID | Current direction | Delivered in 1.3.2? |
| --- | --- | --- | --- |
| 1. Supervisor right panel | BL-D14 | Required in the remaining delivery; not deferred | No |
| 2. Resource-monitor panel and project indicators | BL-D18 | Required in the remaining delivery; not deferred | No |
| 3. Automatic high-resource warnings sent into agent terminals | BL-D19 | Owner explicitly defers to future releases | No |
| 7. Change a project's folder in place | BL-D8 | Owner explicitly defers to future releases | No |

## Required visible work

- BL-D14 retains the requested right panel, spanning the left panel's height, with two equal-height sections: an embedded terminal named **Supervisor** above ATerm state/event statistics.
- BL-D18 retains the compact resource view: host CPU/memory/load, high-usage processes, verified project/terminal attribution where possible, explicit unknown attribution, and project indicators. The local telemetry already shipped is a foundation, not completion of this UI.
- Integrate and exercise the actual panels on X11 and native Wayland, including focus, resizing, session ownership, stale/offline data and bounded resource collection. Preserve running terminals and keep monitoring read-only; automatic warning input remains deferred.

No release number or publication date is assigned here. Existing published tags, acceptance receipts and historical observations remain unchanged. This correction records missing delivery; it does not claim that the published release contained the panels.

Provider balances/account monitoring remain deferred. Other backlog decisions are unchanged by this correction, including BL-D23/24 and font/zoom; their presence in the inventory is not a new scheduling decision.

## Cause of the omission

Codex treated the recorded panel deferral as settled owner direction, retained it when replacing the provider-first goal, and used backend telemetry acceptance to close the reduced release scope. That delivered a telemetry foundation without the requested panels. The records and completion language did not make this gap clear. The owner's current correction governs the remaining work.

## Implementation checkpoint

The unpublished 1.4.0 candidate implements BL-D14/BL-D18 under [specification 018](../../../specs/018-supervisor-resources/spec.md). It uses the normal application and installer; no separate demo is required. Published 1.3.2 and historical acceptance records are unchanged. BL-D19 and BL-D8 remain deferred.

## Publication direction — 8 December 2026

After the tested 1.4.0 implementation was installed locally and presented with its verification and unpublished status, the owner instructed: “release”. This authorizes publishing 1.4.0 and selecting its official tagged export through the normal desktop installer. It does not authorize stable movement or public Debian distribution.
