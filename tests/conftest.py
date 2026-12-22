"""
Shared pytest helpers for the Velo test suite (Phase 76.3).

Before this module, tests located the compiler with a literal path:
`REPO_ROOT / "bin" / "velo.exe"` (99 files) and searched for a C compiler by
appending `C:\\msys64\\ucrt64\\bin` to PATH (62 files). Both spellings are
Windows-only. `bootstrap.sh` produces `bin/velo` on POSIX, so every POSIX run
depended on a symlink shim, and every CI runner had to have MSYS2 at exactly one
absolute path.

The helpers that replace both literals:

    velo_exe()   -> Path to the built compiler, whatever it is called here.
    cc_path()    -> Path/name of the C compiler to use.
    cc_dir()     -> Directory holding that compiler (for PATH surgery).
    cc_env()     -> `os.environ` with the compiler reachable by name.
    is_windows() -> Platform predicate, so tests stop spelling `sys.platform`.

`velo_exe()` deliberately does not raise when nothing is built: tests
overwhelmingly guard with `if not velo_exe().exists(): pytest.skip(...)`, and a
raising helper would turn every one of those skips into a collection error. Use
`require_velo_exe()` where a missing build must fail loudly.

The `Popen` monkeypatches that used to live here are gone. They rewrote
`bin/velo.exe` to `bin/velo` and normalised forward slashes in relative
executable paths -- both symptoms of tests hardcoding a Windows filename, not
defects in `subprocess`.
"""

import os
import shutil
import sys
from pathlib import Path

import pytest

_TESTS_ROOT = Path(__file__).resolve().parent
for _sub in (_TESTS_ROOT, _TESTS_ROOT / "stdlib", _TESTS_ROOT / "compiler"):
    _s = str(_sub)
    if _s not in sys.path:
        sys.path.insert(0, _s)

REPO_ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = REPO_ROOT / "bin"

_COMPILER_NAMES = ("velo.exe", "velo") if os.name == "nt" else ("velo", "velo.exe")


def velo_exe() -> Path:
    """
    Return the path to the built Velo compiler.

    Resolution order: `VELO_BIN` (an explicit override, used by CI jobs that
    build under a different name such as `velo_msvc.exe`), then `bin/velo.exe`,
    then `bin/velo`. Falls back to the Windows name when nothing is built, so
    `velo_exe().exists()` is the natural skip guard.
    """
    override = os.environ.get("VELO_BIN")
    if override:
        path = Path(override)
        return path if path.is_absolute() else REPO_ROOT / path

    for name in _COMPILER_NAMES:
        candidate = BIN_DIR / name
        if candidate.exists():
            return candidate

    return BIN_DIR / _COMPILER_NAMES[0]


def require_velo_exe() -> Path:
    """`velo_exe()`, but fail loudly when the compiler has not been built."""
    path = velo_exe()
    if not path.exists():
        raise FileNotFoundError(
            f"the Velo compiler is not built: expected {path}. "
            "Run scripts/bootstrap.bat --full (Windows) or "
            "bash scripts/bootstrap.sh --full (POSIX), or set VELO_BIN."
        )
    return path


def velo_exe_or_none():
    """The compiler path when it exists, else None."""
    path = velo_exe()
    return path if path.exists() else None


def cc_path() -> str:
    """
    Return the C compiler to invoke.

    Honours `CC` first (the same variable the CI workflow and
    `scripts/bootstrap.sh` use), then falls back to whichever of gcc/clang/cc
    is on PATH. Returns the bare name when it is on PATH so subprocess calls do
    not depend on an absolute location.
    """
    requested = os.environ.get("CC")
    if requested:
        return requested

    for name in ("gcc", "clang", "cc"):
        if shutil.which(name):
            return name
    raise FileNotFoundError("no C compiler found: set CC, or put gcc/clang/cc on PATH")


def cc_dir() -> str:
    """
    Return the directory holding the C compiler, or "" when it is a bare name
    that cannot be located.

    Tests used to spell this as the literal `C:\\msys64\\ucrt64\\bin`, which is
    where MSYS2 puts gcc on Windows and nowhere else. Returning "" keeps the
    existing callers working: an empty PATH component is skipped by the OS, and
    `os.path.exists("")` is False.
    """
    cc = cc_path()
    if os.path.isabs(cc):
        return str(Path(cc).parent)
    found = shutil.which(cc)
    return str(Path(found).parent) if found else ""


