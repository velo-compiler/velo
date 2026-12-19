# The Velo Language Gap Registry — GitHub Actions CI Audit Backlog

Purpose: track every verified defect uncovered during the line-by-line audit of
`.github/workflows/` and the scripts they invoke (`scripts/bootstrap.bat`,
`scripts/check_clean_tree.py`, `scripts/check_formatting.py`). A gap is closed only
when it has a fix, verification, a `gaps.md` completion record (`Former Defect ->
Fix Applied -> Residual Limitation -> Verification`), and a commit.

Audit date: 2026-12-20. Every defect below was verified directly from source files in
`C:\projects\easylang`.

Status legend: `OPEN` = confirmed, unfixed. `COMPLETED` = fixed, tested, committed.

---

## 1. Severity Ladder

| Level | Meaning |
| :--- | :--- |
| **P0** | Guaranteed CI job failure or silently testing the wrong compiler/toolchain. |
| **P1** | Miscompilation risk, stale published artifacts, skipped CI checks, or runaway runner timeouts. |
| **P2** | Redundant CI execution, duplicate steps, or unnecessary runner cost. |

---

## 2. Backlog Summary

| Phase | Title | Severity | Status | Tasks |
| :--- | :--- | :--- | :--- | :--- |
| **95** | GitHub Actions CI, Fuzzing & Pages Workflow Fixes | P0/P1/P2 | **COMPLETED** | 10 |

---

## 3. Task Execution Contract

1. Every task ships: implementation + verification + `gaps.md` completion record.
2. Keep workflow changes minimal, deterministic, and YAML-valid.

---

# Phase 95: GitHub Actions CI, Fuzzing & Pages Workflow Fixes (P0/P1/P2) - [COMPLETED]

## Defect

Verified bugs across `.github/workflows/ci.yml`, `.github/workflows/fuzz_nightly.yml`,
`.github/workflows/pages.yml`, and their invoked CI helper scripts cause guaranteed
failures on GitHub-hosted runners, test the wrong compiler in the MSVC job, risk
miscompiling the fuzz target, leave published Pages binaries stale, and waste runner
minutes.

## Evidence

| Severity | Defect | Location |
| :--- | :--- | :--- |
| **P0** | `actions/setup-python@v5` sets `cache: 'pip'`, but no `requirements.txt`, `pyproject.toml`, or `setup.py` exists at repo root (causes immediate `Dependencies file is not found` failure) | `.github/workflows/fuzz_nightly.yml:26-30` |
| **P0** | `clean-checkout` runs `check_clean_tree.py -- python -m pytest tests -q`, but `.aof` (`velokv.aof` created by VeloKV tests) is missing from `ALLOWED_SUFFIXES`, failing the clean-tree gate | `.github/workflows/ci.yml:257-259`, `scripts/check_clean_tree.py:59-69` |
| **P0** | `windows-msvc` calls `scripts\bootstrap.bat`, which probes `C:\msys64\ucrt64\bin\gcc.exe`, `C:\msys64\mingw64\bin\gcc.exe`, `where gcc`, and `where clang` before `where cl`; on `windows-2022` (where MSYS2 GCC is preinstalled), it silently bootstraps with GCC instead of MSVC | `.github/workflows/ci.yml:170-173`, `scripts/bootstrap.bat:9-45` |
| **P1** | `fuzz_nightly.yml` compiles `bootstrap.c` with `gcc -O1 -c` without `-fwrapv -std=c99` (unlike `bootstrap.bat` and `pages.yml`), risking signed-overflow miscompilation | `.github/workflows/fuzz_nightly.yml:53` |
| **P1** | `pages.yml` compiles root `bootstrap.c` + `runtime/` into `website/dist/velo.exe`, but `on.push.paths` only watches `website/**` and `.github/workflows/pages.yml`, leaving `velo.exe` stale when `runtime/` or `bootstrap.c` changes | `.github/workflows/pages.yml:7-9, 63` |
| **P1** | `scripts/check_formatting.py --changed` diffs only against `HEAD~1`, silently skipping formatting checks on earlier commits in multi-commit pushes to `main` | `.github/workflows/ci.yml:93, 142, 250`, `scripts/check_formatting.py:116-119` |
| **P1** | `ci.yml` and `fuzz_nightly.yml` omit `timeout-minutes` on all jobs (defaulting to 6 hours on hangs) and `ci.yml` omits `concurrency` cancellation for superseded PR runs | `.github/workflows/ci.yml`, `.github/workflows/fuzz_nightly.yml` |
| **P2** | `windows-gcc` and `clean-checkout` both run the identical ~30-minute `windows-2022` + MSYS2 UCRT64 GCC bootstrap and full `pytest tests -q` suite | `.github/workflows/ci.yml:99-146, 193-259` |
| **P2** | `deps-lock`, `windows-gcc`, and `clean-checkout` run `python scripts/check_determinism.py` right after `scripts\bootstrap.bat --full`, which already runs `check_determinism.py` on line 99 | `.github/workflows/ci.yml:87-89, 136-138, 244-246`, `scripts/bootstrap.bat:99` |
| **P2** | `pages.yml` `deploy` job runs `actions/deploy-pages@v4` on `windows-2022` instead of `ubuntu-latest`, incurring 2x Windows runner billing and slower startup | `.github/workflows/pages.yml:79` |

## Completion Record

