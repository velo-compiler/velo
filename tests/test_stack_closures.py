"""
Phase 97 / Task 97.2: Non-Escaping Stack Closures (`dyn act(...) -> Ret`).

Tests:
- Capturing outer `let` and `mut` local variables in fat-arrow (`=>`) and block (`{ ... }`) lambdas
- Mutating captured `mut` locals through stack-allocated capture environments (zero heap alloc)
- Passing capturing closures and non-capturing functions/lambdas to `dyn act(...)` parameters
- Higher-order collection helpers (`count_if`, `for_each`) with capturing predicates/accumulators
- Compile-time escape rejection (`[VELO-E0045]` for return / struct field / global),
  capturing-to-plain-fn-ptr rejection (`[VELO-E0046]`), and immutable capture mutation (`[VELO-E0026]`)
"""

import subprocess
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def run_velo_source(tmp_path, code: str):
    src_file = tmp_path / "test_stack_closures.vl"
    src_file.write_text(code, encoding="utf-8")
    return subprocess.run(
        [str(VELO_EXE), "run", str(src_file)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def build_velo_source(tmp_path, code: str):
    src_file = tmp_path / "test_stack_closures.vl"
    src_file.write_text(code, encoding="utf-8")
    bin_file = tmp_path / "test_stack_closures.exe"
    return subprocess.run(
        [str(VELO_EXE), "build", str(src_file), "-o", str(bin_file)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_capturing_closure_local_and_higher_order(tmp_path):
    code = """
act apply(x: i32, f: dyn act(i32) -> i32) -> i32 {
    return f(x)
}

act run_twice(v: i32, f: dyn act(i32) -> void) {
    f(v)
    f(v)
}

act main() -> i32 {
    let factor = 3
    mut offset = 2
    let scaled = act(x: i32) => x * factor + offset
    let r1 = scaled(4)
    offset = 10
    let r2 = scaled(4)
    let r3 = apply(5, act(n: i32) => n + factor)

    mut total = 0
    let acc = act(delta: i32) {
        total = total + delta
    }
    run_twice(7, acc)

    assert(r1 == 14, "initial capture failed")
    assert(r2 == 22, "live capture update failed")
    assert(r3 == 8, "inline capturing callback failed")
    assert(total == 14, "mutable capture update failed")
    io.println("closure_ok:{r1}:{r2}:{r3}:{total}")
    return 0
}
"""
    res = run_velo_source(tmp_path, code)
    assert res.returncode == 0, f"Error: {res.stderr}\n{res.stdout}"
    assert "closure_ok:14:22:8:14" in res.stdout


def test_non_capturing_coerces_to_dyn_act(tmp_path):
    code = """
act triple(n: i32) -> i32 {
    return n * 3
}

act apply(x: i32, f: dyn act(i32) -> i32) -> i32 {
    return f(x)
}

act main() -> i32 {
    let bonus = 5
    let r1 = apply(4, triple)
    let r2 = apply(4, act(n: i32) => n * 2)

    mut f: dyn act(i32) -> i32 = triple
    let r3 = f(2)
    f = act(n: i32) => n + bonus
    let r4 = f(2)

    assert(r1 == 12, "named fn -> dyn act failed")
    assert(r2 == 8, "non-capturing lambda -> dyn act failed")
    assert(r3 == 6, "closure var initial named fn failed")
    assert(r4 == 7, "closure var reassigned capturing lambda failed")
    io.println("coerce_ok:{r1}:{r2}:{r3}:{r4}")
    return 0
}
"""
    res = run_velo_source(tmp_path, code)
    assert res.returncode == 0, f"Error: {res.stderr}\n{res.stdout}"
    assert "coerce_ok:12:8:6:7" in res.stdout


def test_higher_order_collection_fold_and_count(tmp_path):
    code = """
act count_if(items: shelf[i32], pred: dyn act(i32) -> bool) -> i32 {
    mut count = 0
    loop v of items {
        if pred(v) {
            count = count + 1
        }
    }
    return count
}

act for_each(items: shelf[i32], cb: dyn act(i32) -> void) {
    loop v of items {
        cb(v)
    }
}

act main() -> i32 {
    let nums: shelf[i32] = shelf[3, 12, 7, 19, 25, 4]
    let threshold = 10
    let big = count_if(nums, act(x: i32) => x > threshold)

    mut sum_big = 0
    for_each(nums, act(x: i32) {
        if x > threshold {
            sum_big = sum_big + x
        }
    })

    assert(big == 3, "count_if failed")
    assert(sum_big == 56, "for_each accumulator failed")
    io.println("coll_ok:{big}:{sum_big}")
    return 0
}
"""
    res = run_velo_source(tmp_path, code)
    assert res.returncode == 0, f"Error: {res.stderr}\n{res.stdout}"
    assert "coll_ok:3:56" in res.stdout


def test_closure_escape_and_safety_rejections(tmp_path):
    ret_escape = """
act make_adder(k: i32) -> dyn act(i32) -> i32 {
    return act(x: i32) => x + k
}
act main() -> i32 { return 0 }
"""
    res1 = build_velo_source(tmp_path, ret_escape)
    assert res1.returncode != 0, "Expected compile error when returning dyn act"
    assert "VELO-E0045" in (res1.stdout + res1.stderr)

    struct_escape = """
data BadBox {
    cb: dyn act(i32) -> i32
}
act main() -> i32 { return 0 }
"""
    res2 = build_velo_source(tmp_path, struct_escape)
    assert res2.returncode != 0, "Expected compile error when storing dyn act in struct"
    assert "VELO-E0045" in (res2.stdout + res2.stderr)

    plain_fn_mismatch = """
act take_plain(f: act(i32) -> i32) -> i32 { return f(1) }
act main() -> i32 {
    let k = 5
    return take_plain(act(x: i32) => x + k)
}
"""
    res3 = build_velo_source(tmp_path, plain_fn_mismatch)
    assert res3.returncode != 0, "Expected compile error passing capturing closure to plain act"
    assert "VELO-E0046" in (res3.stdout + res3.stderr)

    immut_capture = """
act main() -> i32 {
    let x = 10
    let bad = act(v: i32) { x = x + v }
    bad(1)
    return 0
}
"""
    res4 = build_velo_source(tmp_path, immut_capture)
    assert res4.returncode != 0, "Expected compile error mutating immutable captured var"
    assert "VELO-E0026" in (res4.stdout + res4.stderr)
