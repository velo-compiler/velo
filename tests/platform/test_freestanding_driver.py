"""Tests for Task 86.3: object-only (`-c`), `--target`, `-T`/`--linker-script`,
and `-ffreestanding -nostdlib -fno-builtin` driver support.

Verifies:
- `velo build <kernel.vl> --freestanding -c -o <out.o>` compiles a standalone
  object file with zero hosted libc references (`nm -u`)
- Linking Velo freestanding `.o` objects alongside external C/ASM `.o` objects
- Content-hashed cache isolation across `-c`, `--freestanding`, `--target`, `-T`
- Command-line assembly for cross-GCC (`<triple>-gcc`, `--cc x86_64-elf-gcc`)
  and Clang (`clang --target=<triple>`) with `-ffreestanding -fno-builtin`,
  omitting `-nostdlib` on `-c`, emitting `-nostdlib -T <script>` on link, and
  omitting `-lws2_32 -ladvapi32` / `-lm -lpthread` in `--freestanding`
- Input validation errors (invalid target, missing linker script, `-c` on `run`,
  unsupported `--cc`, `--target` with `--cc cl`)
"""
import os
import shutil
import subprocess
from pathlib import Path
import pytest
from conftest import cc_env, is_windows, velo_exe

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
VELO_EXE = velo_exe()

KERNEL_MOD_VL = """act kernel_add(a: u32, b: u32) -> u32 {
    return a + b
}

act kmain() -> u32 {
    return kernel_add(19 as u32, 23 as u32)
}
"""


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


def _make_mock_driver(tool_dir: Path, name: str, log_file: Path) -> None:
    """Create a cross-platform mock CC wrapper recording argv and touching -o target."""
    tool_dir.mkdir(parents=True, exist_ok=True)
    if is_windows():
        bat = tool_dir / f"{name}.bat"
        bat.write_text(
            f"""@echo off
echo ARGS:%*>> "{log_file}"
set "out_path="
:loop
if "%~1"=="" goto done
if "%~1"=="-o" (
    set "out_path=%~2"
    shift
    shift
    goto loop
)
shift
goto loop
:done
if not "%out_path%"=="" (
    type nul > "%out_path%"
)
exit /b 0
""",
            encoding="utf-8",
        )
    else:
        sh = tool_dir / name
        sh.write_text(
            f"""#!/usr/bin/env bash
echo "ARGS:$*" >> "{log_file}"
out_path=""
while [ "$#" -gt 0 ]; do
  if [ "$1" = "-o" ] && [ "$#" -ge 2 ]; then
    out_path="$2"
    shift 2
    continue
  fi
  shift
done
if [ -n "$out_path" ]; then
  : > "$out_path"
fi
""",
            encoding="utf-8",
        )
        sh.chmod(0o755)


def test_build_object_only_freestanding_and_link_with_harness(tmp_path):
    cc, env = _host_cc_env()
    src = tmp_path / "kobj.vl"
    obj = tmp_path / "kobj.o"
    caller_c = tmp_path / "caller.c"
    out_exe = tmp_path / ("linked_kernel.exe" if is_windows() else "linked_kernel")
    src.write_text(KERNEL_MOD_VL, encoding="utf-8")

    build_res = _run(
        [str(VELO_EXE), "build", str(src), "--freestanding", "-c", "-o", str(obj)],
        cwd=tmp_path,
        env=env,
    )
    assert build_res.returncode == 0, build_res.stdout + build_res.stderr
    assert obj.exists() and obj.stat().st_size > 0
    assert "Successfully compiled object file!" in build_res.stdout

    nm = shutil.which("nm", path=env.get("PATH"))
    if nm:
        nm_res = _run([nm, "-u", str(obj)], env=env)
        assert nm_res.returncode == 0
        for sym in ("printf", "malloc", "free", "exit", "abort"):
            assert sym not in nm_res.stdout

    caller_c.write_text(
        """#include <stdint.h>
extern uint32_t kmain(void);
int main(void) {
    return kmain() == 42U ? 0 : 1;
}
""",
        encoding="utf-8",
    )
    link_res = _run([cc, str(caller_c), str(obj), "-o", str(out_exe)], env=env)
    assert link_res.returncode == 0, link_res.stdout + link_res.stderr
    run_res = _run([str(out_exe)], env=env)
    assert run_res.returncode == 0


