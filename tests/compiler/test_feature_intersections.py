"""
Track 5 / T5.1: Cross-Feature Compiler Stress Suite.

End-to-end compile-and-run tests combining major Velo language features:
1. Generics + `pact` constraints + `or return` / `or wrap` + `defer`
2. `dyn pact` dispatch inside a `zone` block with escape-analysis checks
3. Capturing stack closures (`dyn act(...) -> Ret`) passed into generic higher-order functions
4. `when target_os == ...` inside generic functions and conditional `data` blocks
5. Const generics + SIMD vectors + tuples + `on` pattern matching
"""

import subprocess
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def _run_velo(tmp_path, name: str, code: str, extra_args=None):
    src_file = tmp_path / name
    src_file.write_text(code, encoding="utf-8")
    cmd = [str(VELO_EXE), "run", str(src_file)]
    if extra_args:
        cmd.extend(extra_args)
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _emit_c(tmp_path, name: str, code: str, extra_args=None):
    src_file = tmp_path / name
    out_c = tmp_path / f"{name}.c"
    src_file.write_text(code, encoding="utf-8")
    cmd = [str(VELO_EXE), "emit-c", str(src_file), "-o", str(out_c)]
    if extra_args:
        cmd.extend(extra_args)
    res = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    c_text = out_c.read_text(encoding="utf-8", errors="replace") if out_c.exists() else ""
    return res, c_text


def test_intersection_1_generics_pact_or_wrap_defer(tmp_path):
    """Generics + pact constraints + or return / or wrap + defer."""
    code = """use sys.io

pact Validate {
    act check(self: @Self) -> i32 or string
}

data Packet {
    code: i32
}

act Packet.check(self: @Packet) -> i32 or string {
    if self.code < 0 {
        fail "negative code"
    }
    return self.code * 10
}

act bump(p: @i32) {
    p.@ = p.@ + 1
}

act process_item[T: Validate](item: @T, cleaned: @i32) -> i32 or string {
    defer bump(cleaned)
    let v = item.check() or wrap "validation failed"
    return v + 5
}

act run_pipeline[T: Validate](item: @T, cleaned: @i32) -> i32 or string {
    let res = process_item[T](item, cleaned) or return
    return res * 2
}

act main() -> i32 {
    mut cleaned: i32 = 0
    let p_ok = Packet { code: 4 }
    let r1 = run_pipeline[Packet](@p_ok, @cleaned)
    assert(r1.ok, "expected ok")
    assert(r1.val == 90, "expected 90")
    assert(cleaned == 1, "expected defer once")

    let p_bad = Packet { code: -1 }
    let r2 = run_pipeline[Packet](@p_bad, @cleaned)
    assert(not r2.ok, "expected err")
    assert(cleaned == 2, "expected defer twice")
    io.println("intersection1_ok:{r1.val}:{cleaned}")
    return 0
}
"""
    res = _run_velo(tmp_path, "inter1.vl", code)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "intersection1_ok:90:2" in res.stdout


def test_intersection_2_dyn_pact_in_zone_and_escape_rejection(tmp_path):
    """dyn pact dispatch inside a zone block works; escaping a zone-backed dyn pact is rejected."""
    valid_code = """use sys.io
use sys.mem

pact Scorer {
    act score(self: @Self, bonus: i32) -> i32
}

data Acc {
    base: i32
}

act Acc.score(self: @Acc, bonus: i32) -> i32 {
    self.base = self.base + bonus
    return self.base
}

act apply_score(s: dyn Scorer, delta: i32) -> i32 {
    return s.score(delta)
}

act compute_in_zone(start: i32, delta: i32) -> i32 {
    mut total: i32 = 0
    zone {
        let p: @Acc = mem.alloc(@Acc, 1)
        p.base = start
        let d: dyn Scorer = p
        total = apply_score(d, delta)
    }
    return total
}

act main() -> i32 {
    let out = compute_in_zone(10, 7)
    assert(out == 17, "expected 17")
    io.println("intersection2_ok:{out}")
    return 0
}
"""
    res = _run_velo(tmp_path, "inter2_ok.vl", valid_code)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "intersection2_ok:17" in res.stdout

    # Regression: returning a dyn pact fat pointer backed by a lexical zone allocation must fail.
    escape_code = """use sys.mem

pact Scorer {
    act score(self: @Self, bonus: i32) -> i32
}

data Acc {
    base: i32
}

act Acc.score(self: @Acc, bonus: i32) -> i32 {
    return self.base + bonus
}

act bad_escape() -> dyn Scorer {
    zone {
        let p: @Acc = mem.alloc(@Acc, 1)
        p.base = 5
        let d: dyn Scorer = p
        return d
    }
}

act main() -> i32 {
    return 0
}
"""
    res_esc, _ = _emit_c(tmp_path, "inter2_escape.vl", escape_code)
    assert res_esc.returncode != 0, "zone-backed dyn pact escape must be rejected"
    assert "cannot return pointer allocated inside lexical zone" in (res_esc.stdout + res_esc.stderr)


