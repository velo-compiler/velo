"""
Phase 97 / Task 97.1: Type-Safe Dynamic Pact Fat Pointers (`dyn Pact`) and `act Type.method`.

Tests:
- `dyn Pact` fat-pointer parameter, variable, assignment, struct field, and return types
- Namespaced struct methods `act Type.method(self: @Type, ...)` allowing multiple structs
  to implement the same pact without C symbol collisions
- Implicit `@Concrete -> dyn Pact` coercion and explicit `@Concrete as dyn Pact` cast
- Zero-allocation static vtables and C99-compliant thunks (both `@Self` and `Self` receivers)
- Compile-time rejection when a concrete type fails to satisfy a pact, a non-pointer value is
  coerced, or an unknown method is called on a `dyn Pact`
"""

import subprocess
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def run_velo_source(tmp_path, code: str):
    src_file = tmp_path / "test_dyn_pact.vl"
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
    src_file = tmp_path / "test_dyn_pact.vl"
    src_file.write_text(code, encoding="utf-8")
    bin_file = tmp_path / "test_dyn_pact.exe"
    return subprocess.run(
        [str(VELO_EXE), "build", str(src_file), "-o", str(bin_file)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_dyn_pact_polymorphic_dispatch_and_type_methods(tmp_path):
    code = """
pact Writer {
    act write(self: @Self, text: string) -> i32
}

data ByteCounter {
    total: i32
}

act ByteCounter.write(self: @ByteCounter, text: string) -> i32 {
    self.total = self.total + (str.len(text) as i32)
    return self.total
}

data CallCounter {
    calls: i32
}

act CallCounter.write(self: @CallCounter, text: string) -> i32 {
    self.calls = self.calls + 1
    return self.calls
}

act log_twice(out: dyn Writer, msg: string) -> i32 {
    let a = out.write(msg)
    let b = out.write(msg)
    return a + b
}

act main() -> i32 {
    mut bc = ByteCounter { total: 0 }
    mut cc = CallCounter { calls: 0 }

    let r1 = log_twice(@bc, "hello")
    let r2 = log_twice(@cc as dyn Writer, "hi")
    let direct = bc.write("!")

    assert(r1 == 15, "ByteCounter dyn dispatch failed")
    assert(r2 == 3, "CallCounter dyn dispatch failed")
    assert(direct == 11, "Direct Type.method call failed")
    assert(bc.total == 11, "ByteCounter state not mutated through dyn Writer")
    assert(cc.calls == 2, "CallCounter state not mutated through dyn Writer")
    io.println("dyn_ok:{r1}:{r2}:{direct}")
    return 0
}
"""
    res = run_velo_source(tmp_path, code)
    assert res.returncode == 0, f"Error: {res.stderr}\n{res.stdout}"
    assert "dyn_ok:15:3:11" in res.stdout


def test_dyn_pact_var_reassign_struct_field_and_return(tmp_path):
    code = """
pact Scorer {
    act score(self: @Self, bonus: i32) -> i32
}

data Linear {
    base: i32
}

act Linear.score(self: @Linear, bonus: i32) -> i32 {
    return self.base + bonus
}

data Double {
    base: i32
}

act Double.score(self: @Double, bonus: i32) -> i32 {
    return (self.base + bonus) * 2
}

data Holder {
    s: dyn Scorer
}

act pick_scorer(use_double: bool, a: @Linear, b: @Double) -> dyn Scorer {
    if use_double {
        return b
    }
    return a
}

act main() -> i32 {
    mut lin = Linear { base: 10 }
    mut dbl = Double { base: 10 }

    mut cur: dyn Scorer = @lin
    let s1 = cur.score(5)
    cur = @dbl
    let s2 = cur.score(5)

    let h = Holder { s: @dbl as dyn Scorer }
    let s3 = h.s.score(2)

    let chosen = pick_scorer(true, @lin, @dbl)
    let s4 = chosen.score(3)
    let chosen2 = pick_scorer(false, @lin, @dbl)
    let s5 = chosen2.score(3)

    assert(s1 == 15, "var initial dyn dispatch failed")
    assert(s2 == 30, "var reassigned dyn dispatch failed")
    assert(s3 == 24, "struct field dyn dispatch failed")
    assert(s4 == 26, "returned dyn (true) dispatch failed")
    assert(s5 == 13, "returned dyn (false) dispatch failed")
    io.println("all:{s1}:{s2}:{s3}:{s4}:{s5}")
    return 0
}
"""
    res = run_velo_source(tmp_path, code)
    assert res.returncode == 0, f"Error: {res.stderr}\n{res.stdout}"
    assert "all:15:30:24:26:13" in res.stdout


def test_dyn_pact_multi_method_void_and_value_self(tmp_path):
    code = """
pact Counter {
    act bump(self: @Self, n: i32) -> void
    act value(self: Self) -> i32
}

data Stepper {
    v: i32
}

act Stepper.bump(self: @Stepper, n: i32) {
    self.v = self.v + n
}

act Stepper.value(self: Stepper) -> i32 {
    return self.v
}

act run_steps(c: dyn Counter) -> i32 {
    c.bump(4)
    c.bump(6)
    return c.value()
}

act main() -> i32 {
    mut st = Stepper { v: 1 }
    let out = run_steps(@st)
    assert(out == 11, "multi-method void/value self failed")
    io.println("val={out}")
    return 0
}
"""
    res = run_velo_source(tmp_path, code)
    assert res.returncode == 0, f"Error: {res.stderr}\n{res.stdout}"
    assert "val=11" in res.stdout


def test_dyn_pact_rejects_missing_method_and_bad_coercion(tmp_path):
    missing_code = """
pact Writer {
    act write(self: @Self, text: string) -> i32
}

data Broken {
    x: i32
}

act use_writer(w: dyn Writer) -> i32 {
    return w.write("hi")
}

act main() -> i32 {
    mut b = Broken { x: 1 }
    return use_writer(@b)
}
"""
    res1 = build_velo_source(tmp_path, missing_code)
    assert res1.returncode != 0, "Expected compile error for missing pact method"
    out1 = res1.stdout + res1.stderr
    assert "Type 'Broken' does not satisfy pact 'Writer': missing method 'write'" in out1

    bad_method_code = """
pact Writer {
    act write(self: @Self, text: string) -> i32
}

act use_writer(w: dyn Writer) -> i32 {
    return w.flush()
}

act main() -> i32 {
    return 0
}
"""
    res2 = build_velo_source(tmp_path, bad_method_code)
    assert res2.returncode != 0, "Expected compile error for unknown method on dyn Pact"
    out2 = res2.stdout + res2.stderr
    assert "Pact 'Writer' has no method 'flush'" in out2

    non_ptr_code = """
pact Writer {
    act write(self: @Self, text: string) -> i32
}

data Good {
    n: i32
}

act Good.write(self: @Good, text: string) -> i32 {
    return self.n
}

act use_writer(w: dyn Writer) -> i32 {
    return w.write("hi")
}

act main() -> i32 {
    mut g = Good { n: 5 }
    return use_writer(g)
}
"""
    res3 = build_velo_source(tmp_path, non_ptr_code)
    assert res3.returncode != 0, "Expected compile error for non-pointer coercion to dyn Pact"
    out3 = res3.stdout + res3.stderr
    assert "expected a pointer '@T'" in out3
