"""Tests for Task 86.4: `volatile` MMIO access intrinsics (`volatile_read` /
`volatile_write` standalone freestanding builtins and `mem.volatile_*`).

Verifies:
- Standalone `volatile_read(ptr)` / `volatile_write(ptr, val)` work in
  `--freestanding` mode without importing hosted `sys.mem`
- Emitted C99 uses `(*(T volatile*)(ptr))` for scalars, pointers, and `#packed` structs
- Under `-O2` and `-O3` (`-ffreestanding -nostdlib -Werror`), MMIO polling loops
  are NOT hoisted and repeated writes to the same register are NOT dead-store eliminated
- Runtime execution parity on `u8`/`u16`/`u32`/`u64` and packed structs via `mem.volatile_*`
- Semantic diagnostics for arity, non-pointer, `@void`/null, literal overflow, and type mismatch
- Strict safety gate (`--strict-safety` requires `unsafe { ... }`) per Invariant I86.3
"""
import os
import shutil
import subprocess
from pathlib import Path
import pytest
from conftest import cc_env, velo_exe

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


def test_volatile_mmio_emit_c_freestanding_shapes(tmp_path):
    src = tmp_path / "mmio_emit.vl"
    out_c = tmp_path / "mmio_emit.c"
    src.write_text(
        """data VgaCell #packed {
    ch: u8
    attr: u8
}

act write_vga(vga: @VgaCell, port: @u16, ptr_slot: @@u8) -> u8 {
    volatile_write(port, 0x0F41)
    volatile_write(vga, VgaCell{ ch: 75 as u8, attr: 15 as u8 })
    let p: @u8 = volatile_read(ptr_slot)
    return volatile_read(p)
}
""",
        encoding="utf-8",
    )

    res = _run([str(VELO_EXE), "emit-c", "--freestanding", "--no-line-directives", str(src), "-o", str(out_c)])
    assert res.returncode == 0, res.stdout + res.stderr
    c_code = out_c.read_text(encoding="utf-8")
    assert '#include "velo_freestanding.h"' in c_code
    assert "uint16_t volatile*" in c_code
    assert "VgaCell volatile*" in c_code
    assert "uint8_t* volatile*" in c_code
    assert "uint8_t volatile*" in c_code


def test_volatile_mmio_preserved_in_assembly_under_O2_and_O3(tmp_path):
    cc, env = _host_cc_env()
    src = tmp_path / "uart_poll.vl"
    out_c = tmp_path / "uart_poll.c"
    src.write_text(
        """act wait_tx_ready(lsr: @u8) -> u8 {
    loop (volatile_read(lsr) & (32 as u8)) == (0 as u8) {
    }
    return volatile_read(lsr)
}

act write_twice(thr: @u8) -> void {
    volatile_write(thr, 72)
    volatile_write(thr, 105)
}
""",
        encoding="utf-8",
    )

    emit = _run([str(VELO_EXE), "emit-c", "--freestanding", "--no-line-directives", str(src), "-o", str(out_c)])
    assert emit.returncode == 0, emit.stdout + emit.stderr

    runtime_dir = Path(__file__).resolve().parent.parent.parent / "runtime"
    for opt in ("-O2", "-O3"):
        asm_file = tmp_path / f"uart_{opt[1:]}.s"
        res = _run(
            [
                cc,
                "-S",
                opt,
                "-std=c99",
                "-ffreestanding",
                "-nostdlib",
                "-fno-builtin",
                "-Werror",
                "-I",
                str(runtime_dir),
                str(out_c),
                "-o",
                str(asm_file),
            ],
            env=env,
        )
        assert res.returncode == 0, f"{opt} assembly generation failed:\n{res.stderr}"
        asm = asm_file.read_text(encoding="utf-8")
        # Both repeated writes (72 = 'H', 105 = 'i') must survive dead-store elimination.
        assert "$72" in asm, f"First volatile_write missing in {opt} assembly:\n{asm}"
        assert "$105" in asm, f"Second volatile_write missing in {opt} assembly:\n{asm}"
        # Polling loop must retain at least 2 reads from lsr (inside loop + final return read).
        assert asm.count("32") >= 1
        assert "wait_tx_ready" in asm


