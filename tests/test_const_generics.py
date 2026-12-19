"""
Const generic parameters test suite (Phase 96 / Task 96.2).

Verifies:
- `data RingBuf[T, const N: usize]` with `[N]T` fixed-size array fields
- Multiple instantiations of the same const-generic struct (`[i32, 4]` and `[i32, 8]`)
- Const-generic functions (`act cap_of[T, const N: usize](...) -> usize`) using `N` as an expression
- Multi-parameter const generics (`data Matrix[T, const R: usize, const C: usize]`)
- Compile-time error when a non-integer is passed for a `const` generic parameter
"""

import subprocess
from pathlib import Path

from conftest import require_velo_exe


def _run_velo(tmp_path: Path, src: str):
    velo = require_velo_exe()
    vl = tmp_path / "prog.vl"
    vl.write_text(src, encoding="utf-8")
    return subprocess.run(
        [str(velo), "run", str(vl)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _emit_c(tmp_path: Path, src: str):
    velo = require_velo_exe()
    vl = tmp_path / "prog.vl"
    out_c = tmp_path / "prog.c"
    vl.write_text(src, encoding="utf-8")
    res = subprocess.run(
        [str(velo), "emit-c", str(vl), "-o", str(out_c)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    c_text = out_c.read_text(encoding="utf-8") if out_c.exists() else ""
    return res, c_text


def test_const_generic_fixed_buffer_struct(tmp_path):
    src = """
use std.io

data FixedBuf[T, const N: usize] {
    items: [N]T
    count: usize
}

act buf_cap[T, const N: usize](b: @FixedBuf[T, N]) -> usize {
    return N
}

act main() -> i32 {
    mut small: FixedBuf[i32, 4]
    small.items[0] = 10
    small.items[3] = 40
    small.count = 4

    mut big: FixedBuf[i32, 8]
    big.items[7] = 88
    big.count = 8

    let c1 = buf_cap[i32, 4](@small)
    let c2 = buf_cap[i32, 8](@big)
    io.println("caps={c1},{c2} vals={small.items[0]},{small.items[3]},{big.items[7]}")
    return 0
}
"""
    res = _run_velo(tmp_path, src)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "caps=4,8 vals=10,40,88" in res.stdout


def test_const_generic_expression_folding_in_function(tmp_path):
    src = """
use std.io

act scaled_size[const N: i32](factor: i32) -> i32 {
    let doubled: i32 = N * 2
    return doubled + factor
}

act main() -> i32 {
    let a = scaled_size[16](3)
    let b = scaled_size[5](1)
    io.println("res={a},{b}")
    return 0
}
"""
    res = _run_velo(tmp_path, src)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "res=35,11" in res.stdout


def test_const_generic_three_params_matrix(tmp_path):
    src = """
use std.io

data Grid[T, const R: usize, const C: usize] {
    rows: [R]T
    cols: [C]T
}

act grid_total[T, const R: usize, const C: usize](g: @Grid[T, R, C]) -> usize {
    return R * C
}

act main() -> i32 {
    mut g: Grid[i32, 3, 5]
    g.rows[2] = 7
    g.cols[4] = 9
    let total = grid_total[i32, 3, 5](@g)
    io.println("total={total} r={g.rows[2]} c={g.cols[4]}")
    return 0
}
"""
    res = _run_velo(tmp_path, src)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "total=15 r=7 c=9" in res.stdout


def test_const_generic_rejects_non_integer_argument(tmp_path):
    src = """
data FixedBuf[T, const N: usize] {
    items: [N]T
}

act main() -> i32 {
    let b: FixedBuf[i32, string]
    return 0
}
"""
    res, _ = _emit_c(tmp_path, src)
    assert res.returncode != 0
    assert "Const generic argument" in (res.stdout + res.stderr)
