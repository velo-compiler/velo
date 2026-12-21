# CI Status

**CI execution is active and green.** The repository is published to GitHub (`velo-compiler/velo`),
and all 6 declared jobs in `.github/workflows/ci.yml` are verified green via GitHub Actions
(run `50838920470` on `cf4927f`, covering `windows-2022` and `ubuntu-latest`).

This file exists so that "CI is green" becomes a checkable claim instead of a
sentence in a README. `tests/platform/test_ci_evidence.py` parses the table below and
fails when a job declared in `.github/workflows/ci.yml` has no entry, when an
entry is not an Actions run URL, or when the cited commit is not an ancestor of
`HEAD`.

## Jobs declared in the workflow

| Job | Latest green run | Commit | Date |
| :--- | :--- | :--- | :--- |
| `fast` | https://github.com/velo-compiler/velo/actions/runs/50838920470 | `cf4927f` | 2026-12-21 |
| `deps-lock` | https://github.com/velo-compiler/velo/actions/runs/50838920470 | `cf4927f` | 2026-12-21 |
| `windows-gcc` | https://github.com/velo-compiler/velo/actions/runs/50838920470 | `cf4927f` | 2026-12-21 |
| `windows-msvc` | https://github.com/velo-compiler/velo/actions/runs/50838920470 | `cf4927f` | 2026-12-21 |
| `linux-gcc` | https://github.com/velo-compiler/velo/actions/runs/50838920470 | `cf4927f` | 2026-12-21 |
| `clean-checkout` | https://github.com/velo-compiler/velo/actions/runs/50838920470 | `cf4927f` | 2026-12-21 |

## Lanes

CI runs on Windows (`windows-2022`, MSYS2 GCC + MSVC) and Linux (`ubuntu-latest`, GCC). Every job runs on push, pull_request, and manual dispatch; the `fast` lane remains the seconds-long signal that lands first.

| Lane | Trigger | Selection | Duration |
| :--- | :--- | :--- | :--- |
| `fast` | every push, PR, and manual dispatch | `pytest -m fast` | ~30s in CI |
| `deps-lock` | every push, PR, and manual dispatch | package & lockfile suite | ~5m in CI |
| full suite (`windows-gcc`, `windows-msvc`, `linux-gcc`, `clean-checkout`) | every push, PR, and manual dispatch | `pytest -n auto --dist loadgroup` | ~7–12m in CI |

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

## Platform scope and residual gaps

CI covers **Windows** (`windows-2022`, MSYS2 UCRT64 GCC and MSVC `cl.exe`) and **Linux** (`ubuntu-latest`, GCC), enforced by `tests/platform/test_ci_matrix.py::test_all_workflows_use_supported_runners` and `test_ci_jobs_cover_windows_and_linux`.

Residual CI gaps, honestly stated:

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
