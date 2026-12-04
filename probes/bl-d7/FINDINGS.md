# BL-D7 — Debian package lifecycle, exercised in a disposable container

**Run:** 2026-12-04, `ubuntu:24.04` (24.04.5 LTS) via `docker run --rm`, dependencies installed
inside the container only. Nothing was installed on the host. Evidence: `evidence.log`, produced
by `lifecycle-in-container.sh` against a prototype built by `build-deb.sh`.

## What passed

| Step | Result |
|---|---|
| Install 0.3.1 | `dpkg-query`: `aterm 0.3.1 install ok installed`; `/usr/bin/aterm`, `/usr/lib/aterm/aterm`, desktop file present |
| Import from the installed path | `import aterm` works with `PYTHONPATH=/usr/lib/aterm` |
| Desktop registration | `desktop-file-validate`: valid |
| Upgrade 0.3.1 → 0.3.2 | installed, package version changes |
| Remove | desktop file removed, package record gone |
| Rollback (reinstall 0.3.1 after removal) | installs cleanly |
| Purge | `dpkg-query` finds nothing |
| **A live pane across every step** | pane PID **3699** before install and after upgrade, remove, rollback and purge — the package never touches a session |
| **User config across removal** | `/root/.config/aterm/config.json` md5 identical before and after `dpkg -r` |

## What did not pass, or needs a decision

1. **The installed version string is not the package version.** `aterm.__version__` reports
   `1.1.0` while the package is `0.3.1`/`0.3.2`. REL-02 already lists "a true version string"; a
   `.deb` makes the mismatch user-visible, because `apt show` and `aterm --version` would
   disagree. The package version should be derived from one source of truth before any
   distribution decision.
2. **An empty `/usr/lib/aterm` directory is left after `dpkg -r`.** Normal dpkg behaviour for a
   directory the package owns, but it means a "remove leaves nothing behind" claim needs
   `--purge` or an explicit `rmdir` in postrm. Worth stating in the decision packet rather than
   discovered later.
3. **No `Depends` was satisfied by a bare `dpkg -i`.** The first attempt failed with
   `gir1.2-gtk-3.0` and `gir1.2-vte-2.91` missing. That is correct behaviour, but it means the
   installation instructions must use `apt install ./aterm_x_all.deb`, not `dpkg -i`.
4. **The app still has no File menu on a bad config.** `aterm/app.py` `do_activate` lists valid
   copies in a startup error dialog and quits. Any "recover from a bad config" proposal — including
   anything a packaged install would offer — has to be grounded in that dialog, not in a new
   startup path.

## Comparison with the shipped pinned installer

`bin/install-desktop` writes the desktop entry and icons into the user's XDG directories and
leaves the application files where the checkout is. The package puts payload under
`/usr/lib/aterm`, the launcher in `/usr/bin`, and the entry in `/usr/share/applications` for all
users. The package is the only form that can register for every user; the script is the only form
that needs no root. Both leave `~/.config/aterm` alone, which is the property that matters for
upgrades.

## Limits of this run

Prototype maintainer scripts only call `update-desktop-database` when present; no `debhelper`,
lintian, signing or repository metadata. Container has network (needed for the dependencies); a
truly offline install still has to be tested if that becomes a requirement.
