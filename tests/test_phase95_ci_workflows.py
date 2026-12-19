"""Phase 95 regression tests for GitHub Actions CI, Fuzzing, and Pages workflows."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

pytestmark = pytest.mark.fast


def _load_yaml(name: str):
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def test_phase95_1_and_4_fuzz_nightly_no_pip_cache_and_fwrapv():
    doc = _load_yaml("fuzz_nightly.yml")
    job = doc["jobs"]["fuzz-transpiler"]
    assert job.get("timeout-minutes"), "fuzz-transpiler must set timeout-minutes"

    for step in job["steps"]:
        if str(step.get("uses", "")).startswith("actions/setup-python"):
            with_cfg = step.get("with") or {}
            assert "cache" not in with_cfg, "fuzz_nightly.yml must not set pip cache without requirements file"

    build_steps = [str(s.get("run", "")) for s in job["steps"] if "bootstrap.c" in str(s.get("run", ""))]
    assert build_steps, "Expected bootstrap.c compile step in fuzz_nightly.yml"
    assert "-fwrapv" in build_steps[0] and "-std=c99" in build_steps[0]


def test_phase95_2_velokv_test_isolates_aof_and_cleans_server():
    src = (ROOT / "tests" / "test_velokv.py").read_text(encoding="utf-8")
    assert "TemporaryDirectory" in src, "test_velokv.py must isolate velokv.aof in a temporary directory"
    assert 'ROOT / "velokv.aof"' not in src, "test_velokv.py must not write velokv.aof into repo root"
    assert "type(self).server_proc =" in src, "test_09_aof_persistence_recovery must update class server_proc"


def test_phase95_3_msvc_job_forces_cl_bootstrap():
    doc = _load_yaml("ci.yml")
    msvc_job = doc["jobs"]["windows-msvc"]
    boot_steps = [s for s in msvc_job["steps"] if "bootstrap.bat" in str(s.get("run", ""))]
    assert boot_steps, "windows-msvc must invoke bootstrap.bat"
    step = boot_steps[0]
    assert "--msvc" in str(step.get("run", "")) or (step.get("env") or {}).get("VELO_BOOTSTRAP_CC") == "cl"

    bat = (ROOT / "scripts" / "bootstrap.bat").read_text(encoding="utf-8")
    assert "VELO_BOOTSTRAP_CC" in bat and "--msvc" in bat and ":try_msvc" in bat


def test_phase95_5_and_7_pages_paths_and_timeouts():
    doc = _load_yaml("pages.yml")
    on_block = doc.get("on") or doc.get(True) or {}
    paths = on_block["push"]["paths"]
    assert "bootstrap.c" in paths
    assert "runtime/**" in paths
    for name, job in doc["jobs"].items():
        assert job.get("timeout-minutes"), f"pages.yml job {name} must set timeout-minutes"


def test_phase95_6_7_9_ci_concurrency_timeouts_formatting_and_no_dup_determinism():
    doc = _load_yaml("ci.yml")
    assert "concurrency" in doc, "ci.yml must define a concurrency group"
    assert "cancel-in-progress" in doc["concurrency"]

    for name, job in doc["jobs"].items():
        assert job.get("timeout-minutes"), f"ci.yml job {name} must set timeout-minutes"
        runs = [str(s.get("run", "")) for s in job["steps"]]
        has_full_boot = any("bootstrap.bat --full" in r for r in runs)
        has_dup_det = any("scripts/check_determinism.py" in r for r in runs)
        if has_full_boot:
            assert not has_dup_det, f"ci.yml job {name} redundantly runs check_determinism.py after bootstrap.bat --full"

        for step in job["steps"]:
            if "check_formatting.py" in str(step.get("run", "")):
                assert "--base" in str(step.get("run", "")), f"ci.yml job {name} must pass --base to check_formatting.py"

    fmt_script = (ROOT / "scripts" / "check_formatting.py").read_text(encoding="utf-8")
    assert '"--base"' in fmt_script