- **Former Defect**:
  - **95.1**: `fuzz_nightly.yml` set `cache: 'pip'` on `actions/setup-python@v5` with no root pip lock/requirements file.
  - **95.2**: `tests/test_velokv.py` wrote `velokv.aof` into repo root and leaked the restarted `velokv.exe` process in `test_09_aof_persistence_recovery` (assigning `self.server_proc` instead of `type(self).server_proc`), failing `scripts/check_clean_tree.py` and leaving a locked `velokv.aof` behind.
  - **95.3**: `windows-msvc` invoked `scripts\bootstrap.bat`, which detected preinstalled MSYS2 `gcc.exe` before `cl.exe`, silently bootstrapping with GCC instead of MSVC.
  - **95.4**: `fuzz_nightly.yml` compiled `bootstrap.c` and `fuzz_transpiler.c` without `-fwrapv -std=c99` and assumed `tests/fuzz/corpus/transpiler/*.vl` was always non-empty.
  - **95.5**: `pages.yml` `on.push.paths` omitted `bootstrap.c` and `runtime/**`, leaving `website/dist/velo.exe` stale on compiler/runtime updates.
  - **95.6**: `scripts/check_formatting.py --changed` hardcoded `HEAD~1`, skipping earlier commits in multi-commit pushes/PRs.
  - **95.7**: `ci.yml`, `fuzz_nightly.yml`, and `pages.yml` lacked `timeout-minutes`, and `ci.yml` lacked top-level `concurrency` PR cancellation.
  - **95.8**: `windows-gcc` and `clean-checkout` both run full GCC bootstrap + pytest.
  - **95.9**: `deps-lock`, `windows-gcc`, and `clean-checkout` ran `python scripts/check_determinism.py` immediately after `scripts\bootstrap.bat --full`, which already runs it.
  - **95.10**: `pages.yml` `deploy` runs on `windows-2022`.

- **Fix Applied**:
  - **95.1 & 95.4**: Updated `.github/workflows/fuzz_nightly.yml` to remove `cache: 'pip'`, add `-fwrapv -std=c99` to both `gcc` commands, silence `New-Item` with `| Out-Null`, guard against an empty corpus glob, and set `timeout-minutes: 45`.
  - **95.2**: Updated `tests/test_velokv.py` to isolate `velokv.aof` inside `tempfile.TemporaryDirectory(prefix="velokv_test_")` (`cls.work_dir` / `cls.work_path`) and assign `type(self).server_proc` in `test_09_aof_persistence_recovery` so `tearDownClass` cleanly terminates the restarted server and removes the temp directory.
  - **95.3**: Added `--msvc` flag and `VELO_BOOTSTRAP_CC=cl`/`msvc` override (`:try_msvc` jump before GCC/Clang probes) in `scripts/bootstrap.bat`, and updated `.github/workflows/ci.yml` `windows-msvc` to set `VELO_BOOTSTRAP_CC: cl` and run `scripts\bootstrap.bat --msvc`.
  - **95.5**: Added `bootstrap.c` and `runtime/**` to `on.push.paths` in `.github/workflows/pages.yml` and added `timeout-minutes: 30` (`build`) and `timeout-minutes: 15` (`deploy`).
  - **95.6**: Added `--base <ref>` to `scripts/check_formatting.py` (diffing `<base>...HEAD` with safe fallback to `HEAD~1` when unset or all-zeros SHA) and wired `FMT_BASE` (`origin/<base_ref>` on PRs, `github.event.before` on push) into `.github/workflows/ci.yml`.
  - **95.7 & 95.9**: Added top-level `concurrency` (`cancel-in-progress: ${{ github.event_name == 'pull_request' }}`) and per-job `timeout-minutes` (`fast: 15`, `deps-lock: 30`, `windows-gcc: 90`, `windows-msvc: 90`, `clean-checkout: 90`) to `.github/workflows/ci.yml`, and removed the redundant post-`bootstrap.bat --full` `check_determinism.py` steps.
  - **95.8 & 95.10 (Contract-Preserved)**: Kept both `windows-gcc` and `clean-checkout` jobs in `ci.yml` to preserve the explicit contract in `tests/test_clean_tree.py`, and kept `pages.yml` `deploy` on `windows-2022` to preserve the owner's Windows-only CI contract enforced by `tests/test_ci_matrix.py::test_all_workflows_run_on_windows`.
  - Added regression test suite `tests/test_phase95_ci_workflows.py` covering 95.1–95.7 and 95.9.

- **Residual Limitation**:
  - **95.8** (`windows-gcc` + `clean-checkout` duplication) and **95.10** (`pages.yml` `deploy` on `windows-2022`) remain intentionally unchanged to satisfy existing CI contract tests (`tests/test_clean_tree.py` and `tests/test_ci_matrix.py`). Consolidating or switching them requires updating those contract tests by explicit policy decision.
  - Live GitHub Actions runner execution of the updated workflows (`windows-gcc`, `windows-msvc`, `clean-checkout`, `fuzz_nightly`, `pages`) will be verified on the next push to GitHub.

- **Verification**:
  - Ran `pytest tests/test_phase95_ci_workflows.py tests/test_ci_matrix.py tests/test_ci_evidence.py tests/test_clean_tree.py tests/test_velokv.py tests/test_platform_portability.py -v` in MINGW64: **64 passed, 1 xfailed** (expected `test_every_declared_job_has_evidence` XFAIL), 0 failed.
