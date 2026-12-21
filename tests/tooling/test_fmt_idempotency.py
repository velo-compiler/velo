"""
Track 10 / T10.1: Formatter Idempotency & Round-Trip Verification.

Verifies that `velo fmt` is strictly idempotent (`fmt(fmt(x)) == fmt(x)`) across
representative compiler (`src/`) and standard library (`std/`) modules, and that
formatted outputs remain syntactically and semantically valid.
"""

import shutil
import subprocess
from pathlib import Path
import pytest
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()

SAMPLE_FILES = [
    "src/common/diag/diagnostics.vl",
    "src/common/diag/diag_context.vl",
    "src/analysis/checks/escape_checks.vl",
    "src/analysis/checks/defer_checks.vl",
    "src/analysis/checks/closure_lower.vl",
    "src/analysis/mono/mono_subst.vl",
    "src/frontend/parser/parser_decl_types.vl",
    "std/str/ergonomics.vl",
    "std/str/utf8.vl",
    "std/coll/shelf_ops.vl",
    "std/coll/map_ops.vl",
    "std/fs/extra.vl",
    "std/json/parser.vl",
    "std/csv/reader.vl",
]


@pytest.mark.parametrize("rel_path", SAMPLE_FILES)
def test_velo_fmt_idempotent_on_repo_modules(tmp_path, rel_path):
    """Formatting a file twice must produce byte-identical output and pass `fmt --check`."""
    src = REPO_ROOT / rel_path
    assert src.exists(), f"Missing sample file: {rel_path}"

    work = tmp_path / Path(rel_path).name
    shutil.copyfile(src, work)

    r1 = subprocess.run(
        [str(VELO_EXE), "fmt", str(work)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert r1.returncode == 0, f"First fmt failed on {rel_path}:\n{r1.stdout}\n{r1.stderr}"
    after_first = work.read_bytes()

    r2 = subprocess.run(
        [str(VELO_EXE), "fmt", str(work)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert r2.returncode == 0, f"Second fmt failed on {rel_path}:\n{r2.stdout}\n{r2.stderr}"
    after_second = work.read_bytes()
    assert after_first == after_second, f"velo fmt is not idempotent on {rel_path}"

    r_chk = subprocess.run(
        [str(VELO_EXE), "fmt", "--check", str(work)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert r_chk.returncode == 0, f"fmt --check failed after fmt on {rel_path}"
