from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from harness.instance import InstanceLock, InstanceLockError

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{SRC}{os.pathsep}{existing}" if existing else str(SRC)
    )
    env["PYTHONUTF8"] = "1"
    return env


def test_lock_can_be_reacquired_after_release(tmp_path: Path) -> None:
    lock_path = tmp_path / "test.lock"
    lock = InstanceLock(lock_path)
    lock.acquire()
    try:
        assert lock_path.exists()
    finally:
        lock.release()

    second = InstanceLock(lock_path, timeout=1.0)
    second.acquire()
    second.release()


def test_lock_is_exclusive_across_processes(tmp_path: Path) -> None:
    lock_path = tmp_path / "held.lock"
    script = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from harness.instance import InstanceLock\n"
        "lock = InstanceLock(Path(sys.argv[1]))\n"
        "lock.acquire()\n"
        "print('locked', flush=True)\n"
        "time.sleep(30)\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(lock_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=_subprocess_env(),
    )
    assert process.stdout is not None
    try:
        assert process.stdout.readline().strip() == "locked"
        with pytest.raises(InstanceLockError):
            InstanceLock(lock_path, timeout=0.2).acquire()
    finally:
        process.terminate()
        process.wait(timeout=10)

    lock = InstanceLock(lock_path, timeout=1.0)
    lock.acquire()
    lock.release()
