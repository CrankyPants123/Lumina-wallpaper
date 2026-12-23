import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows named mutex")
@pytest.mark.parametrize("activate_existing", [True, False])
def test_concurrent_launches_keep_one_instance(activate_existing):
    program = """
import sys
import time
from PySide6.QtCore import QCoreApplication, QTimer
from app.single_instance import SingleInstance

app = QCoreApplication([])
guard = SingleInstance(sys.argv[1])
listen = guard.server.listen

def delayed_listen(name):
    time.sleep(0.3)
    return listen(name)

def activated():
    print("activated", flush=True)
    app.quit()

guard.server.listen = delayed_listen
guard.activated.connect(activated)
print("ready", flush=True)
sys.stdin.readline()
if guard.acquire(activate_existing=sys.argv[2] == "show"):
    print("primary", flush=True)
    QTimer.singleShot(3000, app.quit)
    app.exec()
    guard.close()
else:
    print("secondary", flush=True)
"""
    name = f"LuminaWallpaper-Test-{uuid4()}"
    root = Path(__file__).resolve().parents[1]
    children = []
    try:
        for _ in range(2):
            child = subprocess.Popen(
                [sys.executable, "-c", program, name, "show" if activate_existing else "silent"],
                cwd=root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            children.append(child)

        for child in children:
            assert child.stdout.readline().strip() == "ready"
        for child in children:
            child.stdin.write("\n")
            child.stdin.flush()
        outcomes = []
        for child in children:
            stdout, stderr = child.communicate(timeout=10)
            assert child.returncode == 0, stderr
            outcomes.append(stdout.splitlines())
        primary = ["primary", "activated"] if activate_existing else ["primary"]
        assert sorted(outcomes) == [primary, ["secondary"]]
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()


@pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="Linux file-lock single-instance test",
)
def test_linux_two_processes_cannot_both_acquire():
    program = """
import sys
import time
from PySide6.QtCore import QCoreApplication
from app.single_instance import SingleInstance

app = QCoreApplication([])
guard = SingleInstance(sys.argv[1])
print("ready", flush=True)
sys.stdin.readline()
if guard.acquire():
    print("primary", flush=True)
    time.sleep(3.0)
else:
    print("secondary", flush=True)
guard.close()
"""
    name = f"LuminaWallpaper-Linux-Test-{uuid4()}"
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    children = []
    try:
        for _ in range(2):
            child = subprocess.Popen(
                [sys.executable, "-c", program, name],
                cwd=root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            children.append(child)
        for child in children:
            assert child.stdout.readline().strip() == "ready"
        for child in children:
            child.stdin.write("\n")
            child.stdin.flush()
        outcomes = []
        for child in children:
            stdout, stderr = child.communicate(timeout=10)
            assert child.returncode == 0, stderr
            outcomes.append(stdout.splitlines())
        assert sorted(outcomes) == [["primary"], ["secondary"]]
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()
