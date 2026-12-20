"""Phase 94 (Tasks 94.5-94.8) compiler soundness and build cache regression tests."""

import os
import shutil
import subprocess
import time
from pathlib import Path

from conftest import cc_dir, velo_exe

REPO_ROOT = Path(__file__).parent.parent.parent.resolve()
VELO_EXE = str(velo_exe())


def _env(extra: dict | None = None) -> dict:
    env = os.environ.copy()
    cdir = cc_dir()
    if cdir and cdir not in env.get("PATH", ""):
        env["PATH"] = cdir + os.pathsep + env.get("PATH", "")
    if extra:
        env.update(extra)
    return env


def _run_velo(args: list[str], cwd: Path | None = None, env: dict | None = None, timeout: int = 30):
    return subprocess.run(
        [VELO_EXE, *args],
        cwd=str(cwd or REPO_ROOT),
        env=_env(env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _parse_last_build(base_dir: Path) -> dict:
    p = base_dir / ".velo_cache" / "last_build.txt"
    if not p.is_file():
        return {}
    res = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            res[k.strip()] = v.strip()
    return res


def test_phase94_5_as_cast_validation_and_strict_safety(tmp_path):
    """94.5: reject unknown/incompatible `as` casts and gate int-to-ptr casts under --strict-safety."""
    bad_unknown = tmp_path / "bad_unknown_cast.vl"
    bad_unknown.write_text(
        "act main() {\n"
        "    let x: i32 = 7\n"
        "    let y = x as NoSuchType\n"
        "}\n",
        encoding="utf-8",
    )
    r = _run_velo(["check", str(bad_unknown)])
    assert r.returncode != 0
    assert "Unknown target type" in (r.stdout + r.stderr)

    bad_struct = tmp_path / "bad_struct_cast.vl"
    bad_struct.write_text(
        "data Pair { a: i32, b: i32 }\n"
        "act main() {\n"
        "    let p = 42 as Pair\n"
        "}\n",
        encoding="utf-8",
    )
    r = _run_velo(["check", str(bad_struct)])
    assert r.returncode != 0
    assert "Incompatible 'as' cast" in (r.stdout + r.stderr)

    int_to_ptr = tmp_path / "int_to_ptr.vl"
    int_to_ptr.write_text(
        "act main() {\n"
        "    let addr: usize = 4096\n"
        "    let p = addr as @u8\n"
        "    let _ = p\n"
        "}\n",
        encoding="utf-8",
    )
    r_strict = _run_velo(["check", "--strict-safety", str(int_to_ptr)])
    assert r_strict.returncode != 0
    assert "Integer-to-pointer cast requires an 'unsafe" in (r_strict.stdout + r_strict.stderr)

    int_to_ptr_unsafe = tmp_path / "int_to_ptr_unsafe.vl"
    int_to_ptr_unsafe.write_text(
        "act main() {\n"
        "    let addr: usize = 4096\n"
        "    unsafe {\n"
        "        let p = addr as @u8\n"
        "        let _ = p\n"
        "    }\n"
        "    let a: i32 = 10\n"
        "    let b = a as i64\n"
        "    let q: @u8 = null\n"
        "    let v = q as @void\n"
        "    let _ = b\n"
        "    let _ = v\n"
        "}\n",
        encoding="utf-8",
    )
    r_ok = _run_velo(["check", "--strict-safety", str(int_to_ptr_unsafe)])
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr


def test_phase94_6_chained_member_call_linear_inference(tmp_path):
    """94.6: deeply chained member calls infer in linear O(d) time instead of O(5^d)."""
    chain = "c" + ".step()" * 18
    src = tmp_path / "deep_chain.vl"
    src.write_text(
        "data Chain { n: i32 }\n"
        "act step(self: Chain) -> Chain {\n"
        "    return Chain { n: self.n + 1 }\n"
        "}\n"
        "act main() {\n"
        "    let c = Chain { n: 0 }\n"
        f"    let out = {chain}\n"
        "    let _ = out.n\n"
        "}\n",
        encoding="utf-8",
    )
    t0 = time.monotonic()
    r = _run_velo(["check", str(src)], timeout=10)
    elapsed = time.monotonic() - t0
    assert r.returncode == 0, r.stdout + r.stderr
    assert elapsed < 5.0, f"chained inference took too long ({elapsed:.2f}s)"


def test_phase94_7_monomorphize_named_variant_fields_and_recursion_cap(tmp_path):
    """94.7: mono_instantiate_kind preserves named variant fields and caps recursive expansion."""
    named_kind = tmp_path / "generic_named_kind.vl"
    named_kind.write_text(
        "kind Boxed[T] {\n"
        "    Filled(value: T, tag: i32)\n"
        "    Empty\n"
        "}\n"
        "act main() {\n"
        "    let b: Boxed[i32] = .Empty\n"
        "    let _ = b\n"
        "}\n",
        encoding="utf-8",
    )
    out_c = tmp_path / "generic_named_kind.c"
    r_emit = _run_velo(["emit-c", str(named_kind), "-o", str(out_c)])
    assert r_emit.returncode == 0, r_emit.stdout + r_emit.stderr
    c_text = out_c.read_text(encoding="utf-8")
    assert "value;" in c_text and "tag;" in c_text, "named variant fields were dropped during monomorphization"

    recursive_mono = tmp_path / "recursive_mono.vl"
    recursive_mono.write_text(
        "data Wrap[T] {\n"
        "    next: @Wrap[Wrap[T]]\n"
        "}\n"
        "act main() {\n"
        "    let w: @Wrap[i32] = null\n"
        "    let _ = w\n"
        "}\n",
        encoding="utf-8",
    )
    r_rec = _run_velo(["check", str(recursive_mono)], timeout=15)
    assert r_rec.returncode != 0
    assert "Monomorphization limit exceeded" in (r_rec.stdout + r_rec.stderr)


def test_phase94_8_build_cache_env_flags_and_runtime_header(tmp_path):
    """94.8: cache hash includes VELO_CFLAGS, VELO_LDFLAGS, and runtime/velo_runtime.h."""
    work = tmp_path / "proj"
    work.mkdir()
    runtime_dir = work / "runtime"
    runtime_dir.mkdir()
    rt_dst = runtime_dir / "velo_runtime.h"
    shutil.copy2(REPO_ROOT / "runtime" / "velo_runtime.h", rt_dst)

    src = work / "app.vl"
    src.write_text(
        "act main() {\n"
        "    let x: i32 = 42\n"
        "    let _ = x\n"
        "}\n",
        encoding="utf-8",
    )
    out_exe = work / ("app.exe" if os.name == "nt" else "app")

    r1 = _run_velo(["build", str(src), "-o", str(out_exe)], cwd=work, env={"VELO_CFLAGS": "", "VELO_LDFLAGS": ""})
    assert r1.returncode == 0, r1.stdout + r1.stderr
    b1 = _parse_last_build(work)
    assert b1.get("action") == "recompile"
    h1 = b1["hash"]

    # Changing VELO_CFLAGS must invalidate the cache
    r2 = _run_velo(
        ["build", str(src), "-o", str(out_exe)],
        cwd=work,
        env={"VELO_CFLAGS": "-DPHASE94_CACHE_TEST=1", "VELO_LDFLAGS": ""},
    )
    assert r2.returncode == 0, r2.stdout + r2.stderr
    b2 = _parse_last_build(work)
    assert b2.get("action") == "recompile"
    assert b2["hash"] != h1

    # Changing VELO_LDFLAGS must invalidate the cache
    r3 = _run_velo(
        ["build", str(src), "-o", str(out_exe)],
        cwd=work,
        env={"VELO_CFLAGS": "-DPHASE94_CACHE_TEST=1", "VELO_LDFLAGS": "-L."},
    )
    assert r3.returncode == 0, r3.stdout + r3.stderr
    b3 = _parse_last_build(work)
    assert b3.get("action") == "recompile"
    assert b3["hash"] != b2["hash"]

    # Modifying local runtime/velo_runtime.h must invalidate the cache
    with rt_dst.open("a", encoding="utf-8") as f:
        f.write("\n/* phase94 cache bust comment */\n")
    r4 = _run_velo(
        ["build", str(src), "-o", str(out_exe)],
        cwd=work,
        env={"VELO_CFLAGS": "-DPHASE94_CACHE_TEST=1", "VELO_LDFLAGS": "-L."},
    )
    assert r4.returncode == 0, r4.stdout + r4.stderr
    b4 = _parse_last_build(work)
    assert b4.get("action") == "recompile"
    assert b4["hash"] != b3["hash"]
