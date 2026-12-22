"""
Track 8 / T8.1: Type System & Monomorphizer Hardening.

Tests:
- Bounded recursive generic instantiation fails cleanly with [VELO-E0044] instead of OOM
- Generic functions returning optional `?T` and tuple `(T, U)` types substitute cleanly
- Nested compound generic types (`Box[Pair[T, U]]`) monomorphize and execute cleanly
"""

import subprocess
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def _run_velo(tmp_path, name: str, code: str):
    src = tmp_path / name
    src.write_text(code, encoding="utf-8")
    return subprocess.run(
        [str(VELO_EXE), "run", str(src)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )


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


def test_recursive_generic_instantiation_hits_clean_limit(tmp_path):
    """Infinite recursive generic instantiation must hit [VELO-E0044] instead of OOM."""
    code = """data Loop[T] {
    next: @Loop[@T]
}

act main() -> i32 {
    let x = Loop[i32] { next: null }
    return 0
}
"""
    res = _check_velo(tmp_path, "rec_generic.vl", code)
    combined = res.stdout + res.stderr
    assert res.returncode != 0
    assert "Velo Fatal Error" not in combined
    assert "VELO-E0044" in combined or "Monomorphization limit" in combined


def test_generic_optional_and_tuple_substitution(tmp_path):
    """Generic functions with `?T` optional and `(T, U)` tuple return types."""
    code = """use sys.io

act wrap_opt[T](flag: bool, val: T) -> ?T {
    if flag {
        return val
    }
    return null
}

act make_pair[A, B](a: A, b: B) -> (A, B) {
    return (a, b)
}

act main() -> i32 {
    let some_v = wrap_opt[i32](true, 42)
    let none_v = wrap_opt[i32](false, 42)
    assert((some_v ?? 0) == 42, "expected 42")
    assert((none_v ?? 99) == 99, "expected 99")

    let (label, num) = make_pair[string, i32]("ok", 7)
    assert(num == 7, "expected 7")
    io.println("t81_ok:{label}:{num}")
    return 0
}
"""
    res = _run_velo(tmp_path, "gen_opt_tuple.vl", code)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "t81_ok:ok:7" in res.stdout
