import atexit
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from typing import NamedTuple

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The app reads DATA_DIR when it is imported. Set it before any test module does that, so that
# tests never touch the database and files of an app that is used locally.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="chirp2uvpro-tests-")
atexit.register(shutil.rmtree, os.environ["DATA_DIR"], ignore_errors=True)


class Server(NamedTuple):
    url: str
    db_path: str


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    """Runs the app on a free port, with its own database. Starts when a test first asks for it."""
    data_dir = tmp_path_factory.mktemp("server-data")
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", "flask", "--app", "src.app.main:app", "run", f"--port={port}"],
        cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT, "DATA_DIR": str(data_dir)},
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            if process.poll() is not None:
                raise RuntimeError(f"Server stopped with exit code {process.returncode}")
            try:
                urllib.request.urlopen(f"{url}/health", timeout=5).close()
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise RuntimeError("Server failed to start within timeout")
                time.sleep(0.1)
        yield Server(url, str(data_dir / "app.db"))
    finally:
        process.terminate()
        process.wait()


@pytest.fixture
def clear_db(server):
    """Empties the test server's history before a test."""
    conn = sqlite3.connect(server.db_path)
    with conn:
        conn.execute("DELETE FROM conversion_history")
    conn.close()
