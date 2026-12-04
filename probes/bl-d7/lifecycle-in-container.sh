#!/bin/sh
# BL-D7 lifecycle probe: runs only inside a disposable Ubuntu container.
set -eu
echo "== environment"
. /etc/os-release; echo "distro: $PRETTY_NAME"

echo "== install 0.3.1"
dpkg -i /debs/aterm_0.3.1_all.deb >/tmp/install.log 2>&1 || { cat /tmp/install.log; exit 1; }
dpkg-query -W -f '${Package} ${Version} ${Status}\n' aterm
test -x /usr/bin/aterm
test -d /usr/lib/aterm/aterm
test -f /usr/share/applications/io.github.aterm.Aterm.desktop
python3 -c "import sys; sys.path.insert(0,'/usr/lib/aterm'); import aterm; print('import ok', aterm.__version__)"

echo "== desktop registration"
if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate /usr/share/applications/io.github.aterm.Aterm.desktop && echo "desktop entry valid"
else
  grep -q '^Exec=' /usr/share/applications/io.github.aterm.Aterm.desktop && echo "desktop entry has Exec (validator absent)"
fi

echo "== a live pane must survive package operations"
export TMUX_TMPDIR=/tmp/bl-d7-tmux; mkdir -p "$TMUX_TMPDIR"
tmux -L aterm new-session -d -s probe -c /tmp
pid_before=$(tmux -L aterm list-panes -t =probe -F '#{pane_pid}')
echo "pane pid before: $pid_before"

echo "== upgrade 0.3.1 -> 0.3.2"
dpkg -i /debs/aterm_0.3.2_all.deb >/tmp/upgrade.log 2>&1 || { cat /tmp/upgrade.log; exit 1; }
dpkg-query -W -f '${Package} ${Version} ${Status}\n' aterm
pid_after_upgrade=$(tmux -L aterm list-panes -t =probe -F '#{pane_pid}')
test "$pid_before" = "$pid_after_upgrade" && echo "pane survived upgrade: $pid_after_upgrade"

echo "== user config must survive removal"
mkdir -p /root/.config/aterm
printf '{"version":2,"groups":[]}\n' > /root/.config/aterm/config.json
md5_before=$(md5sum /root/.config/aterm/config.json | cut -d' ' -f1)

echo "== remove"
dpkg -r aterm >/tmp/remove.log 2>&1 || { cat /tmp/remove.log; exit 1; }
test ! -e /usr/lib/aterm && echo "payload gone after remove"
test -f /usr/share/applications/io.github.aterm.Aterm.desktop && echo "WARN: desktop file left after remove" || echo "desktop file removed"
md5_after=$(md5sum /root/.config/aterm/config.json | cut -d' ' -f1)
test "$md5_before" = "$md5_after" && echo "user config untouched: $md5_after"
pid_after_remove=$(tmux -L aterm list-panes -t =probe -F '#{pane_pid}')
test "$pid_before" = "$pid_after_remove" && echo "pane survived remove: $pid_after_remove"

echo "== rollback: reinstall the older version"
dpkg -i /debs/aterm_0.3.1_all.deb >/tmp/rollback.log 2>&1 || { cat /tmp/rollback.log; exit 1; }
dpkg-query -W -f '${Package} ${Version} ${Status}\n' aterm
test -x /usr/bin/aterm && echo "rollback installed"

echo "== purge"
dpkg --purge aterm >/tmp/purge.log 2>&1 || { cat /tmp/purge.log; exit 1; }
dpkg-query -W aterm 2>/dev/null || echo "package purged"
pid_after_purge=$(tmux -L aterm list-panes -t =probe -F '#{pane_pid}')
test "$pid_before" = "$pid_after_purge" && echo "pane survived purge: $pid_after_purge"
tmux -L aterm kill-session -t =probe
echo "== all lifecycle steps completed"
