from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
logging.getLogger("streamlit.runtime.scriptrunner_utils.script_run_context").setLevel(logging.ERROR)


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_url(url: str, timeout_seconds: int = 40) -> requests.Response:
    deadline = time.time() + timeout_seconds
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            response = requests.get(url, timeout=5)
            if response.ok:
                return response
        except requests.RequestException as exc:
            last_error = exc
        time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {url}. Last error: {last_error}")


def main() -> int:
    backend_port = get_free_port()
    frontend_port = get_free_port()
    backend_url = f"http://127.0.0.1:{backend_port}"
    frontend_url = f"http://127.0.0.1:{frontend_port}"

    backend = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(backend_port)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    frontend_env = os.environ.copy()
    frontend_env["DEBUGGER_BACKEND_URL"] = backend_url
    frontend = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "frontend/streamlit_app.py",
            "--server.headless",
            "true",
            "--server.address",
            "127.0.0.1",
            "--server.port",
            str(frontend_port),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=frontend_env,
    )

    try:
        backend_health = wait_for_url(f"{backend_url}/health")
        frontend_root = wait_for_url(frontend_url)

        snippet_response = requests.post(
            f"{backend_url}/review",
            data={
                "code": "def greet(names=[]):\n    try:\n        return eval('names')\n    except:\n        return []\n",
                "filename": "sample.py",
                "provider": "fallback",
            },
            timeout=30,
        )
        snippet_response.raise_for_status()

        file_response = requests.post(
            f"{backend_url}/review",
            data={"provider": "fallback"},
            files={"file": ("sample.py", b"print('hello')\n", "text/plain")},
            timeout=30,
        )
        file_response.raise_for_status()

        languages_response = requests.get(f"{backend_url}/languages", timeout=10)
        languages_response.raise_for_status()

        os.environ["DEBUGGER_BACKEND_URL"] = backend_url
        app_test = AppTest.from_file(str(ROOT / "frontend" / "streamlit_app.py"))
        app_test.run(timeout=30)
        app_test.selectbox[0].set_value("fallback")
        app_test.text_input[1].set_value("sample.py")
        app_test.text_area[0].set_value(
            "def greet(names=[]):\n    try:\n        return eval('names')\n    except:\n        return []\n"
        )
        app_test.button[0].click()
        app_test.run(timeout=60)

        metric_pairs = [(metric.label, metric.value) for metric in app_test.metric]
        if ("Issues", "3") not in metric_pairs:
            raise RuntimeError(f"Unexpected frontend metrics: {metric_pairs}")

        print("Backend health:", backend_health.json())
        print("Frontend status:", frontend_root.status_code, frontend_url)
        print("Snippet review score:", snippet_response.json()["result"]["score"])
        print("File review language:", file_response.json()["result"]["language"])
        print("Languages sample:", languages_response.json()["languages"][:5])
        print("Frontend metrics:", metric_pairs)
        return 0
    finally:
        for process in (frontend, backend):
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        backend_err = (backend.stderr.read() or "").strip()
        frontend_err = (frontend.stderr.read() or "").strip()
        if backend_err:
            print("Backend stderr:", backend_err[:1200], file=sys.stderr)
        if frontend_err:
            print("Frontend stderr:", frontend_err[:1200], file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
