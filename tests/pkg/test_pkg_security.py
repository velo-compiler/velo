"""
Unit and integration test suite for Phase 50 / Task 50.1:
Package supply chain integrity, cryptographic lockfile (velo.lock) verification,
tampering rejection, and repository SECURITY.md policy.
"""

import os
import sys
import subprocess
from pathlib import Path
import pytest

from release_meta import read_version
from conftest import velo_exe

REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
VELO_EXE = velo_exe()
SECURITY_MD = REPO_ROOT / "SECURITY.md"
def test_security_policy_document_exists():
    """Verify that SECURITY.md exists at repository root and defines complete disclosure policies."""
    assert SECURITY_MD.exists(), "SECURITY.md must exist in repository root"
    content = SECURITY_MD.read_text(encoding="utf-8")

    # Required sections
    assert "# Security Policy" in content
    assert "## Supported Versions" in content
    assert "## Reporting a Vulnerability" in content
    assert "## Response & Triage SLAs" in content
    assert "## Coordinated Disclosure Policy" in content
    assert "## Security Architecture & Invariants" in content

    # Key security commitments
    assert f"Velo v{read_version().split('.')[0]}.x" in content
    assert "security@velolang.org" in content
    assert "48 hours" in content
    assert "14 calendar days" in content
    assert "30 calendar days" in content
    assert "90-day" in content
    assert "velo.lock" in content
    assert "SHA-256" in content

