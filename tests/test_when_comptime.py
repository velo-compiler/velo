"""
Compile-time conditional compilation (`when`) test suite (Phase 96 / Task 96.1).

Verifies:
- Top-level and statement-level `when` / `else when` / `else` pruning
- Build modes (`debug`, `release`), `freestanding`, `target_os`, `target_arch`
- Feature flags via `--feature`, `--feature=...`, and `VELO_FEATURES`
- Inactive `use std.*` branches pruned before `--freestanding` validation
- Compile-time diagnostics on unknown flags, runtime expressions, and `view when`
"""

import os
import subprocess
from pathlib import Path

import pytest

from conftest import require_velo_exe


def _emit_c(tmp_path: Path, src: str, extra_args=None, env_overrides=None):
    velo = require_velo_exe()
    vl = tmp_path / "prog.vl"
    out_c = tmp_path / "prog.c"
    vl.write_text(src, encoding="utf-8")
    cmd = [str(velo), "emit-c", str(vl), "-o", str(out_c)]
    if extra_args:
        cmd.extend(extra_args)
    env = os.environ.copy()
    if env_overrides:
        env.update(env_overrides)
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    c_text = out_c.read_text(encoding="utf-8") if out_c.exists() else ""
    return res, c_text


def _run_velo(tmp_path: Path, src: str, extra_args=None, env_overrides=None):
    velo = require_velo_exe()
    vl = tmp_path / "prog.vl"
    vl.write_text(src, encoding="utf-8")
    cmd = [str(velo), "run", str(vl)]
    if extra_args:
        cmd.extend(extra_args)
    env = os.environ.copy()
    if env_overrides:
        env.update(env_overrides)
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def test_when_debug_and_release_prunes_inactive_c_code(tmp_path):
    src = """
use std.io

act main() -> i32 {
    when debug {
        io.println("MODE_DEBUG_SENTINEL")
    } else when release {
        io.println("MODE_RELEASE_SENTINEL")
    } else {
        io.println("MODE_DEFAULT_SENTINEL")
    }
    return 0
}
"""
    res_dbg, c_dbg = _emit_c(tmp_path, src, extra_args=["--debug"])
    assert res_dbg.returncode == 0, res_dbg.stdout + res_dbg.stderr
    assert "MODE_DEBUG_SENTINEL" in c_dbg
    assert "MODE_RELEASE_SENTINEL" not in c_dbg
    assert "MODE_DEFAULT_SENTINEL" not in c_dbg

    res_rel, c_rel = _emit_c(tmp_path, src, extra_args=["--release"])
    assert res_rel.returncode == 0, res_rel.stdout + res_rel.stderr
    assert "MODE_RELEASE_SENTINEL" in c_rel
    assert "MODE_DEBUG_SENTINEL" not in c_rel
    assert "MODE_DEFAULT_SENTINEL" not in c_rel

    res_def, c_def = _emit_c(tmp_path, src)
    assert res_def.returncode == 0, res_def.stdout + res_def.stderr
    assert "MODE_DEFAULT_SENTINEL" in c_def
    assert "MODE_DEBUG_SENTINEL" not in c_def


def test_when_top_level_target_os_and_arch(tmp_path):
    src = """
when target_os == "linux" and target_arch == "aarch64" {
    act tag() -> i32 { return 42 }
} else when target_os == "windows" {
    act tag() -> i32 { return 7 }
} else {
    act tag() -> i32 { return 99 }
}

act main() -> i32 {
    return tag()
}
"""
    res_arm, c_arm = _emit_c(
        tmp_path, src, extra_args=["--target", "aarch64-unknown-linux-gnu"]
    )
    assert res_arm.returncode == 0, res_arm.stdout + res_arm.stderr
    assert "return 42;" in c_arm
    assert "return 7;" not in c_arm

    res_win, c_win = _emit_c(
        tmp_path, src, extra_args=["--target=x86_64-pc-windows-msvc"]
    )
    assert res_win.returncode == 0, res_win.stdout + res_win.stderr
    assert "return 7;" in c_win
    assert "return 42;" not in c_win


def test_when_freestanding_skips_hosted_use_import(tmp_path):
    src = """
when not freestanding {
    use std.io
}

act main() -> i32 {
    when freestanding {
        return 11
    } else {
        io.println("hosted")
        return 22
    }
}
"""
    res_fs, c_fs = _emit_c(tmp_path, src, extra_args=["--freestanding"])
    assert res_fs.returncode == 0, res_fs.stdout + res_fs.stderr
    assert "return 11;" in c_fs
    assert "return 22;" not in c_fs


def test_when_feature_flags_cli_and_env(tmp_path):
    src = """
use std.io

act main() -> i32 {
    when feature("telemetry") and not release {
        io.println("TELEMETRY_ON")
    } else {
        io.println("TELEMETRY_OFF")
    }
    return 0
}
"""
    res_on = _run_velo(tmp_path, src, extra_args=["--feature", "telemetry"])
    assert res_on.returncode == 0, res_on.stdout + res_on.stderr
    assert "TELEMETRY_ON" in res_on.stdout

    res_off = _run_velo(
        tmp_path, src, extra_args=["--feature=telemetry", "--release"]
    )
    assert res_off.returncode == 0, res_off.stdout + res_off.stderr
    assert "TELEMETRY_OFF" in res_off.stdout

    res_env, c_env = _emit_c(
        tmp_path, src, env_overrides={"VELO_FEATURES": "alpha,telemetry,beta"}
    )
    assert res_env.returncode == 0, res_env.stdout + res_env.stderr
    assert "TELEMETRY_ON" in c_env
    assert "TELEMETRY_OFF" not in c_env


def test_when_rejects_unknown_flag_and_non_constant_condition(tmp_path):
    bad_flag = """
act main() -> i32 {
    when unknown_magic_flag {
        return 1
    }
    return 0
}
"""
    res1, _ = _emit_c(tmp_path, bad_flag)
    assert res1.returncode != 0
    assert "unknown compile-time condition" in (res1.stdout + res1.stderr)

    bad_feat = """
act main() -> i32 {
    when feature(123) {
        return 1
    }
    return 0
}
"""
    res2, _ = _emit_c(tmp_path, bad_feat)
    assert res2.returncode != 0
    assert "single string literal" in (res2.stdout + res2.stderr)


def test_when_nested_and_view_rejected(tmp_path):
    nested = """
use std.io

act main() -> i32 {
    when true {
        when not false {
            io.println("NESTED_OK")
        }
    }
    return 0
}
"""
    res = _run_velo(tmp_path, nested)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "NESTED_OK" in res.stdout

    bad_view = """
view when true {
    act f() -> i32 { return 1 }
}
act main() -> i32 { return 0 }
"""
    res_v, _ = _emit_c(tmp_path, bad_view)
    assert res_v.returncode != 0
    assert "'view' cannot be applied to 'when'" in (res_v.stdout + res_v.stderr)
