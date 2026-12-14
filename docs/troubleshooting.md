# ATerm support and recovery

ATerm 1.5.1 supports Ubuntu 24.04 on X11 and native Wayland with the system Python 3.12, PyGObject, GTK 3, VTE 2.91 and distribution tmux. CI uses
Ubuntu 24.04. Report the exact distribution version and display backend when asking about another
environment.

## ATerm does not start

Run the checked out release from the repository root with `/usr/bin/python3 -m aterm`. Startup
reports missing GTK, VTE, tmux or display dependencies. Confirm the system packages in the
[user guide](user-guide.md#start-aterm) and start inside your graphical desktop session.

If the desktop menu opens an older version, first choose **Quit (sessions keep running)** in the
existing window. Run `bin/install-desktop --tag <release-tag>` in the checkout, reopen from the
menu, and verify the version in **Help → About ATerm**. A pinned desktop entry launches its
exported release files. An unpinned entry follows the repository checkout.

## A terminal disappeared or cannot reconnect

Check the terminal label and the scope of the currently loaded layout. A live terminal hidden by
the layout can be shown from **View → Recover Terminals**. A **Detached** tab offers **Reattach**.
An **Unknown** tab means ATerm could not verify the session. Keep the config in place
and retry when the tmux server is responsive.

If the problem started after switching launchers or desktop sessions, compare the value of
`TMUX_TMPDIR` with the environment that created the server. A different socket shows a different
set of sessions. ATerm can show **Ended** on that socket while the original pane is still running.
To inspect the current environment's dedicated server, use `tmux -L aterm list-sessions`. If the
original server is still running, reopen ATerm with the environment that reaches its socket.
Existing processes survive a GUI restart while their tmux server and panes stay alive. Host reboot,
tmux server exit and an explicit close can end them. A new terminal starts a new process.

## Protect a profile before upgrading

Close the GUI with **Quit (sessions keep running)**. Copy the profile directory, including named
layouts, before starting the newer release. The command below places the copy in a new private
directory in your home directory.

```sh
case ${XDG_CONFIG_HOME:-} in
  /*) aterm_profile="$XDG_CONFIG_HOME/aterm" ;;
  *) aterm_profile="$HOME/.config/aterm" ;;
esac
aterm_backup=$(mktemp -d "$HOME/aterm-profile.XXXXXX") &&
  cp -a -- "$aterm_profile/." "$aterm_backup/aterm" &&
  printf '%s\n' "$aterm_backup/aterm"
```

The command prints the backup path after the copy succeeds. If your profile links to files
outside it, include those files in your backup as well.

Install or launch the newer release on the same socket and check that your terminals reattach.
The [compatibility contract](stability.md#upgrade-and-rollback) maps source versions to the
automatic pre-migration copies.

### Return to an earlier release

1. Quit ATerm with sessions running. Make a fresh copy of the current profile using the
   procedure above. This preserves terminal associations added since the upgrade.
2. ATerm 1.5.0 and 1.5.1 use schema 5. Before returning to 1.4.0 or another
   schema-4 release, preserve the current profile, then restore the original
   schema-4 `config.json.pre-v5` as `config.json`, or restore the matching
   pre-upgrade profile. Older loaders refuse schema 5; reinstalling their
   launcher alone does not make the current configuration compatible.
   A return between 1.5.1 and 1.5.0 needs no schema change. Keep the profile
   copy to preserve newer terminal associations, open file tabs and order.
   For a return to a release that uses an earlier schema, restore the earlier profile from your
   pre-upgrade copy. To restore only `config.json`, copy the matching `config.json.pre-vN` to
   `config.json` within the active profile after saving its current contents. Find the matching
   backup in the [compatibility table](stability.md#upgrade-and-rollback).
3. Pin or launch the older release with the same socket environment. For example, run
   `bin/install-desktop --tag v1.0.0` from a checkout with the pinned installer and that tag.
   Confirm **Help → About ATerm** and reattach to the expected live panes.

If you restored an earlier profile, a terminal added after that copy was saved may still be live.
Use the newer profile copy to recover its association when you return to the newer release.

### Recover a damaged configuration

In **Cannot read configuration**, review the available copies and select
**Restore Configuration** for the one you want. ATerm preserves the damaged file
under `config.json.unreadable-…` before replacing it. `config.json.bak` represents
the previous save when available. A pre-migration copy represents the state
before the schema change. If guided restore is unavailable, use
[manual recovery](../README.md#recovering-by-hand).

## A file cannot be saved

Check the viewer's message and **File Info…**. Read-only permissions, hard links, decoding
errors and the edit-size limit can restrict saving the original. **Save As…** can preserve edits
when the buffer is writable and the destination can be chosen. If a file changed on disk while
you edited it, use the conflict dialog to keep your buffer, reload, or confirm overwriting the
disk copy.

## Report a problem

Include the exact ATerm version or revision from **About ATerm**, the distribution, the display
backend, `tmux -V`, and the steps that reproduce the problem. For recovery reports, note whether
the app quit, the host restarted, or a layout changed, and which state the terminal label showed.
Share an anonymised excerpt when you include a config, logs or screenshots. Terminal output,
paths, credentials, and file contents may be private. [ATerm issues](https://github.com/eaisdevelopment/aterm/issues)

## The update banner is missing or an update failed

The checker is available from 1.3.1. A running version older than that needs
one initial upgrade and restart, even if the desktop launcher already points at the new
export. Check **Help → About ATerm**. Startup is quiet when GitHub is unreachable
or there is no newer stable release; use **Help → Check for Updates…** for
explicit feedback. `ATERM_DISABLE_UPDATE_CHECK=1` disables automatic checks.

A failed download or checksum verification does not close your running app.
Retry through the banner or manual check. Existing changed version directories
are refused rather than overwritten. Keep those files and use the error to
identify the destination before taking any manual action. The updater can
make its own user-owned release directory private; it refuses symlinked,
foreign-owned or world-writable release directories.

After a successful installation, choose **Restart now** or quit with sessions
running and reopen from the desktop menu. Do not remove the export while its
launcher points there. For rollback, reinstall the retained older export's
desktop entry and reopen on the same socket.
