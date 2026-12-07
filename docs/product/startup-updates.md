# Startup update offers

Owner direction, 7 December 2026: check for a newer version on startup and offer
to install it. This is approved core application maintenance, separate from
deferred agent/provider monitoring.

Prepared for 1.3.1; the published 1.3.0 files are unchanged. An older installed
copy needs one initial upgrade to gain this check. Constitution 2.8 records the
owner-approved network exception without changing the other product boundaries.

ATerm checks GitHub's public latest-stable-release API on a filesystem worker
after creating the window. It compares numeric versions and offers **Install
update** and **Later** in a non-modal banner. It neither steals terminal focus
nor blocks startup. Equal/older releases and offline startup stay quiet.
**Help → Check for Updates…** provides an explicit check, including offline
feedback and retry. `ATERM_DISABLE_UPDATE_CHECK=1` disables automatic checks;
manual checks still work.

Only an explicit Install click downloads code. The updater accepts the official
repository's stable `vX.Y.Z` source asset and `SHA256SUMS`, bounds HTTPS responses
and extraction, verifies the archive checksum and resolves the release tag's
actual source commit. The packaged version/source marker must match both.
Traversal, links, special files, oversized data and ambiguous assets are refused.
The private staging directory is removed after completion or failure.

The verified export is published beside older releases under
`$XDG_DATA_HOME/aterm/vX.Y.Z` (default `~/.local/share/aterm/`). The existing
desktop installer then switches the per-user launcher. Existing changed exports
are refused rather than overwritten; an identical export can be retried. Old
releases, project source, configuration, layouts and tmux sessions are retained.
This does not install a Debian package or change the system package manager.
On an explicit install, an existing user-owned ATerm release directory created
by an older installer is made private (0700). This changes only that directory,
not the data-home directory or older exports. Symlinked, foreign-owned or
world-writable release directories are refused without changing permissions.

Installation does not restart ATerm. The completion banner offers **Restart
now** or **Later**. Restart uses the existing unsaved-viewer choices and workspace
snapshot. Cancellation or snapshot failure keeps the current GUI open. A small
detached waiter observes only the old GUI PID/birth, starts the new launcher
after that process exits and never signals a terminal process. Ordinary worker
writes finish as the old app exits. The same tmux pane/foreground process is
reattached by a new GUI client.

Automatic checks send a public release request with an ATerm version User-Agent;
no account, credential, project path, configuration or terminal data is sent.
Downloads follow only HTTPS GitHub/official asset-host redirects. There is no
background update daemon or silent installation. No previous published release
is modified: this behavior becomes available in a subsequent application build.
