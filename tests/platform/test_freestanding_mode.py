"""Tests for Task 86.1: `--freestanding` CLI flag and C99 bare-metal emission mode.

Covers:
- `velo emit-c --freestanding` emitting `#include "velo_freestanding.h"` instead of `"velo_runtime.h"`
- Omission of the hosted `int main(int argc, char** argv)` wrapper and `g_velo_os_argc`/`argv` globals
- Safe handling when a bare-metal translation unit names a function `main` (`void main(void)`)
- Gating hosted `std.*` and `sys.*` imports cleanly via `emit-c` and `check [--json]` diagnostics
- Transitive hosted-import rejection vs permitting relative bare-metal helper `.vl` modules
- Preservation of default hosted output when `--freestanding` is omitted
"""
import json
import subprocess
from pathlib import Path
import pytest
from conftest import velo_exe

VELO_EXE = velo_exe()

KERNEL_SOURCE = """data IdtEntry #packed {
    offset_lo: u16
    selector: u16
    attr: u8
    offset_hi: u16
}

extern act halt_cpu() -> void

act write_port(addr: usize, val: u8) -> void {
    mut ptr: @u8 = addr as @u8
    ptr.@ = val
}

act kmain() -> void {
    write_port(753664 as usize, 65 as u8)
}
"""


@pytest.fixture(autouse=True)
def require_compiler():
    if not VELO_EXE.exists():
        pytest.skip("bin/velo.exe not built")


def _run_velo(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(VELO_EXE), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd) if cwd else None,
    )


def test_freestanding_emit_c_kernel_entry_header_and_no_main_wrapper(tmp_path):
    src = tmp_path / "kernel.vl"
    out_c = tmp_path / "kernel.c"
    src.write_text(KERNEL_SOURCE, encoding="utf-8")

    res = _run_velo(["emit-c", "--freestanding", str(src), "-o", str(out_c)])
    assert res.returncode == 0, res.stdout + res.stderr

    c_code = out_c.read_text(encoding="utf-8")
    assert '#include "velo_freestanding.h"' in c_code
    assert '#include "velo_runtime.h"' not in c_code
    assert "int main(int argc, char** argv)" not in c_code
    assert "g_velo_os_argc" not in c_code
    assert "g_velo_os_argv" not in c_code
    assert "void kmain(" in c_code
    assert "void halt_cpu(" in c_code
    assert "typedef struct IdtEntry IdtEntry;" in c_code


def test_freestanding_emit_c_main_name_omits_hosted_wrapper(tmp_path):
    src = tmp_path / "entry.vl"
    out_c = tmp_path / "entry.c"
    src.write_text(
        """act main() {
    let x: u32 = 42
    if x == 42 {
        return
    }
}
""",
        encoding="utf-8",
    )

    res = _run_velo(["emit-c", str(src), "--freestanding", "-o", str(out_c)])
    assert res.returncode == 0, res.stdout + res.stderr

    c_code = out_c.read_text(encoding="utf-8")
    assert '#include "velo_freestanding.h"' in c_code
    assert "int main(int argc, char** argv)" not in c_code
    assert "g_velo_os_argc" not in c_code
    assert "g_velo_os_argv" not in c_code
    assert "return 0;" not in c_code
    assert "void main(" in c_code


def test_hosted_emit_c_unchanged_without_flag(tmp_path):
    src = tmp_path / "hosted.vl"
    out_c = tmp_path / "hosted.c"
    src.write_text(
        """act main() {
    let x: i32 = 1
}
""",
        encoding="utf-8",
    )

    res = _run_velo(["emit-c", str(src), "-o", str(out_c)])
    assert res.returncode == 0, res.stdout + res.stderr

    c_code = out_c.read_text(encoding="utf-8")
    assert '#include "velo_runtime.h"' in c_code
    assert '#include "velo_freestanding.h"' not in c_code
    assert "int main(int argc, char** argv)" in c_code
    assert "g_velo_os_argc = argc;" in c_code
    assert "g_velo_os_argv = argv;" in c_code
    assert "return 0;" in c_code


