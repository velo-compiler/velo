"""
Track 8 / T8.2: Pattern Exhaustiveness & Definite-Return Hardening.

Tests:
- Duplicate `kind` variant arms in `on` cannot fool definite-return analysis
- Exhaustive `kind` match covering all distinct variants passes definite-return
- Infinite `loop` containing a `break` is rejected as potentially non-returning (`[VELO-E0027]`)
- Infinite `loop` without `break` that returns passes definite-return
"""

import subprocess
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def _check_velo(tmp_path, name: str, code: str):
    src = tmp_path / name
    src.write_text(code, encoding="utf-8")
    return subprocess.run(
        [str(VELO_EXE), "check", str(src)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )


def test_duplicate_kind_arms_do_not_satisfy_definite_return(tmp_path):
    """Matching `.Red` 3 times on a 3-variant `kind` must still trigger [VELO-E0027]."""
    code = """kind Color {
    Red
    Green
    Blue
}

act to_num(c: Color) -> i32 {
    on c {
        .Red => return 1
        .Red => return 2
        .Red => return 3
    }
}

act main() -> i32 { return to_num(Color.Red) }
"""
    res = _check_velo(tmp_path, "dup_kind_arms.vl", code)
    assert res.returncode != 0
    assert "VELO-E0027" in (res.stdout + res.stderr)


def test_exhaustive_kind_arms_satisfy_definite_return(tmp_path):
    """Covering every distinct variant of `kind` satisfies definite-return without `else`."""
    code = """kind Color {
    Red
    Green
    Blue
}

act to_num(c: Color) -> i32 {
    on c {
        .Red => return 1
        .Green => return 2
        .Blue => return 3
    }
}

act main() -> i32 { return to_num(Color.Green) }
"""
    res = _check_velo(tmp_path, "exhaustive_kind_arms.vl", code)
    assert res.returncode == 0, res.stdout + res.stderr


def test_infinite_loop_with_break_rejected_by_definite_return(tmp_path):
    """An infinite `loop` with a `break` can exit without returning and must trigger [VELO-E0027]."""
    code = """act maybe_ret(flag: bool) -> i32 {
    loop {
        if flag {
            break
        }
        return 42
    }
}

act main() -> i32 { return maybe_ret(false) }
"""
    res = _check_velo(tmp_path, "loop_break_no_ret.vl", code)
    assert res.returncode != 0
    assert "VELO-E0027" in (res.stdout + res.stderr)


def test_infinite_loop_without_break_satisfies_definite_return(tmp_path):
    """An infinite `loop` with no direct `break` and an unconditional `return` passes."""
    code = """act always_ret() -> i32 {
    loop {
        return 42
    }
}

act main() -> i32 { return always_ret() }
"""
    res = _check_velo(tmp_path, "loop_always_ret.vl", code)
    assert res.returncode == 0, res.stdout + res.stderr
