"""Cross-process locks used by the backend and the launcher.

The lock is advisory but OS-backed: Windows uses ``msvcrt.locking`` and
POSIX uses ``fcntl.flock``. The OS releases the lock when the process exits
or is killed, so a crash cannot leave a permanent "already running" state.
"""

from __future__ import annotations

import errno
import importlib
import os
import time
from pathlib import Path


class InstanceLockError(RuntimeError):
    """Raised when another process holds the requested lock."""


class InstanceLock:
    """Hold an exclusive lock on a file for the lifetime of a process."""

    def __init__(
        self,
        path: Path,
        *,
        timeout: float = 0.0,
        poll_interval: float = 0.1,
    ) -> None:
        if timeout < 0:
            raise ValueError("timeout must be non-negative")
        if poll_interval <= 0:
            raise ValueError("poll_interval must be positive")
        self.path = path
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._fd: int | None = None

    def acquire(self) -> None:
        """Acquire the lock or raise ``InstanceLockError`` after the timeout."""
        if self._fd is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        deadline = time.monotonic() + self.timeout
        try:
            while True:
                try:
                    _ensure_lockable_byte(fd)
                    _lock(fd)
                except OSError as exc:
                    if not _is_contention(exc):
                        raise
                    if time.monotonic() >= deadline:
                        raise InstanceLockError(
                            f"another process holds {self.path}"
                        ) from exc
                    time.sleep(self.poll_interval)
                    continue
                self._fd = fd
                return
        except BaseException:
            os.close(fd)
            raise

    def release(self) -> None:
        """Release the lock. Safe to call more than once."""
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            _unlock(fd)
        except OSError:
            pass
        finally:
            os.close(fd)

    def __enter__(self) -> InstanceLock:
        self.acquire()
        return self

    def __exit__(self, *args: object) -> None:
        self.release()


def _ensure_lockable_byte(fd: int) -> None:
    """Some Windows locking paths need a non-empty region to lock."""
    if os.name == "nt" and os.fstat(fd).st_size == 0:
        os.write(fd, b"\0")
        os.lseek(fd, 0, os.SEEK_SET)


def _lock(fd: int) -> None:
    os.lseek(fd, 0, os.SEEK_SET)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        fcntl = importlib.import_module("fcntl")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl = importlib.import_module("fcntl")
        fcntl.flock(fd, fcntl.LOCK_UN)


def _is_contention(exc: OSError) -> bool:
    contention = {
        errno.EACCES,
        errno.EAGAIN,
        errno.EWOULDBLOCK,
        getattr(errno, "EDEADLK", errno.EACCES),
    }
    return exc.errno in contention
