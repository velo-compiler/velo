"""Phase 91 regression tests: Zone Escape Soundness & Codegen Correctness (Tasks 91.1-91.7)."""

import os
import subprocess
from pathlib import Path
import pytest
from conftest import cc_dir, velo_exe

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
VELO_EXE = velo_exe()


def _env():
    env = os.environ.copy()
    env["VELO_STD"] = str(REPO_ROOT / "std")
    cdir = cc_dir()
    if cdir and cdir not in env.get("PATH", ""):
        env["PATH"] = cdir + os.pathsep + env.get("PATH", "")
    return env


def _run(args, tmp_path: Path):
    return subprocess.run(
        [str(VELO_EXE)] + [str(a) for a in args],
        cwd=str(tmp_path),
        env=_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )


@pytest.fixture(autouse=True)
def require_compiler():
    if not VELO_EXE.exists():
        pytest.skip("bin/velo.exe not built")


def test_phase91_1_optional_reassignment(tmp_path):
    """Task 91.1: Mutable ?i32, ?bool, and ?@Struct reassignment to null and non-null values."""
    src = tmp_path / "opt_reassign.vl"
    src.write_text(
        """use std.io

data Point {
    x: i32
    y: i32
}

act main() {
    mut oi: ?i32 = 10
    oi = null
    let a = oi ?? 99
    oi = 42
    let b = oi ?? 99

    mut ob: ?bool = true
    ob = null
    let b1 = ob ?? false
    ob = true
    let b2 = ob ?? false

    mut pt = Point { x: 7, y: 8 }
    mut op: ?@Point = @pt
    op = null
    let has1 = op != null
    op = @pt
    let has2 = op != null

    println_str("a={a},b={b},b1={b1},b2={b2},h1={has1},h2={has2}")
}
""",
        encoding="utf-8",
    )
    res = _run(["run", src], tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "a=99,b=42,b1=false,b2=true,h1=false,h2=true" in res.stdout


def test_phase91_2_or_return_evaluates_error_before_defers(tmp_path):
    """Task 91.2: or wrap/return evaluates error payload before running defers / popping zones."""
    src = tmp_path / "or_return_defer.vl"
    src.write_text(
        """use std.io

mut g_tag: string = "BEFORE"

act fail_inner() -> i32 or string {
    fail "inner"
}

act get_tag() -> string {
    return g_tag
}

act flip_tag() {
    g_tag = "AFTER"
}

act run_check() -> i32 or string {
    g_tag = "BEFORE"
    defer flip_tag()
    let v = fail_inner() or wrap get_tag()
    return v
}

act main() {
    let r = run_check()
    println_str("ok={r.ok},err={r.err},after={g_tag}")
}
""",
        encoding="utf-8",
    )
    res = _run(["run", src], tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ok=false,err=BEFORE: inner,after=AFTER" in res.stdout


def test_phase91_3_zone_escape_strings_optionals_structs(tmp_path):
    """Task 91.3: Reject escaping zone-allocated strings, optionals, and structs with pointer fields."""
    cases = [
        (
            "escape_str_ret.vl",
            """act bad() -> string {
    zone {
        let s = str.concat("a", "b")
        return s
    }
}
act main() {}
""",
            "cannot return pointer allocated inside lexical zone",
        ),
        (
            "escape_str_assign.vl",
            """act bad() {
    mut outer: string = ""
    zone {
        outer = str.concat("a", "b")
    }
}
act main() {}
""",
            "zone-allocated pointer escapes into outer variable 'outer'",
        ),
        (
            "escape_struct_ptr.vl",
            """use sys.mem
data Box { p: @i32 }
act bad() -> Box {
    zone {
        let p = mem.alloc(@i32, 1)
        return Box { p: p }
    }
}
act main() {}
""",
            "cannot return pointer allocated inside lexical zone",
        ),
        (
            "escape_opt_ptr.vl",
            """use sys.mem
act bad() -> ?@i32 {
    zone {
        let p: ?@i32 = mem.alloc(@i32, 1)
        return p
    }
}
act main() {}
""",
            "cannot return pointer allocated inside lexical zone",
        ),
    ]
    for fname, code, expected in cases:
        f = tmp_path / fname
        f.write_text(code, encoding="utf-8")
        res = _run(["emit-c", f], tmp_path)
        assert res.returncode != 0, f"{fname} should have been rejected"
        assert expected in (res.stdout + res.stderr), f"{fname}: got {res.stdout + res.stderr}"

    # String literal returned from zone {} must still be accepted.
    ok_src = tmp_path / "ok_str_lit.vl"
    ok_src.write_text(
        """act ok() -> string {
    zone {
        return "static_literal"
    }
}
act main() { let _ = ok() }
""",
        encoding="utf-8",
    )
    ok_res = _run(["check", ok_src], tmp_path)
    assert ok_res.returncode == 0, ok_res.stdout + ok_res.stderr


def test_phase91_4_indirect_local_address_escapes(tmp_path):
    """Task 91.4: Reject escaping @local.field, @arr[i], casts, and alias `let p = @x; return p`."""
    cases = [
        (
            "alias_ret.vl",
            """act bad() -> @i32 {
    mut x: i32 = 10
    let p = @x
    return p
}
act main() {}
""",
            "cannot return address of local variable 'x'",
        ),
        (
            "field_ret.vl",
            """data Pair { a: i32, b: i32 }
act bad() -> @i32 {
    mut p = Pair { a: 1, b: 2 }
    return @p.b
}
act main() {}
""",
            "cannot return address of local variable 'p'",
        ),
        (
            "arr_ret.vl",
            """act bad() -> @i32 {
    mut arr: [4]i32 = [1, 2, 3, 4]
    return @arr[0]
}
act main() {}
""",
            "cannot return address of local variable 'arr'",
        ),
        (
            "cast_ret.vl",
            """act bad() -> @u8 {
    mut x: i32 = 7
    let p = @x
    return p as @u8
}
act main() {}
""",
            "cannot return address of local variable 'x'",
        ),
    ]
    for fname, code, expected in cases:
        f = tmp_path / fname
        f.write_text(code, encoding="utf-8")
        res = _run(["emit-c", f], tmp_path)
        assert res.returncode != 0, f"{fname} should have been rejected"
        assert expected in (res.stdout + res.stderr), f"{fname}: got {res.stdout + res.stderr}"

    # Taking address of a field through a pointer parameter is valid (not local stack).
    ok_src = tmp_path / "ok_param_field.vl"
    ok_src.write_text(
        """data Pair { a: i32, b: i32 }
act field_ptr(p: @Pair) -> @i32 {
    return @p.b
}
act main() {}
""",
        encoding="utf-8",
    )
    ok_res = _run(["check", ok_src], tmp_path)
    assert ok_res.returncode == 0, ok_res.stdout + ok_res.stderr


def test_phase91_5_single_evaluation_coalesce_and_strings(tmp_path):
    """Task 91.5: Single evaluation for ??, string ==/!=, and string += LHS."""
    src = tmp_path / "single_eval.vl"
    src.write_text(
        """use std.io

mut g_opt_calls: i32 = 0
mut g_str_calls: i32 = 0
mut g_idx_calls: i32 = 0

act make_some() -> ?i32 {
    g_opt_calls += 1
    return 77
}

act make_none() -> ?i32 {
    g_opt_calls += 1
    return null
}

act next_str() -> string {
    g_str_calls += 1
    return "abc"
}

act next_idx() -> i32 {
    g_idx_calls += 1
    return 0
}

act main() {
    let v1 = make_some() ?? 10
    let v2 = make_none() ?? 20
    let eq = (next_str() == next_str())
    let neq = (next_str() != next_str())
    mut arr: [2]string = ["hi", "ok"]
    arr[next_idx()] += "!"
    println_str("v1={v1},v2={v2},opt={g_opt_calls},eq={eq},neq={neq},str={g_str_calls},idx={g_idx_calls},s={arr[0]}")
}
""",
        encoding="utf-8",
    )
    res = _run(["run", src], tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "v1=77,v2=20,opt=2,eq=true,neq=false,str=4,idx=1,s=hi!" in res.stdout


def test_phase91_6_iso_c99_or_fallback_and_bare_main_return(tmp_path):
    """Task 91.6: emit_or_fallback_expr uses pure ISO C99 (no GNU ({ ... })) and bare return in main emits return 0;."""
    src = tmp_path / "iso_c99_main.vl"
    src.write_text(
        """use std.io

mut g_fb: i32 = 0

act ok_val() -> i32 or i32 { return 12 }
act err_val() -> i32 or i32 { fail 3 }
act fallback_val() -> i32 {
    g_fb += 1
    return 99
}

act main() {
    let a = ok_val() or fallback_val()
    let b = err_val() or fallback_val()
    println_str("a={a},b={b},fb={g_fb}")
    return
}
""",
        encoding="utf-8",
    )
    c_out = tmp_path / "iso_c99_main.c"
    emit_res = _run(["emit-c", src, "-o", c_out], tmp_path)
    assert emit_res.returncode == 0, emit_res.stdout + emit_res.stderr
    c_text = c_out.read_text(encoding="utf-8")
    assert "({ " not in c_text, "GNU statement expression leaked into emitted C"
    assert "return 0;" in c_text

    run_res = _run(["run", src], tmp_path)
    assert run_res.returncode == 0, run_res.stdout + run_res.stderr
    assert "a=12,b=99,fb=1" in run_res.stdout


def test_phase91_7_c_keyword_mangling(tmp_path):
    """Task 91.7: Velo identifiers matching C99/C11 keywords compile and execute cleanly."""
    src = tmp_path / "c_keywords.vl"
    src.write_text(
        """use std.io

data KeywordBox {
    switch: i32
    default: i32
    union: i32
}

act register(static: i32, short: i32) -> KeywordBox {
    let long = static + short
    return KeywordBox { switch: long, default: static, union: short }
}

act main() {
    let case = register(15, 27)
    let volatile = case.switch + case.default + case.union
    println_str("sw={case.switch},def={case.default},un={case.union},vol={volatile}")
}
""",
        encoding="utf-8",
    )
    res = _run(["run", src], tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "sw=42,def=15,un=27,vol=84" in res.stdout