def cc_env():
    """
    Return a copy of `os.environ` with the C compiler reachable by name.

    `velo build` shells out to the compiler by name, so a compiler that exists
    at an absolute path but is not on PATH would fail at link time. On Windows,
    MSYS2 `cc1.exe` also fails silently when an earlier PATH entry shadows its
    runtime DLLs, so `cc_dir()` is always placed at the front of PATH.
    """
    env = dict(os.environ)
    cc = cc_path()
    directory = cc_dir()
    if directory:
        existing = env.get("PATH", "")
        parts = existing.split(os.pathsep) if existing else []
        norm_dir = os.path.normcase(os.path.normpath(directory))
        if not parts or os.path.normcase(os.path.normpath(parts[0])) != norm_dir:
            filtered = [p for p in parts if os.path.normcase(os.path.normpath(p)) != norm_dir]
            env["PATH"] = os.pathsep.join([directory, *filtered])
    if os.path.isabs(cc):
        env["CC"] = cc
    return env


def is_windows() -> bool:
    return sys.platform == "win32"


# ---------------------------------------------------------------------------
# Test tiers (Phase 76 / Task 76.6)
# ---------------------------------------------------------------------------
# The full suite takes ~16 minutes because it invokes a C compiler hundreds of
# times. A 16-minute red X on every push trains people to ignore CI, so the
# suite is split into two lanes:
#
#   fast  - pure Python: source-text assertions, YAML parsing, helper contracts,
#           JSON schema checks. No compiler invocation. Target: under 2 minutes.
#   slow  - everything that shells out to the compiler or a built binary.
#
# `slow` is added at collection time by the hook below, from a heuristic on each
# test function's source. It is *not* applied at first compiler invocation: a
# marker cannot be added mid-test, and a hook that ran there could not influence
# selection. The heuristic deliberately over-approximates -- a test wrongly
# called slow only loses the 2-minute lane, while a test wrongly called fast
# would put a compiler build in that lane and defeat its purpose.
#
# `fast` is never inferred. A module opts in explicitly with
# `pytestmark = pytest.mark.fast`, which is a promise that it invokes no
# compiler, and `-m fast` is what CI's push lane runs.

def pytest_addoption(parser):
    parser.addoption(
        "--bench",
        action="store_true",
        default=False,
        help="Run benchmark / performance microbenchmark tier (nightly CI)",
    )


_INITIAL_VELO_DEFAULT_OPT = os.environ.get("VELO_DEFAULT_OPT")
_INITIAL_VELO_CFLAGS = os.environ.get("VELO_CFLAGS")
_XDIST_WORKER = os.environ.get("PYTEST_XDIST_WORKER")

# Modules that explicitly assert on default -O2 behavior or measure runtime speed.
_OPT_SENSITIVE_MODULES = frozenset({
    "test_loop_performance",
    "test_build_modes",
    "test_crypto_zero",
    "test_profiling",
    "test_volatile_mmio",
    "test_ub_probes",
    "test_cc_backend",
})

# Modules that assert on the default `.velo_cache` path directly.
_CACHE_PATH_SENSITIVE_MODULES = frozenset({
    "test_content_hashed_cache",
    "test_phase94_compiler_cache",
    "test_freestanding_driver",
})

# Modules that should not receive the -O0 GCC precompiled runtime header flag
# (either because they build with -O2, test VELO_CFLAGS cache invalidation, or
# compile custom C harnesses directly).
_PCH_SKIP_MODULES = (
    _OPT_SENSITIVE_MODULES
    | _CACHE_PATH_SENSITIVE_MODULES
    | frozenset({"test_runtime_zone"})
)

# Modules that touch shared state are partitioned into independent xdist groups
# so unrelated serial suites run concurrently on separate workers without
# colliding on the same files or caches.
_XDIST_SERIAL_GROUPS = {
    "test_content_hashed_cache": "serial_cache",
    "test_phase94_compiler_cache": "serial_cache",
    "test_stage2_bootstrap": "serial_bootstrap",
    "test_bootstrap_snapshot": "serial_bootstrap",
    "test_verify_determinism_cli": "serial_bootstrap",
    "test_ci_matrix": "serial_bootstrap",
    "test_clean_tree": "serial_repo",
    "test_release_script": "serial_repo",
    "test_intrinsic_allowlist_single_source": "serial_repo",
    "test_repl": "serial_repl",
    "test_stage2_codegen": "serial_stage2",
    "test_cc_backend": "serial_cc",
    "test_milestone2_3": "serial_milestone2",
    "test_milestone2_4": "serial_milestone2",
    "test_profiling": "serial_profiling",
}


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "fast: pure-Python test that never invokes a C compiler"
    )
    config.addinivalue_line(
        "markers", "slow: test that compiles or runs a built binary"
    )
    config.addinivalue_line(
        "markers", "bench: benchmark or microbenchmark test; skipped unless --bench is passed"
    )
    config.addinivalue_line(
        "markers", "xdist_group(name): group tests onto the same xdist worker"
    )
    if _XDIST_WORKER and not os.environ.get("VELO_CACHE_DIR"):
        os.environ["VELO_CACHE_DIR"] = str(REPO_ROOT / ".velo_cache" / _XDIST_WORKER)


