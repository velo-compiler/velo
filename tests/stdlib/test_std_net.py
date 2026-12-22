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

def test_std_net_addr():
    test_vl = REPO_ROOT / "std" / "tests" / "net" / "addr_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.net.addr tests passed" in res.stdout

def test_std_net_tcp():
    test_vl = REPO_ROOT / "std" / "tests" / "net" / "tcp_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.net.tcp loopback test passed" in res.stdout

def test_std_net_udp():
    test_vl = REPO_ROOT / "std" / "tests" / "net" / "udp_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.net.udp datagram test passed" in res.stdout

def test_std_net_module_import():
    test_vl = REPO_ROOT / "std" / "tests" / "net_module_import_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "PASS: std.net umbrella + Track 17 hardening tests passed" in res.stdout

def test_std_net_try_ops():
    test_vl = REPO_ROOT / "std" / "tests" / "net" / "try_ops_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.net.try_ops tests passed" in res.stdout


def test_std_net_opts_and_ipv6():
    test_vl = REPO_ROOT / "std" / "tests" / "net" / "opts_ipv6_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=get_env()
    )
    assert res.returncode == 0, f"run failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    assert "OK: std.net opts & ipv6 tests passed" in res.stdout


def test_std_net_read_timeout(tmp_path):
    """T2.1: Stalled peer times out cleanly with ErrorKind.Timeout on both Windows and Linux."""
    import socket
    import threading
    import time

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(1)

    def stall_server():
        try:
            conn, _ = srv.accept()
            time.sleep(1.0)
            conn.close()
        except Exception:
            pass
        finally:
            srv.close()

    t = threading.Thread(target=stall_server, daemon=True)
    t.start()

    src = tmp_path / "timeout_test.vl"
    src.write_text(
        f"""use std.io
use std.net
use std.error

act main() -> i32 {{
    let c_res = tcp_try_connect("127.0.0.1", {port} as u16)
    if not c_res.ok {{ return 1 }}
    let stream = c_res.val
    if not tcp_set_nodelay(stream, true) {{ tcp_close(stream); return 2 }}
    if not tcp_set_read_timeout(stream, 150 as u32) {{ tcp_close(stream); return 3 }}
    mut buf: [64]u8
    let r = tcp_try_read(stream, @buf[0], 64)
    tcp_close(stream)
    if r.ok {{ return 4 }}
    if not error_is_kind(r.err, ErrorKind.Timeout) {{
        println_str(error_format(r.err))
        return 5
    }}
    println_str("OK: tcp read timeout returned ErrorKind.Timeout")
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
    assert "OK: tcp read timeout returned ErrorKind.Timeout" in res.stdout


def test_std_net_ipv6_loopback(tmp_path):
    """T2.2: IPv6 loopback (::1) connect, echo, and tcp_shutdown_write."""
    import socket
    import threading

    try:
        srv = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        srv.bind(("::1", 0))
    except OSError:
        pytest.skip("IPv6 loopback ::1 not available on this host")
    port = srv.getsockname()[1]
    srv.listen(1)

    def echo_server():
        try:
            conn, _ = srv.accept()
            data = conn.recv(1024)
            conn.sendall(b"ECHO6:" + data)
            conn.close()
        except Exception:
            pass
        finally:
            srv.close()

    t = threading.Thread(target=echo_server, daemon=True)
    t.start()

    src = tmp_path / "ipv6_echo_test.vl"
    src.write_text(
        f"""use std.io
use std.net

act main() -> i32 {{
    let stream = tcp_connect("::1", {port} as u16)
    if stream == null {{ return 1 }}
    let sent = tcp_write_str(stream, "ping6")
    if sent != 5 {{ tcp_close(stream); return 2 }}
    let _sh = tcp_shutdown_write(stream)
    let reply = tcp_read_str(stream, 64)
    tcp_close(stream)
    if reply != "ECHO6:ping6" {{
        println_str(reply)
        return 3
    }}
    println_str("OK: ipv6 loopback echo passed")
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
    assert "OK: ipv6 loopback echo passed" in res.stdout
