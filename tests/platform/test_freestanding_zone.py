"""Tests for Task 86.6: static/physical-buffer `zone(buf_ptr, size) { ... }`
freestanding arenas with zero OS allocators (`malloc`, `VirtualAlloc`, `mmap`).

Verifies:
- `zone(buf_ptr, size) { ... }`, nested `zone { ... }`, and `zone_alloc` / `zone_used`
  emit pure freestanding `VeloZoneArena` code with zero `malloc`/`free`/`mmap`/`VirtualAlloc`
- Object files built with `velo build --freestanding -c` and `-ffreestanding -nostdlib`
  report zero undefined OS allocator symbols (`nm -u`)
- Real execution of bump allocations, zero-fill, nested watermark pop, dual-buffer
  nesting restore, and fail-stop OOM via `velo_kernel_panic` when buffer is exhausted
- Hosted compatibility (`velo run` with `zone(buf, size)` and `mem.alloc`)
- Generic monomorphization cloning of buffer-backed `zone` statements
- Semantic diagnostics for non-pointer buffer, `@void`/null buffer, non-integer/negative size,
  and `zone <bytes>` rejection under `--freestanding`
"""
import os
import shutil
import subprocess
from pathlib import Path
import pytest
from conftest import cc_env, is_windows, velo_exe

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
VELO_EXE = velo_exe()


@pytest.fixture(autouse=True)
def require_compiler():
    if not VELO_EXE.exists():
        pytest.skip("bin/velo.exe not built")


