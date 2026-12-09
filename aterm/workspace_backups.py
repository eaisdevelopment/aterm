"""Keep the latest thirty distinct valid metadata recovery points, never content."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
import threading
import time

from aterm.atomicfile import write_atomic
from aterm.workspace_document import WorkspaceDocumentError, decode_workspace, read_workspace_file

MAX_RECOVERY_POINTS = 30
MAX_HISTORY_ENTRIES = 256
_NAME = re.compile(r"workspace-([0-9]{20})-([0-9a-f]{64})\.json\Z")
_HISTORY_LOCK = threading.Lock()


@dataclass(frozen=True)
class RecoveryPoint:
    name: str
    clock: int
    digest: str


@dataclass(frozen=True)
class RecoveryHistoryScan:
    latest: bytes | None
    points: tuple[RecoveryPoint, ...]
    problems: tuple[str, ...]
    last_clock: int = 0


class WorkspaceHistory:
    """Worker-only storage; sequence numbers reject callbacks delivered out of order.

    Callers freeze metadata before submitting work and assign increasing sequence
    numbers on the UI thread. Startup/load decisions and ownership are separate.
    """

    def __init__(self, config_path: Path) -> None:
        self.path = config_path.with_name("recovery")
        self._last_sequence = 0

    @contextmanager
    def _directory(self, *, create: bool = False):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        # Configuration directories may be explicitly linked. Pin their target;
        # the recovery directory itself still must be a real owned directory.
        parent = os.open(self.path.parent, flags & ~os.O_NOFOLLOW)
        descriptor = None
        try:
            if create:
                try:
                    os.mkdir(self.path.name, mode=0o700, dir_fd=parent)
                except FileExistsError:
                    pass
            descriptor = os.open(self.path.name, flags, dir_fd=parent)
            info = os.fstat(descriptor)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise PermissionError("Workspace recovery requires an owned mode-0700 directory")
            if create:
                # Sync even on a retry after an earlier failed parent fsync:
                # the directory may exist without its entry being durable yet.
                os.fsync(parent)
            yield descriptor
        finally:
            if descriptor is not None:
                os.close(descriptor)
            os.close(parent)

    @staticmethod
    def _read_point(directory: int, name: str, digest: str) -> bytes:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise PermissionError("Recovery point is not a private regular file")
        payload = read_workspace_file(Path(f"/proc/self/fd/{directory}") / name)
        if hashlib.sha256(payload).hexdigest() != digest:
            raise WorkspaceDocumentError("Recovery point checksum does not match")
        return payload

    @staticmethod
    def _scan(directory: int) -> RecoveryHistoryScan:
        points, problems = [], []
        names = []
        with os.scandir(directory) as entries:
            for index, entry in enumerate(entries):
                if index >= MAX_HISTORY_ENTRIES:
                    raise WorkspaceDocumentError("Too many entries in the workspace recovery directory")
                if _NAME.fullmatch(entry.name):
                    names.append(entry.name)
        latest, last_clock = None, 0
        for name in sorted(names, reverse=True):
            match = _NAME.fullmatch(name)
            clock, digest = int(match[1]), match[2]
            try:
                payload = WorkspaceHistory._read_point(directory, name, digest)
            except (OSError, WorkspaceDocumentError):
                problems.append(name)
                continue
            points.append(RecoveryPoint(name, clock, digest))
            last_clock = max(last_clock, clock)
            if latest is None:
                latest = payload
        return RecoveryHistoryScan(latest, tuple(points), tuple(problems), last_clock)

    def inspect(self) -> RecoveryHistoryScan:
        """Return the latest valid document and preserve corrupt/unknown entries."""
        with _HISTORY_LOCK:
            try:
                with self._directory() as directory:
                    return self._scan(directory)
            except FileNotFoundError:
                return RecoveryHistoryScan(None, (), ())

    def record(self, sequence: int, payload: bytes) -> Path | None:
        """Atomically record a frozen accepted state, pruning only valid owned files."""
        if type(sequence) is not int or sequence <= 0:
            raise ValueError("Recovery sequence must be a positive integer")
        decode_workspace(payload)
        digest = hashlib.sha256(payload).hexdigest()
        with _HISTORY_LOCK:
            if sequence <= self._last_sequence:
                return None
            with self._directory(create=True) as directory:
                previous = self._scan(directory)
                if previous.points and previous.points[0].digest == digest:
                    point = previous.points[0]
                    points = previous.points
                else:
                    clock = max(time.time_ns(), previous.last_clock + 1)
                    name = f"workspace-{clock:020d}-{digest}.json"
                    if not _NAME.fullmatch(name):
                        raise WorkspaceDocumentError("Recovery timestamp is outside the supported range")
                    point = RecoveryPoint(name, clock, digest)
                    def refuse_existing():
                        try:
                            os.stat(name, dir_fd=directory, follow_symlinks=False)
                        except FileNotFoundError:
                            return
                        raise FileExistsError("The recovery-point name already exists; it was preserved")
                    write_atomic(Path(f"/proc/self/fd/{directory}") / name, payload,
                                 mode=0o600, prefix=".workspace-backup-", before_replace=refuse_existing,
                                 replace_existing=False)
                    points = (point, *previous.points)
                # A failed retention pass must never let a late old request
                # replace the newer durable recovery point.
                self._last_sequence = sequence
                seen = set()
                for candidate in points:
                    if candidate.digest in seen or len(seen) >= MAX_RECOVERY_POINTS:
                        self._read_point(directory, candidate.name, candidate.digest)
                        os.unlink(candidate.name, dir_fd=directory)
                    else:
                        seen.add(candidate.digest)
                os.fsync(directory)
                return self.path / point.name
