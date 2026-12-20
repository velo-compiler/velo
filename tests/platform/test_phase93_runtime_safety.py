"""Phase 93 (Tasks 93.1-93.9) runtime UB, alignment, and concurrency safety tests."""

import os
import subprocess
from pathlib import Path

from conftest import cc_dir, velo_exe

REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
VELO_EXE = str(velo_exe())


def _env() -> dict:
    env = os.environ.copy()
    cdir = cc_dir()
    if cdir and cdir not in env.get("PATH", ""):
        env["PATH"] = cdir + os.pathsep + env.get("PATH", "")
    return env


def _run_velo(args: list[str], cwd: Path | None = None, timeout: int = 45):
    return subprocess.run(
        [VELO_EXE, *args],
        cwd=str(cwd or REPO_ROOT),
        env=_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def test_phase93_1_zone_16_byte_alignment(tmp_path):
    """93.1: zone allocations in hosted runtime and buffer-backed freestanding zone are 16-byte aligned."""
    src = tmp_path / "align16.vl"
    src.write_text(
        "act main() {\n"
        "    let p1 = mem.alloc(@u8, 1)\n"
        "    let p2 = mem.alloc(@u8, 7)\n"
        "    let p3 = mem.alloc(@u8, 3)\n"
        "    assert(((p1 as usize) % 16) == 0, \"p1 not 16-byte aligned\")\n"
        "    assert(((p2 as usize) % 16) == 0, \"p2 not 16-byte aligned\")\n"
        "    assert(((p3 as usize) % 16) == 0, \"p3 not 16-byte aligned\")\n"
        "}\n",
        encoding="utf-8",
    )
    r = _run_velo(["run", str(src)])
    assert r.returncode == 0, r.stdout + r.stderr

    # Freestanding velo_zone_enter_buffer alignment check via direct C compile
    c_test = tmp_path / "fs_align.c"
    c_exe = tmp_path / ("fs_align.exe" if os.name == "nt" else "fs_align")
    c_test.write_text(
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        '#include "velo_freestanding.h"\n'
        'int main(void) {\n'
        '    uint8_t raw[256];\n'
        '    VeloZoneArena a;\n'
        '    velo_zone_enter_buffer(&a, raw + 3, 250);\n'
        '    if (((uintptr_t)a.base & 15u) != 0) return 1;\n'
        '    void* p1 = velo_mem_alloc(1, 1);\n'
        '    void* p2 = velo_mem_alloc(1, 5);\n'
        '    if (((uintptr_t)p1 & 15u) != 0) return 2;\n'
        '    if (((uintptr_t)p2 & 15u) != 0) return 3;\n'
        '    return 0;\n'
        '}\n',
        encoding="utf-8",
    )
    cc = subprocess.run(
        ["gcc", "-O2", "-std=c99", f"-I{REPO_ROOT / 'runtime'}", str(c_test), "-o", str(c_exe)],
        env=_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert cc.returncode == 0, cc.stdout + cc.stderr
    run_fs = subprocess.run([str(c_exe)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert run_fs.returncode == 0, f"freestanding alignment test failed with code {run_fs.returncode}"


def test_phase93_2_thread_and_mutex_tombstone_safety(tmp_path):
    """93.2: concurrent thread join and mutex destroy use synchronized bounded tombstone rings."""
    src = tmp_path / "tombstones.vl"
    src.write_text(
        "act worker() -> i32 {\n"
        "    mut i: i32 = 0\n"
        "    loop i < 25 {\n"
        "        let m = thread.mutex()\n"
        "        thread.acquire(m)\n"
        "        thread.release(m)\n"
        "        thread.free(m)\n"
        "        i += 1\n"
        "    }\n"
        "    return 7\n"
        "}\n"
        "act main() {\n"
        "    let t1 = thread.spawn(worker)\n"
        "    let t2 = thread.spawn(worker)\n"
        "    let t3 = thread.spawn(worker)\n"
        "    let t4 = thread.spawn(worker)\n"
        "    assert(thread.join(t1) == 7)\n"
        "    assert(thread.join(t2) == 7)\n"
        "    assert(thread.join(t3) == 7)\n"
        "    assert(thread.join(t4) == 7)\n"
        "}\n",
        encoding="utf-8",
    )
    r = _run_velo(["run", str(src)])
    assert r.returncode == 0, r.stdout + r.stderr


def test_phase93_3_and_4_shelf_remove_no_heap_leak_and_u64_join(tmp_path):
    """93.3 & 93.4: heap shelf remove does not leak heap memory; u64 shelf join formats unsigned."""
    src = tmp_path / "shelf_join_remove.vl"
    src.write_text(
        "act main() {\n"
        "    mut hs: heap shelf[i32] = heap shelf[1, 2, 3, 4]\n"
        "    let before = mem.heap_used()\n"
        "    mut i: i32 = 0\n"
        "    loop i < 50 {\n"
        "        zone {\n"
        "            let v = hs.remove_at(0)\n"
        "            hs.put(v)\n"
        "        }\n"
        "        i += 1\n"
        "    }\n"
        "    let after = mem.heap_used()\n"
        "    assert(after == before, \"heap shelf remove leaked heap memory\")\n"
        "    let big: u64 = 18446744073709551615u64\n"
        "    let us: shelf[u64] = shelf[big, 42u64]\n"
        "    let joined = us.join(\",\")\n"
        "    assert(joined == \"18446744073709551615,42\", \"u64 join formatted as signed\")\n"
        "}\n",
        encoding="utf-8",
    )
    r = _run_velo(["run", str(src)])
    assert r.returncode == 0, r.stdout + r.stderr


def test_phase93_6_velo_dyn_mixed_compare_and_div_safety(tmp_path):
    """93.6: VeloDyn mixed I64/U64 compare, INT64_MIN/-1 safety, and div-by-zero fatal."""
    ok_src = tmp_path / "dyn_ok.vl"
    ok_src.write_text(
        "act main() {\n"
        "    let big: u64 = 18446744073709551615u64\n"
        "    let neg: i64 = -1i64\n"
        "    mut xs: shelf[dyn] = shelf[]\n"
        "    xs.put(neg)\n"
        "    xs.put(big)\n"
        "    assert(xs[0] < xs[1], \"-1 must be less than UINT64_MAX\")\n"
        "    assert(xs[1] > xs[0], \"UINT64_MAX must be greater than -1\")\n"
        "    assert(xs[0] != xs[1], \"-1 must not equal UINT64_MAX\")\n"
        "}\n",
        encoding="utf-8",
    )
    r_ok = _run_velo(["run", str(ok_src)])
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr

    div0_src = tmp_path / "dyn_div0.vl"
    div0_src.write_text(
        "act main() {\n"
        "    mut xs: shelf[dyn] = shelf[]\n"
        "    xs.put(10)\n"
        "    xs.put(0)\n"
        "    let z = xs[0] / xs[1]\n"
        "    let _ = z\n"
        "}\n",
        encoding="utf-8",
    )
    r_div0 = _run_velo(["run", str(div0_src)])
    assert r_div0.returncode != 0
    assert "division by zero" in (r_div0.stdout + r_div0.stderr)


def test_phase93_8_all_opt_unwrap_helpers(tmp_path):
    """93.8: hosted runtime provides velo_opt_unwrap_* for all primitive optional widths."""
    src = tmp_path / "opt_unwraps.vl"
    src.write_text(
        "act main() {\n"
        "    let a: ?i8 = 1i8\n"
        "    let b: ?i16 = 2i16\n"
        "    let c: ?u8 = 3u8\n"
        "    let d: ?u16 = 4u16\n"
        "    let e: ?u32 = 5u32\n"
        "    let f: ?f32 = 6.5f32\n"
        "    let g: ?usize = 7usize\n"
        "    let h: ?isize = -8isize\n"
        "    assert(a! == 1i8)\n"
        "    assert(b! == 2i16)\n"
        "    assert(c! == 3u8)\n"
        "    assert(d! == 4u16)\n"
        "    assert(e! == 5u32)\n"
        "    assert(f! > 6.0f32)\n"
        "    assert(g! == 7usize)\n"
        "    assert(h! == -8isize)\n"
        "}\n",
        encoding="utf-8",
    )
    r = _run_velo(["run", str(src)])
    assert r.returncode == 0, r.stdout + r.stderr


def test_phase93_5_and_9_c_runtime_guards(tmp_path):
    """93.5, 93.6, 93.9: fmod accuracy, INT64_MIN/-1 guard, capture fd close, and buffer size constant."""
    c_test = tmp_path / "rt_guards.c"
    c_exe = tmp_path / ("rt_guards.exe" if os.name == "nt" else "rt_guards")
    cap_file = (tmp_path / "cap.txt").as_posix()
    c_test.write_text(
        '#include "velo_runtime.h"\n'
        '#include <math.h>\n'
        '#include <limits.h>\n'
        'int main(void) {\n'
        '    if (VELO_ZONE_BUFFER_SIZE != (64 * 1024 * 1024)) return 1;\n'
        '    double fm = velo_dyn_fmod(1e20, 3.0);\n'
        '    if (fabs(fm - fmod(1e20, 3.0)) > 1e-9) return 2;\n'
        '    VeloDyn mn = { .tag = VELO_DYN_I64, .as = { .i64 = INT64_MIN } };\n'
        '    VeloDyn m1 = { .tag = VELO_DYN_I64, .as = { .i64 = -1 } };\n'
        '    VeloDyn q = velo_dyn_arith(\'/\', mn, m1);\n'
        '    VeloDyn r = velo_dyn_arith(\'%\', mn, m1);\n'
        '    if (q.as.i64 != INT64_MIN || r.as.i64 != 0) return 3;\n'
        f'    for (int i = 0; i < 64; ++i) {{\n'
        f'        if (velo_capture_begin("{cap_file}") != 0) return 4;\n'
        '        if (velo_capture_end() != 0) return 5;\n'
        '    }\n'
        '    return 0;\n'
        '}\n',
        encoding="utf-8",
    )
    cc = subprocess.run(
        ["gcc", "-O2", "-std=c99", f"-I{REPO_ROOT / 'runtime'}", str(c_test), "-o", str(c_exe), "-lm"],
        env=_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert cc.returncode == 0, cc.stdout + cc.stderr
    run_c = subprocess.run([str(c_exe)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert run_c.returncode == 0, f"runtime C guards test failed with code {run_c.returncode}"