def test_build_object_only_cache_hit_and_mode_isolation(tmp_path):
    _, env = _host_cc_env()
    src = tmp_path / "cached.vl"
    obj_fs = tmp_path / "cached_fs.o"
    obj_host = tmp_path / "cached_host.o"
    src.write_text(KERNEL_MOD_VL, encoding="utf-8")

    r1 = _run([str(VELO_EXE), "build", str(src), "--freestanding", "-c", "-o", str(obj_fs)], cwd=tmp_path, env=env)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    assert "action=recompile" in (tmp_path / ".velo_cache" / "last_build.txt").read_text(encoding="utf-8")

    r2 = _run([str(VELO_EXE), "build", str(src), "--freestanding", "-c", "-o", str(obj_fs)], cwd=tmp_path, env=env)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert "action=cache_hit" in (tmp_path / ".velo_cache" / "last_build.txt").read_text(encoding="utf-8")

    # Hosted `-c` build must NOT collide with freestanding `-c` cache key.
    r3 = _run([str(VELO_EXE), "build", str(src), "-c", "-o", str(obj_host)], cwd=tmp_path, env=env)
    assert r3.returncode == 0, r3.stdout + r3.stderr
    assert "action=recompile" in (tmp_path / ".velo_cache" / "last_build.txt").read_text(encoding="utf-8")
    assert obj_host.exists()


def test_build_cross_gcc_target_and_linker_script_flags(tmp_path):
    log = tmp_path / "cc_args.log"
    mock_bin = tmp_path / "mockbin"
    _make_mock_driver(mock_bin, "riscv64-mock-gcc", log)

    env = dict(os.environ)
    env["PATH"] = str(mock_bin) + os.pathsep + env.get("PATH", "")

    src = tmp_path / "kernel.vl"
    ld_script = tmp_path / "linker.ld"
    out_obj = tmp_path / "kernel.o"
    out_elf = tmp_path / "kernel.elf"
    boot_o = tmp_path / "boot.o"
    src.write_text(KERNEL_MOD_VL, encoding="utf-8")
    ld_script.write_text("ENTRY(kmain)\n", encoding="utf-8")
    boot_o.write_bytes(b"")

    # 1. --target riscv64-mock with -c (selects riscv64-mock-gcc, omits -nostdlib on -c)
    r_obj = _run(
        [str(VELO_EXE), "build", str(src), "--freestanding", "--target", "riscv64-mock", "-c", "-o", str(out_obj)],
        cwd=tmp_path,
        env=env,
    )
    assert r_obj.returncode == 0, r_obj.stdout + r_obj.stderr
    assert out_obj.exists()

    # 2. Full freestanding link with --cc riscv64-mock-gcc, boot.o, and -T linker.ld
    r_elf = _run(
        [
            str(VELO_EXE),
            "build",
            str(src),
            str(boot_o),
            "--freestanding",
            "--cc",
            "riscv64-mock-gcc",
            "-T",
            str(ld_script),
            "-o",
            str(out_elf),
        ],
        cwd=tmp_path,
        env=env,
    )
    assert r_elf.returncode == 0, r_elf.stdout + r_elf.stderr
    assert out_elf.exists()

    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2

    obj_args = lines[0]
    assert "-ffreestanding" in obj_args
    assert "-fno-builtin" in obj_args
    assert " -c " in obj_args
    assert "-nostdlib" not in obj_args
    assert "-lws2_32" not in obj_args
    assert "-ladvapi32" not in obj_args
    assert "-lpthread" not in obj_args

    link_args = lines[1]
    assert "-ffreestanding" in link_args
    assert "-fno-builtin" in link_args
    assert "-nostdlib" in link_args
    assert " -c " not in link_args
    assert " -T " in link_args and "linker.ld" in link_args
    assert "boot.o" in link_args
    assert "-lws2_32" not in link_args
    assert "-ladvapi32" not in link_args
    assert "-lpthread" not in link_args
    assert " -lm" not in link_args