def test_freestanding_check_pretty_and_json(tmp_path):
    src = tmp_path / "kernel_check.vl"
    src.write_text(KERNEL_SOURCE, encoding="utf-8")

    pretty_res = _run_velo(["check", "--freestanding", str(src)])
    assert pretty_res.returncode == 0, pretty_res.stdout + pretty_res.stderr

    json_res = _run_velo(["check", str(src), "--json", "--freestanding"])
    assert json_res.returncode == 0, json_res.stdout + json_res.stderr
    payload = json.loads(json_res.stdout)
    assert payload.get("ok") is True
    assert payload.get("diagnostics") == []


@pytest.mark.parametrize(
    "hosted_import",
    ["std.io", "std.fs", "std.os", "std.mem", "sys.io", "sys.fs", "sys.os", "sys.mem"],
)
def test_freestanding_rejects_hosted_imports_with_diagnostics(tmp_path, hosted_import):
    src = tmp_path / "bad_kernel.vl"
    src.write_text(
        f"""use {hosted_import}

act kmain() -> void {{
}}
""",
        encoding="utf-8",
    )

    emit_res = _run_velo(["emit-c", "--freestanding", str(src)])
    assert emit_res.returncode != 0
    combined = emit_res.stdout + emit_res.stderr
    assert "--freestanding" in combined
    assert hosted_import in combined

    json_res = _run_velo(["check", "--json", "--freestanding", str(src)])
    assert json_res.returncode != 0
    payload = json.loads(json_res.stdout)
    assert payload.get("ok") is False
    diags = payload.get("diagnostics", [])
    assert len(diags) >= 1
    assert any(hosted_import in d.get("message", "") and "--freestanding" in d.get("message", "") for d in diags)


def test_freestanding_rejects_transitive_hosted_import_in_helper_module(tmp_path):
    board = tmp_path / "board.vl"
    kernel = tmp_path / "kernel.vl"
    board.write_text(
        """use std.io

act board_init() -> void {
    io.println("hosted")
}
""",
        encoding="utf-8",
    )
    kernel.write_text(
        """use "board.vl"

act kmain() -> void {
    board_init()
}
""",
        encoding="utf-8",
    )

    res = _run_velo(["emit-c", "--freestanding", str(kernel)])
    assert res.returncode != 0
    combined = res.stdout + res.stderr
    assert "std.io" in combined
    assert "--freestanding" in combined


def test_freestanding_allows_relative_module_imports(tmp_path):
    vga = tmp_path / "vga.vl"
    kernel = tmp_path / "kernel.vl"
    out_c = tmp_path / "kernel.c"
    vga.write_text(
        """view act vga_write_byte(addr: usize, val: u8) -> void {
    mut p: @u8 = addr as @u8
    p.@ = val
}
""",
        encoding="utf-8",
    )
    kernel.write_text(
        """use "vga.vl"

act kmain() -> void {
    vga_write_byte(753664 as usize, 75 as u8)
}
""",
        encoding="utf-8",
    )

    res = _run_velo(["emit-c", "--freestanding", str(kernel), "-o", str(out_c)])
    assert res.returncode == 0, res.stdout + res.stderr
    c_code = out_c.read_text(encoding="utf-8")
    assert '#include "velo_freestanding.h"' in c_code
    assert "void vga_write_byte(" in c_code
    assert "void kmain(" in c_code
    assert "int main(int argc, char** argv)" not in c_code


def test_freestanding_build_flag_rejected_before_cc_on_hosted_import(tmp_path):
    src = tmp_path / "bad_build.vl"
    out_bin = tmp_path / "bad_build.exe"
    src.write_text(
        """use std.io

act kmain() -> void {
}
""",
        encoding="utf-8",
    )

    res = _run_velo(["build", "--freestanding", str(src), "-o", str(out_bin)])
    assert res.returncode != 0
    combined = res.stdout + res.stderr
    assert "std.io" in combined
    assert "--freestanding" in combined
    assert not out_bin.exists()


def test_freestanding_help_lists_flag():
    res = _run_velo(["help"])
    assert res.returncode == 0
    assert "--freestanding" in res.stdout