@pytest.fixture(scope="session")
def _velo_runtime_pch_flag(tmp_path_factory) -> str:
    """Precompile runtime/velo_runtime.h once per worker session for GCC -O0 builds.

    GCC searches `-iquote <dir>` before `-I` for `#include "velo_runtime.h"`.
    When flags match (`-O0 -fwrapv -std=c99`), GCC loads `velo_runtime.h.gch`
    directly from memory; when a test passes different flags (e.g. `-g`,
    `-DVELO_DEBUG`, `-O2`), GCC silently falls back to the copied
    `velo_runtime.h` beside it. Freestanding builds include
    `velo_freestanding.h` instead and are unaffected.
    """
    if os.environ.get("VELO_DISABLE_TEST_PCH") == "1":
        return ""
    if _INITIAL_VELO_CFLAGS:
        return ""
    if _INITIAL_VELO_DEFAULT_OPT is not None and _INITIAL_VELO_DEFAULT_OPT != "-O0":
        return ""
    if sys.platform == "darwin":
        return ""

    try:
        cc = cc_path()
    except FileNotFoundError:
        return ""

    cc_lower = Path(cc).name.lower()
    if "gcc" not in cc_lower or "clang" in cc_lower:
        return ""

    runtime_h = REPO_ROOT / "runtime" / "velo_runtime.h"
    if not runtime_h.exists():
        return ""

    import subprocess

    pch_dir = tmp_path_factory.mktemp("velo_pch")
    pch_header = pch_dir / "velo_runtime.h"
    pch_gch = pch_dir / "velo_runtime.h.gch"
    shutil.copyfile(runtime_h, pch_header)

    try:
        res = subprocess.run(
            [cc, "-x", "c-header", "-O0", "-fwrapv", "-std=c99", str(pch_header), "-o", str(pch_gch)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=cc_env(),
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return ""

    if res.returncode != 0 or not pch_gch.exists():
        return ""

    pch_dir_str = str(pch_dir)
    if " " in pch_dir_str:
        return f'-iquote "{pch_dir_str}"'
    return f"-iquote {pch_dir_str}"


@pytest.fixture(autouse=True)
def _velo_fast_test_defaults(request, monkeypatch, _velo_runtime_pch_flag):
    """Default test builds to -O0 + runtime PCH unless the caller or test module requires -O2."""
    mod_name = Path(str(request.fspath)).stem
    if _INITIAL_VELO_DEFAULT_OPT is None:
        if mod_name in _OPT_SENSITIVE_MODULES:
            monkeypatch.delenv("VELO_DEFAULT_OPT", raising=False)
        else:
            monkeypatch.setenv("VELO_DEFAULT_OPT", "-O0")
    if _velo_runtime_pch_flag and not _INITIAL_VELO_CFLAGS:
        if mod_name not in _PCH_SKIP_MODULES:
            monkeypatch.setenv("VELO_CFLAGS", _velo_runtime_pch_flag)
    if mod_name in _CACHE_PATH_SENSITIVE_MODULES:
        monkeypatch.delenv("VELO_CACHE_DIR", raising=False)


# Presence of any of these in a test function's source means the test probably
# reaches the compiler, a built binary, or a subprocess. Kept as names rather
# than a subprocess-detection library because the point is a conservative
# signal, not an analysis.
_COMPILER_SIGNALS = (
    "velo_exe",
    "require_velo_exe",
    "cc_path",
    "cc_dir",
    "cc_env",
    "subprocess",
    "Popen",
)


def pytest_collection_modifyitems(config, items):
    """Mark tests that may invoke a compiler as `slow`, unless marked `fast`.
    Skip tests marked with `bench` or located in tests/benchmarks/ unless --bench is specified."""
    import inspect

    bench_enabled = config.getoption("--bench", False)
    skip_bench = pytest.mark.skip(reason="Benchmark tier: run with pytest --bench")

    for item in items:
        item_path = Path(str(item.fspath))
        mod_name = item_path.stem
        serial_group = _XDIST_SERIAL_GROUPS.get(mod_name)
        if serial_group is None and (mod_name.startswith("test_pkg_") or item_path.parent.name == "pkg"):
            serial_group = "serial_pkg"
        if serial_group is not None:
            item.add_marker(pytest.mark.xdist_group(serial_group))

        # Benchmark tier gating
        is_bench = item.get_closest_marker("bench") is not None or "benchmarks" in str(item.fspath)
        if is_bench:
            item.add_marker(pytest.mark.bench)
            if not bench_enabled:
                item.add_marker(skip_bench)
                continue

        if item.get_closest_marker("fast"):
            continue
        try:
            source = inspect.getsource(item.function)
        except (OSError, TypeError):
            source = ""
        if any(token in source for token in _COMPILER_SIGNALS):
            item.add_marker(pytest.mark.slow)
