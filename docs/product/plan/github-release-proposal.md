# Public metadata proposal for the core telemetry release

Prepared on 7 December 2026. These are concrete proposed public edits, not
changes already posted. Verify the final candidate, artifact names and hashes
before seeking the owner's publication decision. Public `.deb` distribution,
PR closures and moving `stable` remain separate decisions.

## Repository About description

Observed public description: `Agentic Terminal Manager`. Homepage is empty.
Proposed description:

> Ubuntu terminal workspace manager with persistent tmux sessions, file editing and optional read-only application telemetry.

Keep the existing homepage setting unless the owner supplies a product URL.

## v1.3.0 release body

ATerm 1.3.0 adds an optional local application telemetry service for Supervisor
consumers: app/service health, observed session/pane events, attributable CPU
and memory, freshness and recovery after service restart. The interface is
read-only and excludes terminal contents, credentials and input. Provider agent
balances/quotas and billing monitoring remain deferred, as do the full Supervisor
panel, host resource UI and automatic prompts.

Download `aterm-1.3.0.tar.gz` and `SHA256SUMS` from this release's assets into
the same directory. Verify the checksum before extracting, then install:

```sh
sha256sum --check SHA256SUMS
tar -xzf aterm-1.3.0.tar.gz
cd aterm-1.3.0
./bin/install-desktop
```

Keep the extracted directory in place: the desktop entry points to its launcher.
For the existing Ubuntu runtime packages and direct launch instructions, see
the [versioned README](https://github.com/eaisdevelopment/aterm/blob/v1.3.0/README.md).
No pip or virtual environment is required.

Telemetry installation is separate and optional:

```sh
./bin/install-telemetry
./bin/install-telemetry --apply
/usr/bin/python3 -m aterm.telemetry_client snapshot
```

The first command previews changes; `--apply` installs and starts the user
service. See the [versioned telemetry guide](https://github.com/eaisdevelopment/aterm/blob/v1.3.0/packaging/telemetry/README.md)
for verification, resource limits, stop, update and removal.

For an upgrade, retain the 1.2.0 export and a configuration backup. Choose
**Quit (sessions keep running)**, install the new desktop entry and reopen.
Verify **About ATerm** and your original panes. For rollback, quit the same way,
run `./bin/install-desktop` from the retained 1.2.0 export, reopen and verify
1.2.0 and the original panes. The configuration remains schema 4. A Git checkout
can instead pin a fetched release with `bin/install-desktop --tag v1.3.0` or
`--tag v1.2.0`; `--tag` requires Git and cannot operate on a plain source archive.

See the [complete upgrade/rollback notes](https://github.com/eaisdevelopment/aterm/blob/v1.3.0/docs/releases/v1.3.0.md).
A GUI restart reconnects a new VTE client to the same pane; live desktop-entry
installation and telemetry service restart preserve the current attached client.

Publish the exact candidate's sanitized acceptance JSON/report and release
checklist beside its source archive/checksum. Do not describe incomplete checks
as passes. A Debian pilot source does not imply a public `.deb` asset.

## Existing 1.2.0 release page

The [separate prepared installation addition](1.2.0-github-installation-note.md)
targets the already published 1.2.0 release. Its body and the repository About
description remain unchanged as of this proposal. Do not replace 1.2.0's
versioned install links with the new candidate's links.
