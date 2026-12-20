"""Tests for Task 86.2: `runtime/velo_freestanding.h` bare-metal C99 header.

Verifies:
- Byte-for-byte sync between `runtime/velo_freestanding.h` and `velo/runtime/velo_freestanding.h`
- Strictly freestanding C99 includes (<stdint.h>, <stddef.h>, <stdbool.h> only)
- Zero hosted libc calls (malloc/free/printf/fprintf/exit/memcpy/strlen/strcmp)
- Clean compilation under `-std=c99 -ffreestanding -nostdlib -fno-builtin -Wall -Wextra -Werror`
- Direct freestanding C compilation of `velo emit-c --freestanding` kernel code
- Functional behavior of checked arithmetic, mixed comparisons, division guard,
  bounds checks, slices, freestanding byte/string primitives, optional unwrap,
  and overrideable `velo_kernel_panic` hook (weak linkage + macro override)
"""
import os
import re
import shutil
import subprocess
from pathlib import Path
import pytest
from conftest import cc_env, is_windows, velo_exe

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
RUNTIME_HEADER = REPO_ROOT / "runtime" / "velo_freestanding.h"
LEGACY_HEADER = REPO_ROOT / "velo" / "runtime" / "velo_freestanding.h"
VELO_EXE = velo_exe()


def _find_cc():
    env = cc_env()
    for tool in ("gcc", "clang", "cc"):
        found = shutil.which(tool, path=env.get("PATH"))
        if found:
            cc_dir = str(Path(found).parent)
            parts = env.get("PATH", "").split(os.pathsep) if env.get("PATH") else []
            env["PATH"] = cc_dir + os.pathsep + os.pathsep.join(p for p in parts if p != cc_dir)
            return found, env
    pytest.skip("No gcc/clang C compiler found in PATH")


def _run_cmd(cmd: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def test_freestanding_header_copies_are_identical():
    assert RUNTIME_HEADER.is_file(), f"Missing {RUNTIME_HEADER}"
    assert LEGACY_HEADER.is_file(), f"Missing {LEGACY_HEADER}"
    assert RUNTIME_HEADER.read_bytes() == LEGACY_HEADER.read_bytes(), (
        "runtime/velo_freestanding.h and velo/runtime/velo_freestanding.h diverged"
    )


def test_freestanding_header_includes_only_freestanding_c99_headers():
    text = RUNTIME_HEADER.read_text(encoding="utf-8")
    includes = re.findall(r"^\s*#\s*include\s*[<\"]([^>\"]+)[>\"]", text, flags=re.MULTILINE)
    assert includes == ["stdint.h", "stddef.h", "stdbool.h"], f"Unexpected includes: {includes}"

    stripped = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    stripped = re.sub(r"//.*", "", stripped)
    non_macro_lines = "\n".join(
        line for line in stripped.splitlines() if not re.match(r"^\s*#\s*define\s+(strcmp|strlen|memcpy|memmove|memset)\b", line)
    )
    forbidden = [
        r"\bmalloc\s*\(",
        r"\bfree\s*\(",
        r"\brealloc\s*\(",
        r"\bcalloc\s*\(",
        r"\bprintf\s*\(",
        r"\bfprintf\s*\(",
        r"\bexit\s*\(",
        r"\babort\s*\(",
        r"\bmemcpy\s*\(",
        r"\bmemmove\s*\(",
        r"\bmemset\s*\(",
        r"\bstrlen\s*\(",
        r"\bstrcmp\s*\(",
    ]
    for pat in forbidden:
        assert not re.search(pat, non_macro_lines), f"Hosted symbol matched pattern {pat!r}"


def test_freestanding_header_compiles_cleanly_c99_freestanding_werror(tmp_path):
    cc, env = _find_cc()
    probe = tmp_path / "freestanding_probe.c"
    obj = tmp_path / "freestanding_probe.o"
    probe.write_text(
        """#include "velo_freestanding.h"

i32 kernel_check_surface(void) {
    u8 buf[16];
    velo_byte_set(buf, 0xAA, 16);
    u8 dst[16];
    velo_byte_copy(dst, buf, 16);
    velo_byte_move(dst + 2, dst, 8);

    VeloByteSlice bs = velo_byte_slice_make(dst, 16);
    VeloByteSlice sub = velo_byte_slice_sub(bs, 2, 10);
    u8 b = velo_byte_slice_get(sub, 0);

    u64 sum = 0;
    if (!velo_checked_add_u64((u64)b, 10ULL, &sum)) return -1;

    _Velo_Opt_u32 maybe = { true, (u32)sum };
    u32 unwrapped = velo_opt_unwrap_u32(maybe, "probe.c", 1, 1);

    usize aligned = 0;
    if (!velo_align_up_usize(4097, 4096, &aligned)) return -2;

    return (i32)(unwrapped + (u32)(aligned / 4096));
}
""",
        encoding="utf-8",
    )

    for opt in ("-O0", "-O2"):
        res = _run_cmd(
            [
                cc,
                "-c",
                opt,
                "-std=c99",
                "-ffreestanding",
                "-nostdlib",
                "-fno-builtin",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                str(RUNTIME_HEADER.parent),
                str(probe),
                "-o",
                str(obj),
            ],
            env=env,
        )
        assert res.returncode == 0, f"Freestanding compile ({opt}) failed:\n{res.stderr}"
        assert obj.exists()

    nm = shutil.which("nm", path=env.get("PATH"))
    if nm:
        nm_res = _run_cmd([nm, "-u", str(obj)], env=env)
        assert nm_res.returncode == 0
        for sym in ("printf", "fprintf", "malloc", "free", "exit", "abort", "memcpy", "memset", "strlen"):
            assert sym not in nm_res.stdout, f"Unexpected undefined libc symbol {sym}:\n{nm_res.stdout}"


def test_freestanding_weak_panic_link_override(tmp_path):
    cc, env = _find_cc()
    unit_c = tmp_path / "unit.c"
    override_c = tmp_path / "override.c"
    unit_o = tmp_path / "unit.o"
    override_o = tmp_path / "override.o"
    out_exe = tmp_path / ("weak_test.exe" if is_windows() else "weak_test")

    unit_c.write_text(
        """#include "velo_freestanding.h"

i32 trigger_bounds(size_t idx) {
    return (i32)velo_bounds_check(idx, 4);
}
""",
        encoding="utf-8",
    )
    override_c.write_text(
        """#include <setjmp.h>

extern int trigger_bounds(unsigned long long idx);
static jmp_buf g_jmp;
static const char* g_last_msg = 0;

void velo_kernel_panic(const char* msg) {
    g_last_msg = msg;
    longjmp(g_jmp, 1);
}

int main(void) {
    if (trigger_bounds(2) != 2) return 1;
    if (setjmp(g_jmp) == 0) {
        trigger_bounds(9);
        return 2;
    }
    return g_last_msg != 0 ? 0 : 3;
}
""",
        encoding="utf-8",
    )

    for src, obj in ((unit_c, unit_o), (override_c, override_o)):
        comp = _run_cmd(
            [
                cc,
                "-c",
                "-std=c99",
                "-ffreestanding",
                "-fno-builtin",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                str(RUNTIME_HEADER.parent),
                str(src),
                "-o",
                str(obj),
            ],
            env=env,
        )
        assert comp.returncode == 0, f"Compile {src.name} failed:\n{comp.stderr}"

    link = _run_cmd([cc, str(unit_o), str(override_o), "-o", str(out_exe)], env=env)
    assert link.returncode == 0, f"Weak panic link failed:\n{link.stderr}"
    run = _run_cmd([str(out_exe)], env=env)
    assert run.returncode == 0


def test_freestanding_emit_c_kernel_compiles_with_freestanding_flags_and_werror(tmp_path):
    if not VELO_EXE.exists():
        pytest.skip("bin/velo.exe not built")
    cc, env = _find_cc()

    src = tmp_path / "mini_kernel.vl"
    out_c = tmp_path / "mini_kernel.c"
    out_o = tmp_path / "mini_kernel.o"

    src.write_text(
        """data PageEntry #packed {
    flags: u16
    addr: u64
}

extern act outb(port: u16, val: u8) -> void

act sum_table(denom: i32) -> i32 {
    mut arr: [4]i32 = [10, 20, 30, 40]
    mut total: i32 = 0
    mut i: i32 = 0
    loop i < 4 {
        total += arr[i] / denom
        i += 1
    }
    return total
}

act same_tag(a: string, b: string) -> bool {
    return a == b and a != "panic"
}

act kmain() -> void {
    let e = PageEntry{ flags: 3 as u16, addr: 4096 as u64 }
    assert(e.addr == 4096 as u64, "page addr")
    let res = sum_table(2)
    if res == 50 and same_tag("velo", "velo") {
        outb(1016 as u16, 75 as u8)
    }
}
""",
        encoding="utf-8",
    )

    emit = subprocess.run(
        [str(VELO_EXE), "emit-c", "--freestanding", "--no-line-directives", str(src), "-o", str(out_c)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert emit.returncode == 0, emit.stdout + emit.stderr

    comp = _run_cmd(
        [
            cc,
            "-c",
            "-O2",
            "-std=c99",
            "-ffreestanding",
            "-nostdlib",
            "-fno-builtin",
            "-Werror",
            "-I",
            str(RUNTIME_HEADER.parent),
            str(out_c),
            "-o",
            str(out_o),
        ],
        env=env,
    )
    assert comp.returncode == 0, f"Emitted freestanding kernel failed to compile:\n{comp.stderr}"
    assert out_o.exists()

    nm = shutil.which("nm", path=env.get("PATH"))
    if nm:
        nm_res = _run_cmd([nm, "-u", str(out_o)], env=env)
        assert nm_res.returncode == 0
        for sym in ("strcmp", "strlen", "memcpy", "memset", "printf", "malloc", "exit"):
            assert sym not in nm_res.stdout, f"Unexpected undefined libc symbol {sym}:\n{nm_res.stdout}"


def test_freestanding_header_runtime_edge_cases(tmp_path):
    cc, env = _find_cc()
    harness = tmp_path / "edge_harness.c"
    exe = tmp_path / ("edge_harness.exe" if is_windows() else "edge_harness")

    harness.write_text(
        """#include <setjmp.h>
#define VELO_KERNEL_PANIC_OVERRIDE 1
#include "velo_freestanding.h"

static jmp_buf g_panic_jmp;
static int g_panic_hits = 0;
static const char* g_panic_msg = NULL;

void velo_kernel_panic(const char* msg) {
    g_panic_hits++;
    g_panic_msg = msg;
    longjmp(g_panic_jmp, 1);
}

#define EXPECT_PANIC(stmt) do { \
    int prev = g_panic_hits; \
    if (setjmp(g_panic_jmp) == 0) { \
        stmt; \
        return 100 + __LINE__; \
    } \
    if (g_panic_hits != prev + 1) return 200 + __LINE__; \
} while (0)

int main(void) {
    /* 1. Checked arithmetic edge cases */
    i64 out_i = 0;
    if (!velo_checked_add_i64(INT64_MAX - 5, 5, &out_i) || out_i != INT64_MAX) return 1;
    if (velo_checked_add_i64(INT64_MAX, 1, &out_i)) return 2;
    if (velo_checked_add_i64(INT64_MIN, -1, &out_i)) return 3;
    if (velo_checked_sub_i64(INT64_MIN, 1, &out_i)) return 4;
    if (velo_checked_sub_i64(INT64_MAX, -1, &out_i)) return 5;
    if (!velo_checked_mul_i64(INT64_MIN, 1, &out_i) || out_i != INT64_MIN) return 6;
    if (velo_checked_mul_i64(INT64_MIN, -1, &out_i)) return 7;
    if (!velo_checked_mul_i64(-1, INT64_MIN, &out_i)) { /* overflow expected */ } else return 8;
    if (!velo_checked_mul_i64(-3037000499LL, 3037000499LL, &out_i)) return 9;

    u64 out_u = 0;
    if (velo_checked_add_u64(UINT64_MAX, 1ULL, &out_u)) return 10;
    if (velo_checked_sub_u64(5ULL, 6ULL, &out_u)) return 11;
    if (velo_checked_mul_u64(UINT64_MAX / 2ULL + 1ULL, 2ULL, &out_u)) return 12;

    usize out_sz = 0;
    if (!velo_align_up_usize(4097, 4096, &out_sz) || out_sz != 8192) return 13;
    if (velo_align_up_usize(100, 3, &out_sz)) return 14;
    if (velo_align_up_usize(SIZE_MAX, 16, &out_sz)) return 15;

    /* 2. Mixed signed/unsigned comparison */
    if (!velo_cmp_lt_s_u(-1, 1ULL)) return 16;
    if (velo_cmp_eq_s_u(-1, UINT64_MAX)) return 17;
    if (!velo_cmp_gt_u_s(1ULL, -1)) return 18;

    /* 3. Strings & byte primitives */
    if (velo_str_len("kernel") != 6) return 19;
    if (!velo_str_eq("uart", "uart") || velo_str_neq("uart", "uart")) return 20;
    if (velo_str_eq("uart", "vga") || velo_str_eq("uart", NULL)) return 21;

    u8 mem_buf[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    velo_byte_move(mem_buf + 2, mem_buf, 4);
    if (mem_buf[2] != 1 || mem_buf[3] != 2 || mem_buf[5] != 4) return 22;
    velo_byte_set(mem_buf, 0x5A, 3);
    if (mem_buf[0] != 0x5A || mem_buf[2] != 0x5A || mem_buf[3] != 2) return 23;

    /* 4. Slices & bounds */
    u32 vals[4] = {11, 22, 33, 44};
    VeloSlice s = velo_slice_make(vals, 4, sizeof(u32));
    VeloSlice sub = velo_slice_sub(s, 1, 3);
    const u32* p = (const u32*)velo_slice_get(sub, 1);
    if (*p != 33) return 24;

    /* 5. Panic paths */
    EXPECT_PANIC((void)velo_div_guard(0));
    EXPECT_PANIC((void)velo_arr_idx(-1, 4));
    EXPECT_PANIC((void)velo_arr_idx(4, 4));
    EXPECT_PANIC((void)velo_slice_get(sub, 2));
    EXPECT_PANIC((void)velo_slice_sub(s, 3, 2));
    EXPECT_PANIC(velo_byte_copy(mem_buf + 1, mem_buf, 4));
    EXPECT_PANIC(velo_byte_copy(mem_buf, mem_buf + 1, -1));
    EXPECT_PANIC(velo_assert(1 == 2, "edge.c", 1, "boom"));
    _Velo_Opt_i32 empty_opt = { false, 0 };
    EXPECT_PANIC((void)velo_opt_unwrap_i32(empty_opt, "edge.c", 1, 1));
    EXPECT_PANIC((void)velo_opt_unwrap_ptr(NULL, "edge.c", 1, 1));

    return g_panic_msg != NULL ? 0 : 30;
}
""",
        encoding="utf-8",
    )

    comp = _run_cmd(
        [
            cc,
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(RUNTIME_HEADER.parent),
            str(harness),
            "-o",
            str(exe),
        ],
        env=env,
    )
    assert comp.returncode == 0, f"Edge harness compile failed:\n{comp.stderr}"
    run = _run_cmd([str(exe)], env=env)
    assert run.returncode == 0, f"Edge harness exited with {run.returncode}"
