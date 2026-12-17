"""Exercise the local launcher with a delayed run script and no Palace processes."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" and not shutil.which("flock"),
    reason="The local Palace launcher requires Linux flock",
)

SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "notebooks/ComponentSimulation/GroundedSquarePadQubit/electrostatic_benchmark"
    / "scripts"
)


@pytest.fixture
def launcher(tmp_path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy2(SCRIPTS / "launch.sh", scripts)
    monkeypatch.setenv("PATH", f"{scripts}:{os.environ['PATH']}")
    monkeypatch.delenv("PROBE_STATUS", raising=False)
    monkeypatch.delenv("AVAILABLE_KIB", raising=False)
    lock = tmp_path / "shared lock"
    lock.touch()
    monkeypatch.setenv("PALACE_LOCK_FILE", str(lock))
    _script(scripts / "pgrep", 'exit "${PROBE_STATUS:-1}"')
    _script(scripts / "awk", 'echo "${AVAILABLE_KIB-41943040}"')
    _script(scripts / "mem_guard.sh", 'echo "$2 $3"; exec /bin/sleep 2')
    # Leave the binding observer alive briefly after the foreground script exits.
    _script(scripts / "sleep", "exec /bin/sleep 2")
    return scripts / "launch.sh"


def test_shared_lock_spans_startup_and_releases_on_failure(launcher, tmp_path):
    first = tmp_path / "one" / "run"
    second = tmp_path / "two" / "run"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    _script(
        first / "run_palace.sh",
        """PALACE_THREADS=1
touch started
while [ ! -f finish ]; do /bin/sleep 0.02; done
exit 17""",
    )
    _script(second / "run_palace.sh", "touch started")
    lock = tmp_path / "shared lock"
    inode = lock.stat().st_ino
    with subprocess.Popen([launcher, first, "--bind"]) as process:
        try:
            deadline = time.monotonic() + 5
            while not (first / "started").exists():
                assert process.poll() is None and time.monotonic() < deadline
                time.sleep(0.02)
            for run in (first, second):
                assert subprocess.run([launcher, run], timeout=5).returncode == 3
            assert not (second / "started").exists()
        finally:
            (first / "finish").touch()
        assert process.wait(timeout=5) == 17
    assert (first.parent / "launch/mem_guard.log").read_text().strip() == "40 2"
    subprocess.run([launcher, second], check=True, timeout=5)
    assert (second / "started").exists()
    assert lock.stat().st_ino == inode


@pytest.mark.parametrize(
    ("key", "value", "status"),
    [
        ("PALACE_LOCK_FILE", "", 2),
        ("PALACE_LOCK_FILE", "relative", 2),
        ("AVAILABLE_KIB", "41943039", 3),
        ("AVAILABLE_KIB", "", 3),
        ("PROBE_STATUS", "0", 3),
        ("PROBE_STATUS", "2", 2),
    ],
)
def test_preflight_refuses_unsafe_start(launcher, tmp_path, monkeypatch, key, value, status):
    run = tmp_path / "run"
    run.mkdir()
    _script(run / "run_palace.sh", "touch started")
    monkeypatch.setenv(key, value)
    assert subprocess.run([launcher, run], timeout=5).returncode == status
    assert not (run / "started").exists()
    assert not (tmp_path / "launch/mem_guard.log").exists()


def test_lock_must_survive_run_cleanup(launcher, tmp_path, monkeypatch):
    run = tmp_path / "run"
    run.mkdir()
    _script(run / "run_palace.sh", "touch started")
    lock = run / "temporary.lock"
    lock.touch()
    alias = tmp_path / "alias"
    alias.symlink_to(lock)
    monkeypatch.setenv("PALACE_LOCK_FILE", str(alias))
    assert subprocess.run([launcher, run], timeout=5).returncode == 2
    assert not (run / "started").exists()


def test_guard_exits_if_launcher_failed_before_ranks_started(launcher, tmp_path):
    # The fixture's process probe reports no Palace ranks.
    result = subprocess.run(
        [SCRIPTS / "mem_guard.sh", tmp_path, "40", "2", "99999999"],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    assert "launcher exited and no ranks remain" in result.stdout


def test_standalone_needs_no_shared_lock(launcher, tmp_path, monkeypatch):
    run = tmp_path / "run"
    run.mkdir()
    _script(run / "run_palace.sh", "touch started")
    monkeypatch.delenv("PALACE_LOCK_FILE")
    monkeypatch.setenv("AVAILABLE_KIB", "")
    subprocess.run([launcher, run], check=True, timeout=5)
    assert (run / "started").exists()


def test_unset_lock_is_logged(launcher, tmp_path, monkeypatch):
    run = tmp_path / "run"
    run.mkdir()
    _script(run / "run_palace.sh", "touch started")
    monkeypatch.delenv("PALACE_LOCK_FILE")
    subprocess.run([launcher, run], check=True, timeout=5)
    assert (run / "started").exists()
    log = (tmp_path / "launch/launcher.log").read_text()
    assert "PALACE_LOCK_FILE is unset: this launch takes no shared lock" in log


@pytest.fixture
def real_pgrep(launcher):
    if not (Path("/proc/self/comm").exists() and shutil.which("pgrep")):
        pytest.skip("needs /proc and pgrep")
    (launcher.parent / "pgrep").unlink()


def test_command_line_mentioning_solver_is_not_a_solver(real_pgrep, launcher, tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    _script(run / "run_palace.sh", "touch started")
    # A shell that waits on stdin; its command line only mentions the solver path.
    with subprocess.Popen(
        ["/bin/bash", "-c", "read -r _ # tail -f /x/palace-x86_64.bin.log"], stdin=subprocess.PIPE
    ) as other:
        try:
            subprocess.run([launcher, run], check=True, timeout=5)
            assert other.poll() is None
        finally:
            other.kill()
    assert (run / "started").exists()


@pytest.mark.parametrize("name", ["palace-x86_64.bin", "palace-aarch64.bin", "palace-a.bin"])
def test_process_named_as_solver_is_refused(real_pgrep, launcher, tmp_path, name):
    run = tmp_path / "run"
    run.mkdir()
    _script(run / "run_palace.sh", "touch started")
    solver = tmp_path / name
    shutil.copy2("/bin/sleep", solver)
    with subprocess.Popen([solver, "30"]) as other:
        try:
            assert subprocess.run([launcher, run], timeout=5).returncode == 3
        finally:
            other.kill()
    assert not (run / "started").exists()


def _script(path, body):
    path.write_text(f"#!/usr/bin/env bash\n{body}\n")
    path.chmod(0o755)