def _run(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _host_cc_env():
    env = cc_env()
    for tool in ("gcc", "clang", "cc"):
        found = shutil.which(tool, path=env.get("PATH"))
        if found:
            cc_dir = str(Path(found).parent)
            parts = env.get("PATH", "").split(os.pathsep) if env.get("PATH") else []
            env["PATH"] = cc_dir + os.pathsep + os.pathsep.join(p for p in parts if p != cc_dir)
            return found, env
    pytest.skip("No C compiler found in PATH")


def test_freestanding_buffer_zone_emit_c_and_zero_os_allocators(tmp_path):
    cc, env = _host_cc_env()
    src = tmp_path / "kzone.vl"
    out_c = tmp_path / "kzone.c"
    out_o = tmp_path / "kzone.o"
    src.write_text(
        """data Descriptor #packed {
    base: u64
    len: u32
}

act kmain() -> usize {
    mut phys_buf: [2048]u8
    mut snapshot: usize = 0 as usize
    zone(@phys_buf[0], 2048) {
        let d = zone_alloc(@Descriptor, 2)
        d[0] = Descriptor{ base: 4096 as u64, len: 64 as u32 }
        snapshot = zone_used()
        zone {
            let scratch = zone_alloc(128)
            scratch[0] = 0xAA as u8
        }
    }
    return snapshot
}
""",
        encoding="utf-8",
    )

    emit = _run([str(VELO_EXE), "emit-c", "--freestanding", "--no-line-directives", str(src), "-o", str(out_c)], env=env)
    assert emit.returncode == 0, emit.stdout + emit.stderr

    c_code = out_c.read_text(encoding="utf-8")
    assert '#include "velo_freestanding.h"' in c_code
    assert "velo_zone_enter_buffer(" in c_code
    assert "velo_zone_push()" in c_code
    assert "velo_zone_pop(" in c_code
    assert "velo_zone_leave_arena(" in c_code
    assert "malloc(" not in c_code
    assert "VirtualAlloc(" not in c_code
    assert "mmap(" not in c_code
    assert "velo_zone_enter(" not in c_code

    build = _run([str(VELO_EXE), "build", str(src), "--freestanding", "-c", "-o", str(out_o)], cwd=tmp_path, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    assert out_o.exists()

    nm = shutil.which("nm", path=env.get("PATH"))
    if nm:
        nm_res = _run([nm, "-u", str(out_o)], env=env)
        assert nm_res.returncode == 0
        for sym in ("malloc", "free", "realloc", "calloc", "mmap", "VirtualAlloc", "printf", "exit"):
            assert sym not in nm_res.stdout, f"Unexpected OS allocator/libc symbol {sym}:\n{nm_res.stdout}"


def test_freestanding_buffer_zone_execution_watermarks_nesting_and_oom(tmp_path):
    cc, env = _host_cc_env()
    src = tmp_path / "kzone_rt.vl"
    obj = tmp_path / "kzone_rt.o"
    harness = tmp_path / "harness.c"
    exe = tmp_path / ("kzone_rt.exe" if is_windows() else "kzone_rt")

    src.write_text(
        """act k_test_bump_and_nesting(buf1: @u8, buf2: @u8) -> i32 {
    if zone_used() != (0 as usize) { return 1 }
    zone(buf1, 256) {
        let a = zone_alloc(@u32, 4)
        if a[0] != (0 as u32) or a[3] != (0 as u32) { return 2 }
        a[0] = 10 as u32
        a[3] = 40 as u32
        let u1 = zone_used()
        if u1 != (16 as usize) { return 3 }

        zone {
            let tmp = zone_alloc(64)
            tmp[0] = 99 as u8
            if zone_used() != (80 as usize) { return 4 }
        }
        if zone_used() != u1 { return 5 }

        zone(buf2, 128) {
            if zone_used() != (0 as usize) { return 6 }
            let b = zone_alloc(32)
            b[0] = 7 as u8
            if zone_used() != (32 as usize) { return 7 }
        }
        if zone_used() != u1 { return 8 }
        if a[0] != (10 as u32) or a[3] != (40 as u32) { return 9 }
    }
    if zone_used() != (0 as usize) { return 10 }
    return 0
}

act k_test_oom(buf: @u8) -> void {
    zone(buf, 64) {
        let big = zone_alloc(128)
        big[0] = 1 as u8
    }
}
""",
        encoding="utf-8",
    )

    build = _run([str(VELO_EXE), "build", str(src), "--freestanding", "-c", "-o", str(obj)], cwd=tmp_path, env=env)
    assert build.returncode == 0, build.stdout + build.stderr

    harness.write_text(
        """#include <stdint.h>
#include <setjmp.h>

extern int32_t k_test_bump_and_nesting(uint8_t* buf1, uint8_t* buf2);
extern void k_test_oom(uint8_t* buf);

static jmp_buf g_jmp;
static const char* g_panic_msg = 0;

void velo_kernel_panic(const char* msg) {
    g_panic_msg = msg;
    longjmp(g_jmp, 1);
}

int main(void) {
    static uint8_t buf1[256];
    static uint8_t buf2[128];
    for (int i = 0; i < 256; i++) buf1[i] = 0xCC;
    for (int i = 0; i < 128; i++) buf2[i] = 0xDD;

    int32_t rc = k_test_bump_and_nesting(buf1, buf2);
    if (rc != 0) return (int)rc;

    if (setjmp(g_jmp) == 0) {
        k_test_oom(buf1);
        return 50;
    }
    return g_panic_msg != 0 ? 0 : 51;
}
""",
        encoding="utf-8",
    )

    link = _run([cc, str(harness), str(obj), "-o", str(exe)], env=env)
    assert link.returncode == 0, link.stdout + link.stderr
    run = _run([str(exe)], env=env)
    assert run.returncode == 0, f"Runtime buffer-zone test failed with code {run.returncode}"


def test_hosted_buffer_zone_and_generic_monomorphization(tmp_path):
    _, env = _host_cc_env()
    src = tmp_path / "hosted_buf_zone.vl"
    src.write_text(
        """use sys.io
use sys.mem

act fill_typed[T](buf: @u8, cap: usize, val: T) -> T {
    mut out: T = val
    zone(buf, cap) {
        let scratch = mem.alloc(@u8, 64)
        scratch[0] = 7 as u8
        out = val
    }
    return out
}

act main() -> i32 {
    mut slab: [512]u8
    let base_heap = mem.heap_used()
    let v = fill_typed[u64](@slab[0], 512, 9001 as u64)
    let after_heap = mem.heap_used()
    io.println("v={v} heap_delta={after_heap - base_heap}")
    return 0
}
""",
        encoding="utf-8",
    )

    res = _run([str(VELO_EXE), "run", str(src)], cwd=tmp_path, env=env)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "v=9001 heap_delta=0" in res.stdout


@pytest.mark.parametrize(
    "snippet,expected",
    [
        ("zone(123, 256) { }", "expects a typed @Type pointer buffer"),
        ("zone(null, 256) { }", "expects a typed @Type pointer buffer"),
        ('mut buf: [64]u8\nzone(@buf[0], "bad") { }', "expects an integer byte capacity"),
        ("mut buf: [64]u8\nzone(@buf[0], -16) { }", "expects a positive buffer size"),
        ("zone 4096 { }", "requires hosted OS allocators"),
    ],
)
def test_freestanding_zone_semantic_diagnostics(tmp_path, snippet, expected):
    src = tmp_path / "zone_bad.vl"
    src.write_text(
        f"""act kmain() -> void {{
{snippet}
}}
""",
        encoding="utf-8",
    )
    res = _run([str(VELO_EXE), "check", "--freestanding", str(src)])
    assert res.returncode != 0
    assert expected in (res.stdout + res.stderr), res.stdout + res.stderr
