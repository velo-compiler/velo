"""Tests for Task 86.5: inline assembly `asm(...)` statements.

Verifies:
- `asm("template" [: outputs [: inputs [: clobbers]]])` parsing & C99 `__asm__ __volatile__(...)` lowering
- Real `x86_64-elf-gcc -c -O2 -std=c99 -ffreestanding -nostdlib -Werror` compilation and assembly
  output for privileged CPU instructions (`cli`, `sti`, `hlt`, `inb`, `outb`, `lgdt`, `lidt`, `mov cr3`, `iretq`)
- Live host execution of extended inline assembly (outputs, read-write `+r` operands, inputs, clobbers, backtick multiline)
- Generic/monomorphized function cloning of `STMT_ASM`
- Semantic diagnostics (output constraint `=`/`+`, immutable `let` output rejection, non-lvalue output rejection, missing template)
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


def test_asm_emit_c_freestanding_and_compile_privileged_x86_64_primitives(tmp_path):
    _, env = _host_cc_env()
    src = tmp_path / "cpu_ops.vl"
    out_c = tmp_path / "cpu_ops.c"
    src.write_text(
        """data DescPtr #packed {
    limit: u16
    base: u64
}

act disable_interrupts() -> void {
    asm("cli")
}

act enable_interrupts_and_halt() -> void {
    asm("sti; hlt")
}

act inb(port: u16) -> u8 {
    mut val: u8 = 0 as u8
    asm("inb %1, %0" : "=a"(val) : "Nd"(port))
    return val
}

act outb(port: u16, val: u8) -> void {
    asm("outb %0, %1" : : "a"(val), "Nd"(port))
}

act load_gdt(gdtr: @DescPtr) -> void {
    asm("lgdt (%0)" : : "r"(gdtr) : "memory")
}

act load_idt(idtr: @DescPtr) -> void {
    asm("lidt (%0)" : : "r"(idtr) : "memory")
}

act set_cr3(pml4: u64) -> void {
    asm("mov %0, %%cr3" : : "r"(pml4) : "memory")
}

act irq_return() -> void {
    asm("iretq" : : : "memory")
}
""",
        encoding="utf-8",
    )

    emit = _run([str(VELO_EXE), "emit-c", "--freestanding", "--no-line-directives", str(src), "-o", str(out_c)], env=env)
    assert emit.returncode == 0, emit.stdout + emit.stderr

    c_code = out_c.read_text(encoding="utf-8")
    assert '__asm__ __volatile__("cli");' in c_code
    assert '__asm__ __volatile__("sti; hlt");' in c_code
    assert '__asm__ __volatile__("inb %1, %0" : "=a"(val) : "Nd"(port));' in c_code
    assert '__asm__ __volatile__("outb %0, %1" :  : "a"(val), "Nd"(port));' in c_code
    assert '__asm__ __volatile__("lgdt (%0)" :  : "r"(gdtr) : "memory");' in c_code
    assert '__asm__ __volatile__("lidt (%0)" :  : "r"(idtr) : "memory");' in c_code
    assert '__asm__ __volatile__("mov %0, %%cr3" :  : "r"(pml4) : "memory");' in c_code
    assert '__asm__ __volatile__("iretq" :  :  : "memory");' in c_code

    elf_gcc = shutil.which("x86_64-elf-gcc", path=env.get("PATH"))
    if elf_gcc:
        asm_s = tmp_path / "cpu_ops.s"
        obj_o = tmp_path / "cpu_ops.o"
        runtime_dir = Path(__file__).resolve().parent.parent.parent / "runtime"
        res_s = _run(
            [elf_gcc, "-S", "-O2", "-std=c99", "-ffreestanding", "-nostdlib", "-fno-builtin", "-Werror", "-I", str(runtime_dir), str(out_c), "-o", str(asm_s)],
            env=env,
        )
        assert res_s.returncode == 0, res_s.stderr
        asm_txt = asm_s.read_text(encoding="utf-8")
        for insn in ("cli", "sti", "hlt", "inb", "outb", "lgdt", "lidt", "%cr3", "iretq"):
            assert insn in asm_txt, f"Missing {insn} in compiled assembly:\n{asm_txt}"

        res_o = _run(
            [elf_gcc, "-c", "-O2", "-std=c99", "-ffreestanding", "-nostdlib", "-fno-builtin", "-Werror", "-I", str(runtime_dir), str(out_c), "-o", str(obj_o)],
            env=env,
        )
        assert res_o.returncode == 0, res_o.stderr
        assert obj_o.read_bytes()[:4] == b"\x7fELF"


def test_asm_live_execution_and_generic_monomorphization(tmp_path):
    _, env = _host_cc_env()
    src = tmp_path / "asm_exec.vl"
    src.write_text(
        """use sys.io

act barrier_id[T](x: T) -> T {
    asm("nop" : : : "memory")
    return x
}

act main() -> i32 {
    mut acc: u32 = 10 as u32
    let delta: u32 = 32 as u32
    asm(
        "addl %1, %0"
        : "+r"(acc)
        : "r"(delta)
        : "cc"
    )
    mut fixed: u64 = 0 as u64
    asm(`nop
        movq $77, %0` : "=r"(fixed))
    let g = barrier_id[u32](acc)
    io.println("acc={g} fixed={fixed}")
    return 0
}
""",
        encoding="utf-8",
    )

    res = _run([str(VELO_EXE), "run", str(src)], cwd=tmp_path, env=env)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "acc=42 fixed=77" in res.stdout


@pytest.mark.parametrize(
    "snippet,expected",
    [
        ('mut x: u8 = 0 as u8\nasm("inb %1, %0" : "a"(x) : "Nd"(80 as u16))', "must begin with '=' or '+'"),
        ('let x: u8 = 0 as u8\nasm("mov $1, %0" : "=r"(x))', "cannot assign to immutable variable 'x'"),
        ('asm("mov $1, %0" : "=r"(123))', "must be an assignable lvalue"),
        ('asm("cli" : : : "")', "clobber specifier cannot be empty"),
        ('asm(123)', "Expected assembly template string literal"),
    ],
)
def test_asm_semantic_and_parser_diagnostics(tmp_path, snippet, expected):
    src = tmp_path / "asm_bad.vl"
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


def test_asm_strict_safety_gate(tmp_path):
    unsafe_src = tmp_path / "asm_unsafe_fail.vl"
    safe_src = tmp_path / "asm_unsafe_ok.vl"
    unsafe_src.write_text(
        """act kmain() -> void {
    asm("cli")
}
""",
        encoding="utf-8",
    )
    safe_src.write_text(
        """act kmain() -> void {
    unsafe {
        asm("cli")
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
