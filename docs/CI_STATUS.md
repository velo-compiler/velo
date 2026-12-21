# CI Status

**CI execution is active and green.** The repository is published to GitHub (`velo-compiler/velo`),
and all 5 declared jobs in `.github/workflows/ci.yml` are verified green via GitHub Actions
(run #42 on `ea3451c`, 33m 25s total on `windows-2022`).

This file exists so that "CI is green" becomes a checkable claim instead of a
sentence in a README. `tests/test_ci_evidence.py` parses the table below and
fails when a job declared in `.github/workflows/ci.yml` has no entry, when an
entry is not an Actions run URL, or when the cited commit is not an ancestor of
`HEAD`.

## Jobs declared in the workflow

| Job | Latest green run | Commit | Date |
| :--- | :--- | :--- | :--- |
| `fast` | https://github.com/velo-compiler/velo/actions/runs/50542034523 | `ea3451c` | 2026-12-20 |
| `deps-lock` | https://github.com/velo-compiler/velo/actions/runs/50542034523 | `ea3451c` | 2026-12-20 |
| `windows-gcc` | https://github.com/velo-compiler/velo/actions/runs/50542034523 | `ea3451c` | 2026-12-20 |
| `windows-msvc` | https://github.com/velo-compiler/velo/actions/runs/50542034523 | `ea3451c` | 2026-12-20 |
| `linux-gcc` | https://github.com/velo-compiler/velo/actions/runs/50833051619 | `8cb17bb` | 2026-12-21 |
| `clean-checkout` | https://github.com/velo-compiler/velo/actions/runs/50542034523 | `ea3451c` | 2026-12-20 |

Observed run #42 job durations on `windows-2022` (33m 25s total wall-clock): `fast` 29s, `deps-lock` 5m 14s, `windows-gcc` 22m 13s, `windows-msvc` 20m 12s, `clean-checkout` 33m 0s. `linux-gcc` was onboarded in run `50833051619` (`8cb17bb`, 3,000 passed; `os_get_cwd` arena fix follows immediately).

## Lanes

CI is Windows-only since 2026-12-16 (owner decision; see gaps.md
"Windows-only GitHub Actions"). Every job runs on push, pull_request, and
manual dispatch — the Phase 76 / Task 76.6 gating that kept heavy jobs off
pushes was removed by that decision. The full workflow takes ~33 minutes
wall-clock on `windows-2022`, so a push starts the heavy Windows jobs too; the
`fast` lane remains the seconds-long signal that lands first.

| Lane | Trigger | Selection | Duration |
| :--- | :--- | :--- | :--- |
| `fast` | every push, PR, and manual dispatch | `pytest -m fast` | ~29s in CI |
| `deps-lock` | every push, PR, and manual dispatch | package & lockfile suite | ~5m 14s in CI |
| full suite (`windows-gcc`, `windows-msvc`, `clean-checkout`) | every push, PR, and manual dispatch | `pytest` (all tiers) | ~20–33m in CI |

`slow` is applied by a collection hook in `tests/conftest.py` from a source
heuristic, not by annotating ~2000 tests by hand; `fast` is an explicit
`pytestmark` in each module that promises never to invoke a C compiler.

## What is known without CI

These are verified on the maintainer host and recorded here so the gap between
"verified somewhere" and "verified in CI" stays visible:

| Check | Command | State |
| :--- | :--- | :--- |
| Full suite, Windows + MSYS2 gcc | `python -m pytest tests -q` | passes |
| Fast lane, Windows + MSYS2 gcc | `python -m pytest tests -q -m fast` | passes (~3 s) |
| Bootstrap fixed point | `python scripts/check_determinism.py` | `SHA-256 MATCH` |
| Snapshot freshness | `tests/test_bootstrap_snapshot.py` | byte-identical |
| Line ceiling | `python scripts/count_lines.py` | no file over 400 |
| Clean tree | `python scripts/check_clean_tree.py` | passes |

## Why CI is Windows-only

Owner decision (2026-12-16), recorded in gaps.md under "Windows-only GitHub
Actions". The former Linux/macOS matrix jobs and the Linux ASan+UBSan
sanitizer lane were removed; every job in `ci.yml`, `fuzz_nightly.yml`, and
`pages.yml` now declares a Windows runner (`tests/test_ci_matrix.py::
test_all_workflows_run_on_windows` enforces this):

1. `bootstrap.c` contains unguarded Win32 externs (`CreateProcessA`,
   `VirtualAlloc`, `SystemFunction036`, and others), so it cannot link against
   glibc or libSystem. Phase 70 tracks this.
2. Several standard-library modules are Win32-only: `std/fs/stat.vl`,
   `std/fs/ops.vl`, `std/fs/dir.vl`, `std/net/socket.vl` (Winsock), and
   `std/crypto/rand.vl` (`SystemFunction036`). Phase 70.
3. Until Phase 76.3, 62 test files appended `C:\msys64\ucrt64\bin` to `PATH` and
   99 hardcoded `bin/velo.exe`. That is now fixed; the compiler still is not.

Residual CI losses, honestly stated:

- No macOS execution: macOS-only defects now surface only on a
  maintainer's macOS machine, never in CI.
- No sanitizer lane: ASan+UBSan (`scripts/bootstrap_sanitized.sh`) is
  retained for manual Linux runs but no longer runs in CI.
- Nightly fuzzing is mutation-only (standalone `--budget` driver built with
  MSYS2 GCC), not coverage-guided libFuzzer.

## How to fill this table in

1. Push the repository to a remote and enable Actions.
2. Run the workflow on the commit you intend to release.
3. For each job, copy the run URL and the commit SHA into the row above.
4. Run `python -m pytest tests/test_ci_evidence.py -q` and confirm it passes.

A run that is green on a different commit than the one being released does not
count; the test enforces that by requiring ancestry, and the release script
enforces the same commit by refusing to package a dirty tree.