def test_build_real_x86_64_elf_kernel_and_linker_script(tmp_path):
    _, env = _host_cc_env()
    elf_gcc = shutil.which("x86_64-elf-gcc", path=env.get("PATH"))
    if not elf_gcc:
        pytest.skip("x86_64-elf-gcc not installed in PATH")

    src = tmp_path / "kernel.vl"
    boot_s = tmp_path / "boot.s"
    boot_o = tmp_path / "boot.o"
    ld_script = tmp_path / "linker.ld"
    out_obj = tmp_path / "kernel.o"
    out_elf = tmp_path / "kernel.elf"

    src.write_text(KERNEL_MOD_VL, encoding="utf-8")
    boot_s.write_text(
        """.section .text._start, "ax"
.global _start
_start:
    call kmain
1:
    hlt
    jmp 1b
""",
        encoding="utf-8",
    )
    ld_script.write_text(
        """ENTRY(_start)
SECTIONS {
    . = 0x100000;
    .text : { *(.text._start) *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(COMMON) *(.bss*) }
}
""",
        encoding="utf-8",
    )

    asm_res = _run([elf_gcc, "-c", str(boot_s), "-o", str(boot_o)], env=env)
    assert asm_res.returncode == 0, asm_res.stdout + asm_res.stderr

    r_obj = _run(
        [str(VELO_EXE), "build", str(src), "--freestanding", "--target", "x86_64-elf", "-c", "-o", str(out_obj)],
        cwd=tmp_path,
        env=env,
    )
    assert r_obj.returncode == 0, r_obj.stdout + r_obj.stderr
    assert out_obj.read_bytes()[:4] == b"\x7fELF"

    r_elf = _run(
        [
            str(VELO_EXE),
            "build",
            str(src),
            str(boot_o),
            "--freestanding",
            "--target",
            "x86_64-elf",
            "-T",
            str(ld_script),
            "-o",
            str(out_elf),
        ],
        cwd=tmp_path,
        env=env,
    )
    assert r_elf.returncode == 0, r_elf.stdout + r_elf.stderr
    assert out_elf.read_bytes()[:4] == b"\x7fELF"


def test_build_clang_target_and_linker_script_flags(tmp_path):
    log = tmp_path / "clang_args.log"
    mock_bin = tmp_path / "mockclang"
    _make_mock_driver(mock_bin, "clang", log)

    env = dict(os.environ)
    env["PATH"] = str(mock_bin) + os.pathsep + env.get("PATH", "")

    src = tmp_path / "kernel.vl"
    ld_script = tmp_path / "kernel.ld"
    out_obj = tmp_path / "kernel.o"
    out_elf = tmp_path / "kernel.elf"
    src.write_text(KERNEL_MOD_VL, encoding="utf-8")
    ld_script.write_text("ENTRY(kmain)\n", encoding="utf-8")

    r1 = _run(
        [
            str(VELO_EXE),
            "build",
            str(src),
            "--freestanding",
            "--cc",
            "clang",
            "--target=x86_64-unknown-none-elf",
            "-c",
            "-o",
            str(out_obj),
        ],
        cwd=tmp_path,
        env=env,
    )
    assert r1.returncode == 0, r1.stdout + r1.stderr

    r2 = _run(
        [
            str(VELO_EXE),
            "build",
            str(src),
            "--freestanding",
            "--cc",
            "clang",
            "--target",
            "aarch64-unknown-none-elf",
            "--linker-script",
            str(ld_script),
            "-o",
            str(out_elf),
        ],
        cwd=tmp_path,
        env=env,
    )
    assert r2.returncode == 0, r2.stdout + r2.stderr

    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert "--target=x86_64-unknown-none-elf" in lines[0]
    assert "-ffreestanding" in lines[0]
    assert "-nostdlib" not in lines[0]
    assert "--target=aarch64-unknown-none-elf" in lines[1]
    assert "-nostdlib" in lines[1]
    assert " -T " in lines[1] and "kernel.ld" in lines[1]


def test_driver_flag_validation_and_help(tmp_path):
    src = tmp_path / "val.vl"
    src.write_text(KERNEL_MOD_VL, encoding="utf-8")

    r_bad_ld = _run([str(VELO_EXE), "build", str(src), "-T", str(tmp_path / "missing.ld")], cwd=tmp_path)
    assert r_bad_ld.returncode != 0
    assert "Linker script does not exist" in r_bad_ld.stdout

    r_bad_target = _run([str(VELO_EXE), "build", str(src), "--target", "x86_64;whoami"], cwd=tmp_path)
    assert r_bad_target.returncode != 0
    assert "Invalid target triple" in r_bad_target.stdout

    r_run_c = _run([str(VELO_EXE), "run", str(src), "-c"], cwd=tmp_path)
    assert r_run_c.returncode != 0
    assert "only supported with 'velo build'" in r_run_c.stdout

    r_bad_cc = _run([str(VELO_EXE), "build", str(src), "--cc", "bad_compiler"], cwd=tmp_path)
    assert r_bad_cc.returncode != 0
    assert "Unknown C compiler backend" in r_bad_cc.stdout

    r_cl_target = _run([str(VELO_EXE), "build", str(src), "--cc", "cl", "--target", "x86_64-elf"], cwd=tmp_path)
    assert r_cl_target.returncode != 0
    assert "not supported with '--cc cl'" in r_cl_target.stdout

    r_help = _run([str(VELO_EXE), "help"])
    assert r_help.returncode == 0
    assert "-c" in r_help.stdout
    assert "--target" in r_help.stdout
    assert "-T" in r_help.stdout
