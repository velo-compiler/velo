"""Phase 94 (94.3-94.4, 94.9-94.12) regression tests."""
from pathlib import Path
import subprocess
import pytest
from conftest import velo_exe

ROOT = Path(__file__).resolve().parent.parent.parent


def _run_velo(args, cwd=ROOT, timeout=60):
    return subprocess.run(
        [str(velo_exe())] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _build_and_run(tmp_path: Path, name: str, source: str):
    src_file = tmp_path / f"{name}.vl"
    exe_file = tmp_path / f"{name}.exe"
    src_file.write_text(source, encoding="utf-8")
    res = _run_velo(["build", str(src_file), "-o", str(exe_file)])
    assert res.returncode == 0, f"build failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    run = subprocess.run([str(exe_file)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    return run


def test_phase94_3_http_crlf_u64_and_chunked(tmp_path):
    code = """
use std.http
use std.io

act main() -> i32 {
    // 1. CRLF injection rejection in http_format_request
    mut bad_path = http_request_make("GET", "/ok\\r\\nX-Injected: yes")
    let w1 = http_format_request(@bad_path, "example.com")
    if str.len(w1) != 0 { println_str("FAIL_CRLF_PATH"); return 1 }
    http_request_free(@bad_path)

    mut bad_hdr = http_request_make("GET", "/ok")
    headers_set(@bad_hdr.headers, "X-Test", "val\\r\\nEvil: 1")
    let w2 = http_format_request(@bad_hdr, "example.com")
    if str.len(w2) != 0 { println_str("FAIL_CRLF_HDR"); return 2 }
    http_request_free(@bad_hdr)

    mut good_req = http_request_make("GET", "/ok")
    let w3 = http_format_request(@good_req, "example.com")
    if str.len(w3) == 0 { println_str("FAIL_GOOD_REQ"); return 3 }
    http_request_free(@good_req)

    // 2. Strict decimal digit & u64 overflow validation in http_parse_u64_checked
    mut v: u64 = 0
    if http_parse_u64_checked("", @v) { println_str("FAIL_EMPTY_U64"); return 4 }
    if http_parse_u64_checked("12a4", @v) { println_str("FAIL_ALPHA_U64"); return 5 }
    if http_parse_u64_checked("18446744073709551616", @v) { println_str("FAIL_OVERFLOW_U64"); return 6 }
    if !http_parse_u64_checked("18446744073709551615", @v) or v != (18446744073709551615 as u64) {
        println_str("FAIL_MAX_U64"); return 7
    }

    // 3. Transfer-Encoding: chunked decoded in http_parse_request, while CL+TE smuggling is rejected
    let raw_req = "POST /upload HTTP/1.1\\r\\nHost: x\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n5\\r\\nhello\\r\\n0\\r\\n\\r\\n"
    let parsed_req = http_parse_request(raw_req)
    if parsed_req.method != "POST" or parsed_req.body != "hello" or parsed_req.content_length != 5 {
        println_str("FAIL_REQ_CHUNKED"); return 8
    }
    let smuggle_req = "POST /upload HTTP/1.1\\r\\nHost: x\\r\\nContent-Length: 5\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n5\\r\\nhello\\r\\n0\\r\\n\\r\\n"
    let parsed_smuggle = http_parse_request(smuggle_req)
    if parsed_smuggle.method != "INVALID" or str.len(parsed_smuggle.body) != 0 {
        println_str("FAIL_REQ_SMUGGLE"); return 8
    }

    // 4. Transfer-Encoding: chunked decoded in http_parse_response
    let raw_resp = "HTTP/1.1 200 OK\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n5\\r\\nHello\\r\\n6\\r\\n World\\r\\n0\\r\\n\\r\\n"
    let parsed_resp = http_parse_response(raw_resp)
    if parsed_resp.status_code != (200 as u16) or parsed_resp.body != "Hello World" or parsed_resp.content_length != 11 {
        println_str("FAIL_RESP_CHUNKED"); return 9
    }

    // 5. Malformed chunked response rejected with 502
    let bad_resp = "HTTP/1.1 200 OK\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\nZZ\\r\\nbad\\r\\n"
    let parsed_bad = http_parse_response(bad_resp)
    if parsed_bad.status_code != (502 as u16) {
        println_str("FAIL_BAD_CHUNKED"); return 10
    }

    println_str("HTTP_OK")
    return 0
}
"""
    run = _build_and_run(tmp_path, "http_94_3", code)
    assert run.returncode == 0, f"HTTP test failed ({run.returncode}): {run.stdout} {run.stderr}"
    assert "HTTP_OK" in run.stdout


def test_phase94_4_crypto_chacha_poly1305_and_rand_range(tmp_path):
    chacha_src = (ROOT / "std" / "crypto" / "chacha20poly1305.vl").read_text(encoding="utf-8")
    assert "if g4_base >=" not in chacha_src, "Secret-dependent branch still present in poly1305_mac"
    block_fn = chacha_src.split("view act chacha20_block(")[1].split("view act chacha20_crypt(")[0]
    assert "heap_alloc(" not in block_fn, "chacha20_block should use stack arrays, not heap_alloc"

    code = """
use std.crypto
use std.io

act main() -> i32 {
    // 1. ChaCha20-Poly1305 round-trip + tamper detection
    mut key: [32]u8
    mut nonce: [12]u8
    mut i: usize = 0
    loop i < 32 { key[i] = (i as u8) + (1 as u8); i += 1 }
    i = 0
    loop i < 12 { nonce[i] = (i as u8) + (10 as u8); i += 1 }

    let pt = "Velo Phase 94 constant-time Poly1305 and stack ChaCha20!"
    let aad = "phase94-aad"
    let pt_len = str.len(pt)
    let aad_len = str.len(aad)
    mut ct: [128]u8
    mut out_pt: [128]u8
    mut tag: [16]u8

    chacha20poly1305_encrypt(@key[0], @nonce[0], aad as @u8, aad_len, pt as @u8, pt_len, @ct[0], @tag[0])
    let ok = chacha20poly1305_decrypt(@key[0], @nonce[0], aad as @u8, aad_len, @ct[0], pt_len, @tag[0], @out_pt[0])
    if !ok { println_str("FAIL_AEAD_OPEN"); return 1 }

    mut k: usize = 0
    loop k < pt_len {
        if out_pt[k] != pt[k] { println_str("FAIL_AEAD_MISMATCH"); return 2 }
        k += 1
    }

    // Flip 1 bit in tag and verify rejection
    tag[0] = tag[0] ^ (1 as u8)
    let bad_ok = chacha20poly1305_decrypt(@key[0], @nonce[0], aad as @u8, aad_len, @ct[0], pt_len, @tag[0], @out_pt[0])
    if bad_ok { println_str("FAIL_AEAD_TAMPER"); return 3 }

    // 2. Full u64 range guard in crypto_random_range(0, UINT64_MAX)
    let r = crypto_random_range(0 as u64, 0xFFFFFFFFFFFFFFFF as u64)
    if r == 0 and crypto_random_range(0 as u64, 0xFFFFFFFFFFFFFFFF as u64) == 0 {
        println_str("FAIL_RAND_ZERO")
        return 4
    }

    println_str("CRYPTO_OK")
    return 0
}
"""
    run = _build_and_run(tmp_path, "crypto_94_4", code)
    assert run.returncode == 0, f"Crypto test failed ({run.returncode}): {run.stdout} {run.stderr}"
    assert "CRYPTO_OK" in run.stdout


def test_phase94_9_driver_cc_uses_velo_host_platform():
    driver_src = (ROOT / "src" / "backend" / "driver" / "driver_cc.vl").read_text(encoding="utf-8")
    assert "velo_host_platform()" in driver_src
    assert 'fs_exists("C:/Windows")' not in driver_src


def test_phase94_10_frontend_defer_diag_and_string_escapes(tmp_path):
    # 1. Unclosed block comment must fail check
    f_comment = tmp_path / "unclosed_comment.vl"
    f_comment.write_text("act main() -> i32 {\n    /* unclosed\n    return 0\n}\n", encoding="utf-8")
    r1 = _run_velo(["check", str(f_comment)])
    assert r1.returncode != 0, "Unclosed block comment should fail velo check"

    # 2. Unknown character must fail check
    f_unk = tmp_path / "unknown_char.vl"
    f_unk.write_text("act main() -> i32 {\n    let x = $ 1\n    return x\n}\n", encoding="utf-8")
    r2 = _run_velo(["check", str(f_unk)])
    assert r2.returncode != 0, "Unknown character should fail velo check"

    # 3. UTF-8 BOM must fail check cleanly
    f_bom = tmp_path / "with_bom.vl"
    f_bom.write_bytes(b"\xef\xbb\xbfact main() -> i32 {\n    return 0\n}\n")
    r3 = _run_velo(["check", str(f_bom)])
    assert r3.returncode != 0, "UTF-8 BOM should fail velo check"

    # 4. Deeply nested type annotation must fail cleanly without stack overflow
    nested_type = "([1]" * 140 + "i32" + ")" * 140
    f_deep = tmp_path / "deep_type.vl"
    f_deep.write_text(f"act foo(x: {nested_type}) -> i32 {{\n    return 0\n}}\n", encoding="utf-8")
    r4 = _run_velo(["check", str(f_deep)])
    assert r4.returncode != 0
    assert "maximum depth" in (r4.stdout + r4.stderr).lower()

    # 5. break/continue inside loop nested in defer must be ALLOWED and run properly
    defer_ok_src = """
use std.io
act main() -> i32 {
    mut sum: i32 = 0
    {
        defer {
            mut i: i32 = 0
            loop i < 10 {
                i += 1
                if i == 2 { continue }
                if i == 5 { break }
                sum += i
            }
        }
    }
    if sum != 8 { return 1 }
    println_str("DEFER_LOOP_OK")
    return 0
}
"""
    run_defer = _build_and_run(tmp_path, "defer_loop_ok", defer_ok_src)
    assert run_defer.returncode == 0, f"Nested loop break/continue in defer failed: {run_defer.stdout} {run_defer.stderr}"
    assert "DEFER_LOOP_OK" in run_defer.stdout

    # 6. Direct defer break targeting outer loop must STILL be rejected
    f_defer_bad = tmp_path / "defer_break_bad.vl"
    f_defer_bad.write_text("act main() -> i32 {\n    loop true {\n        defer break\n    }\n    return 0\n}\n", encoding="utf-8")
    r5 = _run_velo(["check", str(f_defer_bad)])
    assert r5.returncode != 0, "Direct defer break targeting outer loop should be rejected"

    # 7. \x00 emitted instead of \0 in C output
    f_nul = tmp_path / "nul_escape.vl"
    c_nul = tmp_path / "nul_escape.c"
    f_nul.write_text('act main() -> i32 {\n    let s = "\\x001"\n    return str.len(s) as i32\n}\n', encoding="utf-8")
    r6 = _run_velo(["emit-c", str(f_nul), "-o", str(c_nul)])
    assert r6.returncode == 0, f"emit-c failed: {r6.stdout} {r6.stderr}"
    c_text = c_nul.read_text(encoding="utf-8")
    assert '\\x001' in c_text, "Expected \\x00 escape in emitted C string literal"


def test_phase94_11_formatter_parens_and_directory_zone(tmp_path):
    fmt_src = (ROOT / "src" / "tooling" / "formatter.vl").read_text(encoding="utf-8")
    dir_fn = fmt_src.split("act format_directory(")[1].split("act handle_fmt_cmd(")[0]
    assert "zone {" in dir_fn, "format_directory should wrap each file in a zone {}"

    sample = tmp_path / "sample.vl"
    sample.write_text(
        "act foo() -> i32 {\n"
        "bar(\n"
        "1,\n"
        "2\n"
        ")\n"
        "return 0\n"
        "}\n",
        encoding="utf-8",
    )
    r1 = _run_velo(["fmt", str(sample)])
    assert r1.returncode == 0, f"velo fmt failed: {r1.stdout} {r1.stderr}"
    formatted = sample.read_text(encoding="utf-8")
    expected = (
        "act foo() -> i32 {\n"
        "    bar(\n"
        "        1,\n"
        "        2\n"
        "    )\n"
        "    return 0\n"
        "}\n"
    )
    assert formatted == expected, f"Unexpected formatting:\n{formatted!r}"
    # Idempotence check
    r2 = _run_velo(["fmt", "--check", str(sample)])
    assert r2.returncode == 0, f"velo fmt --check failed after formatting: {r2.stdout}"


def test_phase94_12_repo_hygiene_and_gitignore():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("*.tmp", "*.obj", "*.o", "*.aof"):
        assert pattern in gitignore, f".gitignore missing {pattern}"

    tracked = subprocess.run(
        ["git", "ls-files"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    assert tracked.returncode == 0
    for line in tracked.stdout.splitlines():
        if "/" not in line:
            assert not line.endswith((".obj", ".o", ".tmp", ".aof")), f"Tracked root build artifact: {line}"
