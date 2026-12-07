# Independent telemetry extraction checkpoint

Date: 7 December 2026. Baseline: `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be`.
Preserved implementation: `e25581336ceaa33251c5b018b63ff00bbc1f76f7`.
The owner direction is the preserved source's
`docs/product/plan/non-provider-delivery.md`: provider/AgentMonitor work is
deferred; independent ATerm telemetry remains active. This checkpoint does not
publish a release, change the package version, or move a branch/tag remotely.

## Extracted surface

- Five `aterm/telemetry_*.py` modules, `bin/aterm-telemetry`,
  `bin/install-telemetry`, and the service/slice templates under
  `packaging/telemetry` come from that exact preserved implementation.
- `aterm/app.py` gains only the registration import/version/path support, two
  lifecycle fields, the five-second heartbeat callback after initial window
  display, and publisher cleanup before its existing file executor closes.
  No menu, dialog, provider client, credential store or extra worker pool is
  introduced.
- Focused telemetry tests and the installed systemd acceptance/CI runner are
  retained, including atomic PTY-counter publication, exact-zero diagnostics,
  20–300 second bounded windows, sampled RSS maxima, stable process identity,
  aggregate service-cgroup accounting and end-of-window 48-session checks.
- The existing pytest and standalone-acceptance isolation helpers gain their
  private telemetry parent. The existing isolated D-Bus configuration and
  Weston keyboard helper are already identical to the preserved source.
- The OS/GTK-only fixture Dockerfile is named
  `packaging/telemetry/Dockerfile.systemd`; the runner's default image is
  `aterm-telemetry-systemd-test:ubuntu24.04`. `ATERM_SYSTEMD_IMAGE` remains an
  explicit override. No image was built, pulled, tagged, pruned or run here.
- The contract remains
  `specs/017-application-monitoring/supervisor-telemetry.md`, narrowed to this
  independent candidate. Service installation and fixture instructions live in
  `packaging/telemetry/README.md`.

No provider monitoring UI/modules, account backend, runtime bundle, credentials,
native-provider installer or preview subtree is included. Configuration/model,
version metadata, worker pools, tmux operations, workspace, navigator and viewer
files were checked byte-for-byte against baseline and are unchanged. An AST
comparison also confirms every existing app method is unchanged except
`__init__`, `do_activate` and `_on_window_destroyed`; the sole new app method is
`_start_telemetry_registration`.

## Display-free validation

The first private-HOME test attempt stopped before collection because pytest
was hidden by user-site isolation. No packages were installed. The owner then
authorized an explicit path to the existing pytest package code, with plugin
autoload disabled. HOME, all XDG roots and the reused pytest session root were
fresh private temporary directories; display/D-Bus/TMUX/provider environment
variables were removed. Reusing the precreated session root avoided the
conftest's tmux cleanup hook, so this run performed no tmux actions.

Within that private environment, the exact bounded command was:

```sh
/usr/bin/timeout 120s /usr/bin/python3 -m pytest -q \
  tests/unit/test_telemetry_app_hooks.py \
  tests/unit/test_telemetry_registration.py \
  tests/unit/test_telemetry_protocol.py \
  tests/unit/test_telemetry_collector.py \
  tests/unit/test_telemetry_review_regressions.py \
  tests/unit/test_telemetry_installer.py \
  tests/unit/test_telemetry_soak_limits.py \
  tests/unit/test_atomicfile.py \
  tests/unit/test_acceptance_isolation.py \
  tests/unit/test_test_isolation.py::test_the_session_env_points_at_a_private_root \
  -k 'not test_actual_cli_service_reads_private_registration_and_restarts_with_a_gap'
```

Result: **329 passed, 1 deselected in 37.21s**. The excluded test starts the real
CLI service; it remains for later authorized acceptance. Installer tests use
recording manager stubs, collector tests use private inputs/endpoints and fake
metadata commands, and app-hook tests compile the actual hook methods with GTK
fakes. The integrated GUI heartbeat test is retained in `test_app_shell.py` but
was not invoked. No real systemd service/manager, Docker, tmux or GUI action was
performed by this extraction task, and no owner profile was read.

The package-code path for this machine was explicitly
`/home/dev/.local/lib/python3.12/site-packages`, followed by the candidate
checkout in `PYTHONPATH`; `PYTHONNOUSERSITE=1`,
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `PYTHONDONTWRITEBYTECODE=1` were set.
A parent Python subprocess watchdog was 130 seconds, outside the command's
120-second timeout.

Additional checks: 19 selected Python files compiled without bytecode output;
`bash -n tests/acceptance/telemetry_systemd_ci.sh` and `git diff --check` passed.
Import inspection confirmed the telemetry modules depend only on the standard
library, the existing version constant, their own modules and `aterm.atomicfile`.

## Final-candidate gates remain Not run

All active final-candidate rows A0–A7 from the owner plan remain **Not run**.
The checks above are extraction/development checks, not acceptance of an
installed whole-application release. Remaining dependencies include:

- Independent review of the extraction and minimal app hooks, followed by one
  frozen candidate/artifact set.
- Normal application behavior with telemetry absent, disabled and offline on
  X11 and native Wayland; actual installed Unix-consumer, authorization,
  heartbeat, restart-gap and zero-input acceptance.
- Exact-candidate service install/upgrade/stop/remove/interruption checks and
  sustained idle/48-session CPU/RSS/MemoryPeak measurements. Historical passes
  from the preserved stream do not replace this run.
- Whole-application install/restart/upgrade/rollback to pinned v1.2.0 while the
  same pane, foreground process and attachment client remain reachable.
- The separate bounded-runner/incident-evidence work, artifact checksums,
  release documentation, notices, backlog/PR disposition and owner publication
  review.

The existing Debian builder was deliberately left unchanged: it copies the
Python package, but does not install the standalone telemetry launcher,
installer or unit templates. Telemetry installation here is from a frozen safe
source export. Any Debian integration/distribution needs its separate decision,
implementation and exact-artifact tests.

The existing terminal-ownership spec map has nine references to `app.py`; its
mapped ownership/recovery methods are unchanged. Numerical line references may
need the integration owner's routine map review after adding these hooks. No
code was sent to an external spec-checking service.