def test_intersection_3_capturing_closures_in_generic_hof(tmp_path):
    """Regression: capturing stack closures passed into generic higher-order functions."""
    code = """use sys.io

act map_twice[T](x: T, f: dyn act(T) -> T) -> T {
    return f(f(x))
}

act fold_pair[T](a: T, b: T, f: dyn act(T, T) -> T) -> T {
    return f(a, b)
}

act main() -> i32 {
    let factor: i32 = 3
    let offset: i32 = 1
    let r1 = map_twice[i32](2, act(v: i32) => v * factor + offset)
    assert(r1 == 22, "expected 22")

    let bias: i64 = 10
    let r2 = fold_pair[i64](4, 6, act(x: i64, y: i64) => x + y + bias)
    assert(r2 == 20, "expected 20")
    io.println("intersection3_ok:{r1}:{r2}")
    return 0
}
"""
    res = _run_velo(tmp_path, "inter3.vl", code)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "intersection3_ok:22:20" in res.stdout


def test_intersection_4_when_target_os_in_generics_and_data(tmp_path):
    """when target_os == ... around generic data blocks and inside generic functions."""
    code = """use sys.io

when target_os == "windows" {
    data PlatformBox[T] {
        value: T
        os_tag: i32
    }
} else {
    data PlatformBox[T] {
        value: T
        os_tag: i32
    }
}

act platform_code[T](box: @PlatformBox[T]) -> i32 {
    when target_os == "windows" {
        return box.os_tag + 100
    } else when target_os == "linux" {
        return box.os_tag + 200
    } else {
        return box.os_tag + 300
    }
}

act main() -> i32 {
    let b = PlatformBox[i32] { value: 42, os_tag: 7 }
    let c = platform_code[i32](@b)
    when target_os == "windows" {
        assert(c == 107, "expected 107")
    } else when target_os == "linux" {
        assert(c == 207, "expected 207")
    } else {
        assert(c == 307, "expected 307")
    }
    io.println("intersection4_ok:{c}")
    return 0
}
"""
    res_win, c_win = _emit_c(
        tmp_path, "inter4_win.vl", code, extra_args=["--target=x86_64-pc-windows-msvc"]
    )
    assert res_win.returncode == 0, res_win.stdout + res_win.stderr
    assert "+ 100" in c_win
    assert "+ 200" not in c_win

    res_lin, c_lin = _emit_c(
        tmp_path, "inter4_lin.vl", code, extra_args=["--target=x86_64-unknown-linux-gnu"]
    )
    assert res_lin.returncode == 0, res_lin.stdout + res_lin.stderr
    assert "+ 200" in c_lin
    assert "+ 100" not in c_lin

    res_run = _run_velo(tmp_path, "inter4_run.vl", code)
    assert res_run.returncode == 0, res_run.stdout + res_run.stderr
    assert "intersection4_ok:" in res_run.stdout


def test_intersection_5_const_generics_simd_tuples_on_match(tmp_path):
    """Const generics + SIMD vectors (f32x4) + tuple returns + on pattern matching."""
    code = """use sys.io

data SimdBatch[T, const N: usize] {
    lanes: [N]T
    count: usize
}

act batch_cap[T, const N: usize](b: @SimdBatch[T, N]) -> usize {
    return N
}

act eval_batch(b: @SimdBatch[f32x4, 2], mode: i32) -> (f32x4, i32) {
    let a = b.lanes[0]
    let c = b.lanes[1]
    on mode {
        0 => return (a + c, 10)
        1 => return (a * c, 20)
        else => return (f32x4_splat(0.0), 0)
    }
}

act main() -> i32 {
    let v0 = f32x4(1.0, 2.0, 3.0, 4.0)
    let v1 = f32x4(2.0, 2.0, 2.0, 2.0)
    let batch = SimdBatch[f32x4, 2] { lanes: [v0, v1], count: 2 }
    assert(batch_cap[f32x4, 2](@batch) == 2, "expected cap 2")
    let (sum_v, tag0) = eval_batch(@batch, 0)
    let (mul_v, tag1) = eval_batch(@batch, 1)
    assert(tag0 == 10, "expected tag 10")
    assert(tag1 == 20, "expected tag 20")
    let p_sum = (@sum_v) as @f32
    let p_mul = (@mul_v) as @f32
    assert(p_sum[0] == 3.0, "expected 3.0")
    assert(p_mul[3] == 8.0, "expected 8.0")
    io.println("intersection5_ok:{tag0}:{tag1}")
    return 0
}
"""
    res = _run_velo(tmp_path, "inter5.vl", code)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "intersection5_ok:10:20" in res.stdout


def test_t72_defer_or_return_and_immutable_capture_field_rejected(tmp_path):
    """T7.2: Reject `or return` inside `defer` and field mutation on immutable captured `let` struct."""
    defer_or_ret = """act may_fail() -> i32 or string {
    fail "boom"
}

act bad_defer() -> i32 or string {
    defer {
        let _ = may_fail() or return
    }
    return 1
}

act main() -> i32 { return 0 }
"""
    res_def, _ = _emit_c(tmp_path, "t72_defer_or_ret.vl", defer_or_ret)
    assert res_def.returncode != 0, "or return inside defer must be rejected"
    assert "VELO-E0044" in (res_def.stdout + res_def.stderr)

    imm_field_cap = """data Box { val: i32 }

act run_cb(f: dyn act() -> void) {
    f()
}

act main() -> i32 {
    let b = Box { val: 1 }
    run_cb(act() {
        b.val = 2
    })
    return 0
}
"""
    res_cap, _ = _emit_c(tmp_path, "t72_imm_cap_field.vl", imm_field_cap)
    assert res_cap.returncode != 0, "mutating field of immutable captured let struct must be rejected"
    assert "VELO-E0026" in (res_cap.stdout + res_cap.stderr)

