import os
import subprocess
import pytest
from pathlib import Path
from conftest import cc_dir, velo_exe

REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
VELO_EXE = velo_exe()

def get_env():
    env = os.environ.copy()
    if cc_dir() not in env.get("PATH", ""):
        env["PATH"] = cc_dir() + ";" + env.get("PATH", "")
    return env

def test_std_http_status():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "status_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http.status tests passed" in res.stdout

def test_std_http_url():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "url_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http.url tests passed" in res.stdout

def test_std_http_headers():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "headers_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http.headers tests passed" in res.stdout

def test_std_http_codec():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "codec_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http codec tests passed" in res.stdout

def test_std_http_server_client():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "server_client_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http server/client test passed" in res.stdout

def test_std_http_async_server_client():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "async_http_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http async client/server test passed" in res.stdout

def test_std_http_module_import():
    test_vl = REPO_ROOT / "std" / "tests" / "http_module_import_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "PASS: std.http umbrella import all tests passed" in res.stdout


def test_std_http_phase94_safety():
    """Phase 94.1-94.2: Verify exact request buffer sizing and fail-closed response buffer growth."""
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "phase94_safety_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http phase94 safety tests passed" in res.stdout


def test_std_http_phase94_long_query_and_large_response(tmp_path):
    """Phase 94.1-94.2: End-to-end HTTP client request with >1 KiB query string and >40 KiB response."""
    import http.server
    import threading

    received_paths = []
    payload = "Z" * 45000

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received_paths.append(self.path)
            body = payload.encode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.handle_request, daemon=True)
    t.start()

    long_q = "q=" + ("x" * 1200)
    scheme = "http"
    target_url = f"{scheme}://127.0.0.1:{port}/search?{long_q}"
    client_vl = tmp_path / "phase94_client_e2e.vl"
    client_vl.write_text(
        'use std.http.client\n'
        'use std.http.response\n'
        'use std.io\n\n'
        'act main() -> i32 {\n'
        f'    mut resp = http_get("{target_url}")\n'
        '    if resp.status_code != (200 as u16) { return 1 }\n'
        '    if str.len(resp.body) != 45000 { return 2 }\n'
        '    http_response_free(@resp)\n'
        '    io.println_str("OK: phase94 e2e passed")\n'
        '    return 0\n'
        '}\n',
        encoding="utf-8",
    )

    try:
        res = subprocess.run(
            [str(VELO_EXE), "run", str(client_vl)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            env=get_env(),
            timeout=30,
        )
    finally:
        server.server_close()

    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: phase94 e2e passed" in res.stdout
    assert len(received_paths) == 1
    assert received_paths[0] == f"/search?{long_q}"


def test_std_http_try_ops():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "try_ops_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env(),
        timeout=30,
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http.try_ops tests passed" in res.stdout


