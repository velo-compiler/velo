"""T3.3: Adversarial fuzz & sanitizer regression corpus for std/ parsers."""
import os
import subprocess
from pathlib import Path
from conftest import cc_dir, velo_exe

REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
VELO_EXE = velo_exe()


def _env():
    env = os.environ.copy()
    env["VELO_STD"] = str(REPO_ROOT / "std")
    if cc_dir() not in env.get("PATH", ""):
        env["PATH"] = cc_dir() + os.pathsep + env.get("PATH", "")
    return env


def test_stdlib_adversarial_fuzz_corpus():
    test_vl = REPO_ROOT / "std" / "tests" / "fuzz_corpus_test.vl"
    res = subprocess.run(
        [str(VELO_EXE), "run", str(test_vl)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        env=_env(),
    )
    assert res.returncode == 0, (
        f"fuzz corpus failed with code {res.returncode}:\n{res.stderr}\n{res.stdout}"
    )
    assert "PASS: stdlib adversarial fuzz corpus all tests passed" in res.stdout