def test_pkg_lock_generation_and_checksum_verification(tmp_path):
    """Verify that 'velo pkg lock' creates velo.lock and 'velo pkg install' verifies checksums."""
    if not VELO_EXE.exists():
        pytest.skip("bin/velo not built")

    pkg_dir = tmp_path / "test_pkg_app"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    deps_dir = pkg_dir / "deps" / "math_lib"
    deps_dir.mkdir(parents=True, exist_ok=True)

    # 1. Create a local dependency package
    dep_main = deps_dir / "main.vl"
    dep_main.write_text(
        "act add_nums(a: i32, b: i32) -> i32 {\n"
        "    return a + b\n"
        "}\n",
        encoding="utf-8"
    )

    # 2. Create app entry and velo.pkg manifest
    app_main = pkg_dir / "main.vl"
    app_main.write_text(
        "use std.io\n"
        'act main() -> i32 {\n'
        '    println_str("Hello from packaged app!")\n'
        '    return 0\n'
        '}\n',
        encoding="utf-8"
    )

    velo_pkg = pkg_dir / "velo.pkg"
    velo_pkg.write_text(
        'pkg "test_pkg_app" {\n'
        '    name: "test_pkg_app"\n'
        '    version: "1.0.0"\n'
        '    entry: "main.vl"\n'
        '}\n'
        'deps {\n'
        '    math_lib: local "deps/math_lib"\n'
        '}\n',
        encoding="utf-8"
    )

    # 3. Generate velo.lock with 'velo pkg lock'
    res_lock = subprocess.run([str(VELO_EXE), "pkg", "lock", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_lock.returncode == 0, f"velo pkg lock failed:\n{res_lock.stderr}\n{res_lock.stdout}"
    assert "Successfully generated velo.lock" in res_lock.stdout

    lock_file = pkg_dir / "velo.lock"
    assert lock_file.exists(), "velo.lock was not created"
    lock_content = lock_file.read_text(encoding="utf-8")
    assert 'package "math_lib"' in lock_content
    assert 'hash = "sha256:' in lock_content

    # 4. Verify that 'velo pkg install' verifies without modification
    res_install = subprocess.run([str(VELO_EXE), "pkg", "install", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_install.returncode == 0, f"velo pkg install failed:\n{res_install.stderr}\n{res_install.stdout}"
    assert "verified against velo.lock" in res_install.stdout

    # 5. Verify that 'velo pkg check' passes with valid lockfile
    res_check = subprocess.run([str(VELO_EXE), "pkg", "check", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_check.returncode == 0, f"velo pkg check failed:\n{res_check.stderr}\n{res_check.stdout}"
    assert "Verified velo.lock checksums" in res_check.stdout

def test_pkg_detects_tampered_dependency_contents(tmp_path):
    """Verify that tampering with dependency contents causes checksum verification failure."""
    if not VELO_EXE.exists():
        pytest.skip("bin/velo not built")

    pkg_dir = tmp_path / "tamper_test_app"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    deps_dir = pkg_dir / "deps" / "crypto_helper"
    deps_dir.mkdir(parents=True, exist_ok=True)

    dep_main = deps_dir / "main.vl"
    dep_main.write_text(
        "act get_secret() -> i32 {\n"
        "    return 42\n"
        "}\n",
        encoding="utf-8"
    )

    app_main = pkg_dir / "main.vl"
    app_main.write_text(
        "act main() -> i32 { return 0 }\n",
        encoding="utf-8"
    )

    velo_pkg = pkg_dir / "velo.pkg"
    velo_pkg.write_text(
        'pkg "tamper_app" {\n'
        '    name: "tamper_app"\n'
        '    version: "1.0.0"\n'
        '    entry: "main.vl"\n'
        '}\n'
        'deps {\n'
        '    crypto_helper: local "deps/crypto_helper"\n'
        '}\n',
        encoding="utf-8"
    )

    # 1. Generate lockfile
    res_lock = subprocess.run([str(VELO_EXE), "pkg", "lock", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_lock.returncode == 0

    # 2. Tamper with the dependency file
    dep_main.write_text(
        "act get_secret() -> i32 {\n"
        "    return 9999  // Tampered by unauthorized attacker\n"
        "}\n",
        encoding="utf-8"
    )

    # 3. 'velo pkg install' must reject tampered dependency
    res_install_tampered = subprocess.run([str(VELO_EXE), "pkg", "install", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_install_tampered.returncode != 0
    assert "Package checksum verification failed for 'crypto_helper'" in res_install_tampered.stdout or "Package checksum verification failed for 'crypto_helper'" in res_install_tampered.stderr
    assert "Package contents may have been tampered with or modified" in res_install_tampered.stdout or "Package contents may have been tampered with or modified" in res_install_tampered.stderr

    # 4. 'velo pkg check' must also reject tampered dependency
    res_check_tampered = subprocess.run([str(VELO_EXE), "pkg", "check", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_check_tampered.returncode != 0
    assert "Package checksum verification failed" in res_check_tampered.stdout or "Package checksum verification failed" in res_check_tampered.stderr

    # 5. 'velo pkg update' must update lockfile to accept new contents
    res_update = subprocess.run([str(VELO_EXE), "pkg", "update", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_update.returncode == 0
    assert "Successfully updated velo.lock" in res_update.stdout

    # 6. Now install must succeed with updated lock
    res_reinstall = subprocess.run([str(VELO_EXE), "pkg", "install", str(pkg_dir)], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_reinstall.returncode == 0
    assert "verified against velo.lock" in res_reinstall.stdout

def test_pkg_help_manual_documents_security_commands():
    """Verify that 'velo pkg help' and 'velo help' document lock, install, and update commands."""
    if not VELO_EXE.exists():
        pytest.skip("bin/velo not built")

    res_pkg_help = subprocess.run([str(VELO_EXE), "pkg", "help"], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_pkg_help.returncode == 0
    assert "velo pkg lock" in res_pkg_help.stdout
    assert "velo pkg install" in res_pkg_help.stdout
    assert "velo pkg update" in res_pkg_help.stdout

    res_cli_help = subprocess.run([str(VELO_EXE), "help"], cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res_cli_help.returncode == 0
    assert "velo pkg lock" in res_cli_help.stdout
    assert "velo pkg install" in res_cli_help.stdout
    assert "velo pkg update" in res_cli_help.stdout


def test_pkg_phase90_rejects_shell_injection_in_url(tmp_path):
    """Phase 90.1: Archive URLs containing shell metacharacters must be rejected before curl runs."""
    if not VELO_EXE.exists():
        pytest.skip("bin/velo not built")

    import json

    reg_dir = tmp_path / "registry"
    pkg_reg = reg_dir / "evil_pkg"
    pkg_reg.mkdir(parents=True, exist_ok=True)
    marker = tmp_path / "pwned.txt"
    (pkg_reg / "index.json").write_text(
        json.dumps({
            "name": "evil_pkg",
            "versions": {
                "1.0.0": {
                    "url": f"https://example.com/$(echo pwned > {marker.as_posix()}).tar.gz",
                    "sha256": "a" * 64,
                }
            },
        }),
        encoding="utf-8",
    )

    app_dir = tmp_path / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    (app_dir / "main.vl").write_text("act main() -> i32 { return 0 }\n", encoding="utf-8")
    (app_dir / "velo.pkg").write_text(
        'pkg "app" {\n    name: "app"\n    version: "0.1.0"\n    entry: "main.vl"\n}\n'
        'deps {\n    evil_pkg: "^1.0.0"\n}\n',
        encoding="utf-8",
    )

    reg_url = reg_dir.resolve().as_uri()
    res = subprocess.run(
        [str(VELO_EXE), "pkg", "install", str(app_dir), "--registry", reg_url],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode != 0
    assert not marker.exists(), "Shell injection executed!"
    out = res.stdout + res.stderr
    assert "Unsafe shell character rejected" in out


def test_pkg_phase90_rejects_tar_slip_and_symlinks(tmp_path):
    """Phase 90.2: Tarballs containing '../' traversal or symlinks must be rejected before extraction."""
    if not VELO_EXE.exists():
        pytest.skip("bin/velo not built")

    import hashlib
    import io
    import json
    import tarfile

    reg_dir = tmp_path / "registry"
    tarballs_dir = tmp_path / "tarballs"
    tarballs_dir.mkdir(parents=True, exist_ok=True)

    # Case 1: Path traversal '../escaped.txt'
    slip_tar = tarballs_dir / "slip-1.0.0.tar.gz"
    with tarfile.open(slip_tar, "w:gz") as tf:
        info = tarfile.TarInfo(name="../escaped.txt")
        payload = b"escaped"
        info.size = len(payload)
        tf.addfile(info, io.BytesIO(payload))
    slip_sha = hashlib.sha256(slip_tar.read_bytes()).hexdigest()

    # Case 2: Symlink member
    sym_tar = tarballs_dir / "sym-1.0.0.tar.gz"
    with tarfile.open(sym_tar, "w:gz") as tf:
        info = tarfile.TarInfo(name="evil_link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        tf.addfile(info)
    sym_sha = hashlib.sha256(sym_tar.read_bytes()).hexdigest()

    for pkg_name, tar_path, sha in (("slip_pkg", slip_tar, slip_sha), ("sym_pkg", sym_tar, sym_sha)):
        p_reg = reg_dir / pkg_name
        p_reg.mkdir(parents=True, exist_ok=True)
        (p_reg / "index.json").write_text(
            json.dumps({
                "name": pkg_name,
                "versions": {"1.0.0": {"url": tar_path.resolve().as_uri(), "sha256": sha}},
            }),
            encoding="utf-8",
        )
        app_dir = tmp_path / f"app_{pkg_name}"
        app_dir.mkdir(parents=True, exist_ok=True)
        (app_dir / "main.vl").write_text("act main() -> i32 { return 0 }\n", encoding="utf-8")
        (app_dir / "velo.pkg").write_text(
            f'pkg "app" {{\n    name: "app"\n    version: "0.1.0"\n    entry: "main.vl"\n}}\n'
            f'deps {{\n    {pkg_name}: "^1.0.0"\n}}\n',
            encoding="utf-8",
        )
        res = subprocess.run(
            [str(VELO_EXE), "pkg", "install", str(app_dir), "--registry", reg_dir.resolve().as_uri()],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert res.returncode != 0, f"Expected {pkg_name} install to fail:\n{res.stdout}\n{res.stderr}"
        assert "Unsafe archive entry rejected" in (res.stdout + res.stderr)
        assert not (app_dir / ".velo_cache" / "deps" / "escaped.txt").exists()


def test_pkg_phase90_publish_json_escapes_windows_paths(tmp_path):
    """Phase 90.4: 'velo pkg publish --json' must emit valid JSON even with Windows backslash paths."""
    if not VELO_EXE.exists():
        pytest.skip("bin/velo not built")

    import json

    pkg_dir = tmp_path / "pub_pkg"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "main.vl").write_text("act hello() -> i32 { return 1 }\n", encoding="utf-8")
    (pkg_dir / "velo.pkg").write_text(
        'pkg "pub_pkg" {\n    name: "pub_pkg"\n    version: "1.2.3"\n    entry: "main.vl"\n}\n',
        encoding="utf-8",
    )
    out_tar = pkg_dir / "sub\\dir" / "pub_pkg-1.2.3.tar.gz"
    res = subprocess.run(
        [str(VELO_EXE), "pkg", "publish", str(pkg_dir), "--out", str(out_tar), "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 0, f"velo pkg publish failed:\n{res.stdout}\n{res.stderr}"
    parsed = json.loads(res.stdout)
    assert parsed["name"] == "pub_pkg"
    assert parsed["version"] == "1.2.3"
    assert len(parsed["sha256"]) == 64


