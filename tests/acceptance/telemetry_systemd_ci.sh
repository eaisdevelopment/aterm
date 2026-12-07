#!/usr/bin/env bash
# Own a disposable container; never address the operator's user manager.
set -euo pipefail
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# Validate the optional window before creating files or contacting Docker.
limits=$(/usr/bin/python3 "$script_dir/telemetry_systemd_live.py" --limits)
read -r window gtk_seconds user_seconds root_seconds ci_seconds load_seconds <<< "$limits"
test "$#" -le 3
archive=$(realpath -- "${1:?pass an exact ATerm source tar}")
test -f "$archive"
baseline=''
if [ $# -ge 2 ]; then
  baseline=$(realpath -- "$2")
  test -f "$baseline"
fi
compatibility_baseline=''
if [ $# -eq 3 ]; then
  compatibility_baseline=$(realpath -- "$3")
  test -f "$compatibility_baseline"
fi
guard_evidence=${ATERM_GUARD_EVIDENCE_DIR:-}
if [ -n "$guard_evidence" ]; then
  [[ "$guard_evidence" = /* ]]
  test ! -e "$guard_evidence"
  test -d "$(dirname -- "$guard_evidence")"
fi
owned_dir=$(mktemp -d -t aterm-telemetry-ci.XXXXXXXX)
cidfile="$owned_dir/container-id"
container_id=''
cleanup() {
  local candidate="${container_id:-}"
  if [ -z "$candidate" ] && [ -f "$cidfile" ] && [ ! -L "$cidfile" ]; then
    IFS= read -r candidate < "$cidfile" || true
  fi
  if [[ "$candidate" =~ ^[0-9a-f]{64}$ ]]; then
    /usr/bin/timeout 20s docker rm --force "$candidate" >/dev/null || \
      printf 'Unable to remove owned telemetry fixture %s\n' "$candidate" >&2
  fi
  rm -f -- "$cidfile" "$owned_dir/candidate.tar" "$owned_dir/baseline.tar" "$owned_dir/compatibility.tar"
  rmdir -- "$owned_dir" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Freeze validated bytes under the owned 0700 parent; later Docker copies never
# reopen the caller's original path. Keep each snapshot hash as an extraction gate.
layout=$(/usr/bin/python3 "$script_dir/archive_input.py" "$archive" "$owned_dir/candidate.tar")
read -r archive_strip archive_sha <<< "$layout"
archive="$owned_dir/candidate.tar"
if [ -n "$baseline" ]; then
  layout=$(/usr/bin/python3 "$script_dir/archive_input.py" "$baseline" "$owned_dir/baseline.tar")
  read -r baseline_strip baseline_sha <<< "$layout"
  baseline="$owned_dir/baseline.tar"
fi
if [ -n "$compatibility_baseline" ]; then
  layout=$(/usr/bin/python3 "$script_dir/archive_input.py" "$compatibility_baseline" "$owned_dir/compatibility.tar")
  read -r compatibility_strip compatibility_sha <<< "$layout"
  compatibility_baseline="$owned_dir/compatibility.tar"
fi
# Create before start so every running fixture already has its exact owned CID.
/usr/bin/timeout 30s docker create --cidfile "$cidfile" --pull=never --network=none \
  --memory=1g --memory-swap=1g --cpus=2 --pids-limit=512 \
  --cgroupns=private --cap-add=SYS_ADMIN \
  --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
  --tmpfs /run --tmpfs /run/lock \
  "${ATERM_SYSTEMD_IMAGE:-aterm-telemetry-systemd-test:ubuntu24.04}" bash -euc \
  'test "$(cat /proc/self/cgroup)" = "0::/"; mount -o remount,rw /sys/fs/cgroup; exec /sbin/init' >/dev/null
IFS= read -r container_id < "$cidfile" || true
[[ "$container_id" =~ ^[0-9a-f]{64}$ ]]
/usr/bin/timeout 30s docker start "$container_id" >/dev/null
printf 'Telemetry systemd fixture %s; each overhead window %ss; root/CI deadlines %ss/%ss\n' \
  "$container_id" "$window" "$root_seconds" "$ci_seconds"
ready=0
for attempt in {1..40}; do
  if /usr/bin/timeout 3s docker exec "$container_id" systemctl is-active --quiet multi-user.target >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep .25
done
test "$ready" -eq 1
/usr/bin/timeout 15s docker exec "$container_id" systemctl start user@12345.service
/usr/bin/timeout 30s docker cp "$archive" "$container_id:/opt/aterm-desktop.tar"
copied=$(/usr/bin/timeout 10s docker exec "$container_id" sha256sum /opt/aterm-desktop.tar)
test "${copied%% *}" = "$archive_sha"
/usr/bin/timeout 10s docker exec "$container_id" mkdir /opt/aterm-desktop
/usr/bin/timeout 30s docker exec "$container_id" tar -xf /opt/aterm-desktop.tar -C /opt/aterm-desktop --strip-components="$archive_strip"
if [ -n "$baseline" ]; then
  /usr/bin/timeout 30s docker cp "$baseline" "$container_id:/opt/aterm-v1.2.0.tar"
  copied=$(/usr/bin/timeout 10s docker exec "$container_id" sha256sum /opt/aterm-v1.2.0.tar)
  test "${copied%% *}" = "$baseline_sha"
  /usr/bin/timeout 10s docker exec "$container_id" mkdir /opt/aterm-v1.2.0
  /usr/bin/timeout 30s docker exec "$container_id" tar -xf /opt/aterm-v1.2.0.tar -C /opt/aterm-v1.2.0 --strip-components="$baseline_strip"
fi
if [ -n "$compatibility_baseline" ]; then
  /usr/bin/timeout 30s docker cp "$compatibility_baseline" "$container_id:/opt/aterm-v1.0.0.tar"
  copied=$(/usr/bin/timeout 10s docker exec "$container_id" sha256sum /opt/aterm-v1.0.0.tar)
  test "${copied%% *}" = "$compatibility_sha"
  /usr/bin/timeout 10s docker exec "$container_id" mkdir /opt/aterm-v1.0.0
  /usr/bin/timeout 30s docker exec "$container_id" tar -xf /opt/aterm-v1.0.0.tar -C /opt/aterm-v1.0.0 --strip-components="$compatibility_strip"
fi
# docker exec starts in init.scope, whose default TasksMax is too small for the
# GTK + 48-session workload. The transient service owns the bounded test tree.
if ! /usr/bin/timeout "${ci_seconds}s" docker exec "$container_id" \
  systemd-run --system --wait --pipe --collect --unit=aterm-telemetry-fixture \
  --service-type=exec --property=TasksMax=448 --property=MemoryMax=896M \
  --property="RuntimeMaxSec=$root_seconds" --property=TimeoutStopSec=10 \
  --setenv="ATERM_TELEMETRY_SOAK_SECONDS=$window" \
  /usr/bin/python3 /opt/aterm-desktop/tests/acceptance/telemetry_systemd_live.py; then
  /usr/bin/timeout 10s docker exec "$container_id" ps -eLf || true
  /usr/bin/timeout 10s docker exec "$container_id" cat /sys/fs/cgroup/pids.current /sys/fs/cgroup/pids.max /sys/fs/cgroup/pids.events || true
  /usr/bin/timeout 10s docker exec "$container_id" journalctl -n 60 --no-pager || true
  exit 1
fi
for baseline_version in 1.2.0 1.0.0; do
  if { [ "$baseline_version" = 1.2.0 ] && [ -n "$baseline" ]; } || \
     { [ "$baseline_version" = 1.0.0 ] && [ -n "$compatibility_baseline" ]; }; then
  /usr/bin/timeout 450s docker exec "$container_id" \
    systemd-run --system --wait --pipe --collect --unit=aterm-core-upgrade-fixture \
    --service-type=exec --property=TasksMax=448 --property=MemoryMax=896M \
    --property=RuntimeMaxSec=420 --property=TimeoutStopSec=10 \
    --setenv=HOME=/home/runtime --setenv=XDG_RUNTIME_DIR=/run/user/12345 \
    --setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/12345/bus \
    --setenv=ATERM_SYSTEMD_FIXTURE=1 --setenv=PYTHONDONTWRITEBYTECODE=1 \
    --setenv="ATERM_CORE_BASELINE=$baseline_version" \
    setpriv --reuid=12345 --regid=12345 --init-groups \
    /usr/bin/python3 /opt/aterm-desktop/tests/acceptance/core_upgrade_live.py --user
  fi
done
/usr/bin/timeout 10s docker exec "$container_id" install -d -m 700 -o 12345 -g 12345 /home/runtime/guard-live-home
guard_status=0
/usr/bin/timeout 180s docker exec "$container_id" \
  systemd-run --system --wait --pipe --collect --unit=aterm-guard-acceptance \
  --service-type=exec --property=TasksMax=128 --property=MemoryMax=256M \
  --property=RuntimeMaxSec=150 --property=TimeoutStopSec=10 \
  --setenv=HOME=/home/runtime/guard-live-home --setenv=ATERM_GUARD_LIVE_FIXTURE=1 \
  --setenv=XDG_RUNTIME_DIR=/run/user/12345 \
  --setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/12345/bus \
  setpriv --reuid=12345 --regid=12345 --init-groups \
  /usr/bin/python3 -I /opt/aterm-desktop/tests/acceptance/test_guard_live.py || guard_status=$?
if [ -n "$guard_evidence" ]; then
  /usr/bin/timeout 20s docker cp "$container_id:/home/runtime/guard-live-home/evidence" "$guard_evidence"
fi
test "$guard_status" -eq 0
