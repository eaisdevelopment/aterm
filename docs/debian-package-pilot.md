# Ubuntu 24.04 Debian package pilot

The pilot builds one local `.deb` per approved release tag. The package installs
ATerm under `/usr/lib/aterm`, the command at `/usr/bin/aterm`, and the desktop
entry and icons under `/usr/share`. Package operations leave the user's ATerm
configuration, saved layouts, pinned installs and running tmux server alone.

## Build from an approved release

From an ATerm checkout containing the approved tag, run
`./packaging/build-deb TAG FULL_COMMIT OUTPUT_DIRECTORY` with Git, Python 3.12
and `dpkg-deb` installed. Supply the full commit recorded for the release. The
builder requires the tag and source version to match that commit and extracts
the application files from it, so local source edits cannot enter the package.

The builder writes `aterm_VERSION_all.deb` into the output directory. Use that
filename if publishing the package asset is separately approved. The package
version, installed `/usr/bin/aterm --version` and **Help → About ATerm** all
report the release version. `/usr/lib/aterm/_version.txt` records the release
version and full commit. The package also includes the tag and commit in
`/usr/share/doc/aterm/source-revision`.

The launcher, application, desktop entry and icons come from the pinned source,
including when those files have local edits in the checkout running the builder.
Package directories have system-readable permissions independently of the
builder's `umask`; the caller's private output directory is left private.

### Prepare a package before the release decision

Use `./packaging/build-deb --candidate TAG FULL_COMMIT OUTPUT_DIRECTORY` to
prepare a local review candidate without creating or requiring a release tag.
The intended version must still match the pinned source's declared version.
If the tag already exists, it must point to that exact commit. This option does
not push, tag, install or publish anything.

The candidate's package bytes match the normal build after that same commit is
tagged. Keep its full source pin and SHA-256 with the source archive and test
receipts. Test the actual package on disposable Ubuntu before seeking the
separate exact-candidate publication decision. A successful build or extraction
does not establish install, upgrade, downgrade, removal or GUI acceptance.

## Install and select the launcher

On Ubuntu 24.04, run the following from the directory containing the local
package. Replace `VERSION` with the package version.

```sh
sudo apt install ./aterm_VERSION_all.deb
/usr/bin/aterm --version
```

Open **ATerm** from the application grid or run `/usr/bin/aterm`. If ATerm is
already open, close its window before starting the selected install so the
running application's instance can exit. Use normal Quit to leave tmux panes
running.

The pinned installer and the package use the same desktop application ID.
The entry made by the pinned installer in
`${XDG_DATA_HOME:-$HOME/.local/share}/applications` takes precedence while
both are installed. To select the package in the app grid, move the user
desktop entry out of that directory:

```sh
data=${XDG_DATA_HOME:-$HOME/.local/share}
mv -i -- "$data/applications/io.github.aterm.Aterm.desktop" \
  "$data/aterm/io.github.aterm.Aterm.desktop.pinned"
```

Restore the entry to switch back:

```sh
data=${XDG_DATA_HOME:-$HOME/.local/share}
mv -i -- "$data/aterm/io.github.aterm.Aterm.desktop.pinned" \
  "$data/applications/io.github.aterm.Aterm.desktop"
```

You can also re-register a pinned build using the checkout's
`bin/install-desktop --tag vVERSION`. `command -v aterm` tells you which
command your shell resolves. A user launcher earlier on `PATH` can still
take precedence after you change the desktop entry. Use the absolute
`/usr/bin/aterm` path to run the package directly.

## Upgrade, roll back or uninstall

Install a newer local package with the same `apt install` command. To roll
back with the package still installed, supply the previous local package:

```sh
sudo apt install --allow-downgrades ./aterm_PREVIOUS_VERSION_all.deb
```

Run `sudo apt remove aterm` to remove the package launcher, code, desktop
entry, icons and documentation. `sudo apt purge aterm` also removes any
remaining package registration. The pinned user desktop entry, if enabled,
remains visible. Both launchers use the same user configuration, so check
the release's schema compatibility before downgrading to an older version.

## Disposable lifecycle gate

`tests/acceptance/debian_lifecycle.py` exercises actual apt install, upgrade,
installed downgrade, remove, reinstall and purge. It requires root in a fresh
Docker container with `--network none`, `ATERM_DEBIAN_DISPOSABLE=1`, a private
D-Bus, and explicit package files mounted read-only under `/packages`. Supply
both package paths and the independent full `--baseline-sha` / `--candidate-sha`
from the build receipts. Keep finite memory/task/CPU/runtime limits around the
container; run no package operation on the development host.

The gate compares actual CLI/dpkg versions and installed source markers,
configuration and named-layout bytes, the original private raw-reader identities
and zero input. It requires removal of installed code, launcher, desktop entry,
icons and docs. Slim-image documentation exclusions are overridden only for
ATerm's docs so those assertions still execute. This backend gate explicitly
does not cover GUI mapping, native input, reattachment or pinned-source
coexistence; those remain separate installed-app checks on both displays.


## Disposable installed-GUI and coexistence gate

`tests/acceptance/debian_gui_lifecycle.py` complements that backend gate. In the
same explicitly opted-in network-none container boundary, supply the baseline
package, candidate package and matching source archive under `/packages`, both
independent full source pins, `--backend x11` or `--backend wayland`, and a new
`--output /evidence/NAME`. Mount only a private evidence directory at `/evidence`.
The fixture expects the existing unprivileged Ubuntu UID 1000 user, native GTK3,
VTE, tmux, Xvfb, xdotool and (for Wayland) Weston. It never installs on the host.

It exercises real installed-code GUI save/restart, documented configuration
rollback, source-desktop precedence and source operation after remove/reinstall/
purge. Native input/ordinary Quit is distinguished from explicit startup fixture
choices and unmodified entry-point mapping followed by forced GUI exit. Wayland
uses a private same-UID Xvfb/Weston pair for native seat input, with DISPLAY absent
from ATerm. Each phase verifies original reader births and zero PTY input;
reports and screenshots retain the exact package/source pins. These automated
checks supplement the release checklist and owner comprehension/sign-off rows;
they do not authorize publication or replace that independent review.