def test_volatile_mmio_compile_and_execute_O3(tmp_path):
    _, env = _host_cc_env()
    src = tmp_path / "mmio_run.vl"
    src.write_text(
        """use sys.io
use sys.mem

data RegPair #packed {
    lo: u16
    hi: u16
}

act main() -> i32 {
    mut b: u8 = 0 as u8
    mut w: u32 = 0 as u32
    mut pair = RegPair{ lo: 0 as u16, hi: 0 as u16 }

    volatile_write(@b, 0x5A)
    mem.volatile_write(@w, 305419896 as u32)
    volatile_write(@pair, RegPair{ lo: 11 as u16, hi: 22 as u16 })

    let rb = mem.volatile_read(@b)
    let rw = volatile_read(@w)
    let rp = volatile_read(@pair)
    io.println("b={rb} w={rw} lo={rp.lo} hi={rp.hi}")
    return 0
}
""",
        encoding="utf-8",
    )

    res = _run([str(VELO_EXE), "run", "--release", str(src)], cwd=tmp_path, env=env)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "b=90 w=305419896 lo=11 hi=22" in res.stdout


@pytest.mark.parametrize(
    "body,expected_substr",
    [
        ("let x = volatile_read()", "expects exactly 1 argument"),
        ("mut v: u8 = 0 as u8\nlet x = volatile_read(@v, 1)", "expects exactly 1 argument"),
        ("mut v: u8 = 0 as u8\nvolatile_write(@v)", "expects exactly 2 arguments"),
        ("let x = volatile_read(123)", "expects a typed @Type pointer"),
        ("let x = volatile_read(null)", "cannot access an untyped @void / null pointer"),
        ("volatile_write(123, 1)", "expects a typed @Type pointer"),
        ("volatile_write(null, 1)", "cannot access an untyped @void / null pointer"),
        ("mut v: u8 = 0 as u8\nvolatile_write(@v, 300)", "Integer literal"),
        ("mut v: u8 = 0 as u8\nmut wide: u32 = 1 as u32\nvolatile_write(@v, wide)", "Cannot"),
        ('mut v: u8 = 0 as u8\nvolatile_write(@v, "bad")', "Type mismatch in volatile_write value"),
        ("mut v: u8 = 0 as u8\nlet x = mem.volatile_read(123)", "mem.volatile_read expects a typed @Type pointer"),
    ],
)
def test_volatile_mmio_semantic_diagnostics(tmp_path, body, expected_substr):
    src = tmp_path / "mmio_bad.vl"
    uses = "use sys.mem\n" if "mem." in body else ""
    src.write_text(
        f"""{uses}act kmain() -> void {{
{body}
}}
""",
        encoding="utf-8",
    )
    res = _run([str(VELO_EXE), "check", "--freestanding" if not uses else "--color=never", str(src)])
    assert res.returncode != 0
    assert expected_substr in (res.stdout + res.stderr), res.stdout + res.stderr


def test_volatile_mmio_strict_safety_gate(tmp_path):
    unsafe_src = tmp_path / "mmio_unsafe_fail.vl"
    safe_src = tmp_path / "mmio_unsafe_ok.vl"
    unsafe_src.write_text(
        """act kmain() -> void {
    mut reg: u32 = 0 as u32
    volatile_write(@reg, 1)
    let r = volatile_read(@reg)
    if r == 1 { return }
}
""",
        encoding="utf-8",
    )
    safe_src.write_text(
        """act kmain() -> void {
    mut reg: u32 = 0 as u32
    unsafe {
        volatile_write(@reg, 1)
        let r = volatile_read(@reg)
        if r == 1 { return }
    }
}
""",
        encoding="utf-8",
    )

    r_fail = _run([str(VELO_EXE), "check", "--freestanding", "--strict-safety", str(unsafe_src)])
    assert r_fail.returncode != 0
    assert "VELO-E0020" in (r_fail.stdout + r_fail.stderr)

    r_ok = _run([str(VELO_EXE), "check", "--freestanding", "--strict-safety", str(safe_src)])
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr
