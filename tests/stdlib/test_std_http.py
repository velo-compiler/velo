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
    assert "PASS: std.http umbrella + Track 15 hardening tests passed" in res.stdout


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


def test_std_http_router_query_chunked():
    test_vl = REPO_ROOT / "std" / "tests" / "http" / "router_query_chunked_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env(),
        timeout=30,
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.http router, query & chunked tests passed" in res.stdout


def test_std_http_keepalive_and_chunked_e2e(tmp_path):
    """T2.3: Client sends 3 sequential HTTP/1.1 requests over ONE persistent connection including chunked response."""
    import socket
    import threading

    connections = []

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(4)

    def ka_server():
        try:
            conn, _ = srv.accept()
            connections.append(1)
            for idx in range(3):
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                if not data:
                    break
                if idx == 0:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: keep-alive\r\n\r\nfirst")
                elif idx == 1:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\nConnection: keep-alive\r\n\r\nsecond")
                else:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n5\r\nthird\r\n6\r\n-chunk\r\n0\r\n\r\n")
            conn.close()
        except Exception:
            pass
        finally:
            srv.close()

    t = threading.Thread(target=ka_server, daemon=True)
    t.start()

    src = tmp_path / "keepalive_e2e.vl"
    src.write_text(
        f"""use std.io
use std.http

act main() -> i32 {{
    let c_res = http_conn_open("127.0.0.1", {port} as u16)
    if not c_res.ok {{ return 1 }}
    let conn = c_res.val

    let r1 = http_conn_get(conn, "/one")
    if not r1.ok or r1.val.body != "first" {{ http_conn_close(conn); return 2 }}

    let r2 = http_conn_post(conn, "/two", "text/plain", "hi")
    if not r2.ok or r2.val.body != "second" {{ http_conn_close(conn); return 3 }}

    let r3 = http_conn_get(conn, "/three")
    if not r3.ok or r3.val.body != "third-chunk" {{ http_conn_close(conn); return 4 }}

    if conn.requests_sent != 3 {{ http_conn_close(conn); return 5 }}
    http_conn_close(conn)
    println_str("OK: http keep-alive 3-request e2e passed")
    return 0
}}
""",
        encoding="utf-8",
    )
    res = subprocess.run(
        [str(VELO_EXE), "run", str(src)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env(),
        timeout=30,
    )
    assert res.returncode == 0, f"run failed ({res.returncode}):\n{res.stdout}\n{res.stderr}"
    assert "OK: http keep-alive 3-request e2e passed" in res.stdout
    assert len(connections) == 1


def test_std_http_server_limits_431_and_413(tmp_path):
    """T2.4: Oversized headers return 431 and oversized bodies return 413 cleanly."""
    import socket
    import threading

    # Serve two raw client payloads to a Velo server with tight limits (128B header, 32B body)
    srv_ready = threading.Event()
    port_box = []
    client_results = []

    def raw_client():
        srv_ready.wait(timeout=10)
        port = port_box[0]
        # 1. Oversized header -> expect 431
        s1 = socket.create_connection(("127.0.0.1", port), timeout=5)
        s1.sendall(b"GET / HTTP/1.1\r\nX-Big: " + (b"A" * 200) + b"\r\n\r\n")
        client_results.append(s1.recv(1024).decode("ascii", errors="replace"))
        s1.close()
        # 2. Oversized body -> expect 413
        s2 = socket.create_connection(("127.0.0.1", port), timeout=5)
        s2.sendall(b"POST /up HTTP/1.1\r\nContent-Length: 200\r\n\r\n" + (b"B" * 200))
        client_results.append(s2.recv(1024).decode("ascii", errors="replace"))
        s2.close()

    # Pick a free port
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    free_port = probe.getsockname()[1]
    probe.close()
    port_box.append(free_port)

    src = tmp_path / "limits_server.vl"
    src.write_text(
        f"""use std.io
use std.net
use std.http

act main() -> i32 {{
    let srv = http_server_listen("127.0.0.1", {free_port} as u16)
    if srv == null {{ return 1 }}
    println_str("READY")
    mut lim = HttpServerLimits {{ max_header_bytes: 128, max_body_bytes: 32, read_timeout_ms: 2000 as u32 }}
    mut handled: i32 = 0
    loop handled < 2 {{
        let client = tcp_accept(srv.listener)
        if client == null {{ break }}
        mut req = http_request_make("GET", "/")
        mut err_status: u16 = 0 as u16
        if not http_server_read_request(client, @lim, @req, @err_status) {{
            if err_status != (0 as u16) {{
                http_respond_text(client, err_status, "limit exceeded")
            }} else {{
                tcp_close(client)
            }}
        }} else {{
            http_respond_text(client, 200 as u16, "ok")
            http_request_free(@req)
        }}
        handled += 1
    }}
    http_server_close(srv)
    return 0
}}
""",
        encoding="utf-8",
    )

    t = threading.Thread(target=raw_client, daemon=True)
    t.start()
    proc = subprocess.Popen(
        [str(VELO_EXE), "run", str(src)],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        env=get_env(),
    )
    try:
        line = proc.stdout.readline()
        assert "READY" in line
        srv_ready.set()
        out, err = proc.communicate(timeout=20)
        t.join(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert proc.returncode == 0, f"server failed ({proc.returncode}): {err}"
    assert len(client_results) == 2
    assert "431" in client_results[0], f"Expected 431, got: {client_results[0]}"
    assert "413" in client_results[1], f"Expected 413, got: {client_results[1]}"



