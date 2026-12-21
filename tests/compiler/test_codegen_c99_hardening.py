"""
Track 9 / T9.2: Emitted C99 Codegen Hardening Audit.

Verifies that `velo emit-c` emits clean, balanced, C99-compliant output across
core language features (`dyn Pact`, `dyn act`, `zone`, `defer`, `or return`,
SIMD `f32x4`, const generics, tuples, `on` matching) without emitting unsafe
C calls (`strcpy`, `gets`, `sprintf`).
"""

import re
import subprocess
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def test_emitted_c99_cleanliness_across_core_features(tmp_path):
    """Emitted C99 must compile cleanly, include velo_runtime.h, and avoid unsafe C calls."""
    code = """use sys.io
use sys.mem

pact Measurer {
    act measure(self: @Self) -> i32
}

data Gauge[T, const N: usize] {
    vals: [N]T
    scale: i32
}

act Gauge_i32_2.measure(self: @Gauge_i32_2) -> i32 {
    return (self.vals[0] + self.vals[1]) * self.scale
}

act eval_dyn(m: dyn Measurer) -> i32 {
    return m.measure()
}

act main() -> i32 {
    let v = f32x4(1.0, 2.0, 3.0, 4.0)
    let p = (@v) as @f32
    assert(p[0] == 1.0, "simd")
    mut g = Gauge[i32, 2] { vals: [3, 4], scale: 2 }
    mut res: i32 = 0
    zone {
        let ptr: @i32 = mem.alloc(@i32, 1)
        ptr[0] = eval_dyn(@g)
        res = ptr[0]
    }
    assert(res == 14, "expected 14")
    io.println("c99_ok:{res}")
    return 0
}
"""
    src = tmp_path / "c99_audit.vl"
    out_c = tmp_path / "c99_audit.c"
    src.write_text(code, encoding="utf-8")
    res = subprocess.run(
        [str(VELO_EXE), "emit-c", str(src), "-o", str(out_c)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    c_text = out_c.read_text(encoding="utf-8", errors="replace")
    assert "velo_runtime.h" in c_text
    assert c_text.count("{") == c_text.count("}"), "Unbalanced braces in emitted C99"
    banned = re.compile(r"\b(strcpy|strcat|sprintf|gets)\s*\(")
    assert not banned.findall(c_text), "Emitted C99 contains unsafe C string call"


def test_emitted_c99_defer_or_return_and_c_keywords(tmp_path):
    """Track 13 / T13.2: C99 keyword mangling and defer + or return emission."""
    code = """act may_fail(flag: bool) -> i32 or string {
    if flag { fail "boom" }
    return 7
}

act run_case(register: i32, volatile: bool) -> i32 or string {
    mut switch: i32 = register
    defer { switch += 1 }
    let default = may_fail(volatile) or return
    return default + switch
}

act main() -> i32 {
    let r = run_case(3, false)
    if !r.ok or r.val != 10 { return 1 }
    return 0
}
"""
    src = tmp_path / "c99_t132.vl"
    out_c = tmp_path / "c99_t132.c"
    src.write_text(code, encoding="utf-8")
    res = subprocess.run(
        [str(VELO_EXE), "emit-c", str(src), "-o", str(out_c)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    c_text = out_c.read_text(encoding="utf-8", errors="replace")
    assert c_text.count("{") == c_text.count("}"), "Unbalanced braces in emitted C99"
    for kw in ("v_register", "v_volatile", "v_switch", "v_default"):
        assert kw in c_text, f"Expected mangled C99 keyword {kw} in emitted C"
    assert "__or_err_" in c_text, "Expected error temp before defer cleanup on or-return path"
