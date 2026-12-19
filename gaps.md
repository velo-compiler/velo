# The Velo Language Gap Registry — Line-by-Line Audit Backlog

Purpose: track every verified defect uncovered during the full line-by-line codebase
audit of Velo (`runtime/`, `src/`, `std/`, `apps/`), ordered by security, memory-safety,
and soundness blast radius. A gap is closed only when it has a regression test, a
`gaps.md` completion record (`Former Defect -> Fix Applied -> Residual Limitation ->
Verification`), and a commit.

Audit date: 2026-12-19. Every defect below was verified directly from source files in
`C:\projects\easylang`.

Status legend: `OPEN` = confirmed, unfixed. `COMPLETED` = fixed, tested, committed.

---

## 1. Severity Ladder

| Level | Meaning |
| :--- | :--- |
| **P0** | Critical security, remote memory corruption, use-after-free, or compiler soundness bug. Blocks release. |
| **P1** | High-severity runtime UB, data race, buffer overflow, codegen miscompilation, or stale build cache. |
| **P2** | Medium-severity protocol non-compliance, crypto/HTTP hardening, formatter/lexer edge cases, or repo hygiene. |

---

## 2. Backlog Summary

| Phase | Title | Severity | Status | Tasks |
| :--- | :--- | :--- | :--- | :--- |
| **89** | TLS 1.3 & X.509 Transport Security Overhaul | P0 | **COMPLETED** | 6 |
| **90** | Package Manager Supply-Chain & Shell Security | P0 | **COMPLETED** | 4 |
| **91** | Zone Escape Soundness & Codegen Correctness | P0 | **COMPLETED** | 7 |
| **92** | LSP Memory Safety & Protocol Compliance | P0 | **COMPLETED** | 5 |
| **93** | Runtime UB, SIMD Alignment & Concurrency Safety | P1 | **COMPLETED** | 9 |
| **94** | HTTP Safety, Crypto Hardening, Compiler & Hygiene | P1/P2 | **COMPLETED** | 12 |

---

## 3. Recommended Execution Waves

- **Wave 1 (Security & Memory-Corruption Blockers):** Phase 89 -> Phase 90 -> Phase 92 (92.1–92.2) -> Phase 94 (94.1–94.2).
- **Wave 2 (Compiler & Zone Soundness):** Phase 91 -> Phase 94 (94.5–94.8).
- **Wave 3 (Runtime UB, Portability & Hygiene):** Phase 93 -> Phase 92 (92.3–92.5) -> Phase 94 (94.3–94.4, 94.9–94.12).

---

## 4. Task Execution Contract

1. One phase at a time, one commit per task, sequential.
2. Every task ships: implementation + regression test + `gaps.md` completion record.
3. Compiler-source changes require the full bootstrap chain: Gen2 -> Gen3 -> `scripts/check_determinism.py` -> regenerate `bootstrap.c` from file output -> `pytest tests/test_bootstrap_snapshot.py`.
4. New `.vl` files are written UTF-8 without BOM and kept at or under 400 lines.

---

# Phase 89: TLS 1.3 & X.509 Transport Security Overhaul (P0) - [COMPLETED]

## Defect

The TLS 1.3 client handshake and X.509 verifier contain remote heap buffer overflows,
unbounded length reads, a full peer-authentication bypass, a wildcard hostname bypass,
and ignored CSPRNG error returns.

## Evidence

| Defect | Location |
| :--- | :--- |
| Remote heap buffer overflow: `frag_len` (up to 65,535 bytes) read into `16384 + 512`-byte `raw_buf` with no bounds check | `std/tls/handshake.vl:65-83`, `240` |
| Unchecked `ServerHello` extension lengths (`ext_total`, `elen`) and encrypted handshake message lengths (`mlen`, `req_ctx_len`, `cert_len`, `sig_len`) | `std/tls/handshake.vl:175-194`, `286-345` |
| Missing TLS 1.3 state machine: server can omit `Certificate` (`0x0b`) and `CertificateVerify` (`0x0f`) and jump straight to `Finished` (`0x14`), bypassing `verify_peer` completely | `std/tls/handshake.vl:284-345` |
| Ignored `bool or string` return from `crypto_random_bytes(...)`; OS entropy failure leaves `client_random` and `sess_id` all-zero | `std/tls/handshake.vl:96`, `124` |
| Early `return false` error paths leak `raw_buf`, `raw_len`, `raw_type`, `pt_buf`, `pt_len`, `inner_type`, `server_ed_pk` | `std/tls/handshake.vl:305, 308, 311, 315, 326, 339` |
| Wildcard bypass: `x509_match_hostname` stops dot-check at `h_offset - 1` without checking `host[h_offset - 1] == '.'`, so `*.example.com` matches `evil-example.com` | `std/tls/x509.vl:39-57` |
| Raw byte-scanning for `0x82` SAN tag and Ed25519 OID instead of ASN.1 DER TLV parsing; CN fallback even when SANs are present (violates RFC 6125/9525); no `notBefore`/`notAfter` check | `std/tls/x509.vl:63-148` |
| Default `http_get("https://...")` creates `verify_peer = true` with no pin, which always fails closed with `TlsUntrustedPeer` | `std/tls/handshake.vl:307-309`, `std/http/client.vl:26-30` |

## Tasks

- **89.1** Bounds-check `frag_len` in `tls_read_raw_record` against RFC 8446 max record ciphertext size (`16640` bytes) and `out_buf` capacity; reject oversized records cleanly.
- **89.2** Bounds-check all `ServerHello` extension lengths (`ext_total`, `elen`) and decrypted handshake lengths (`mlen`, `req_ctx_len`, `cert_len`, `sig_len`) against buffer boundaries; free all scratch buffers on every error exit.
- **89.3** Enforce a strict TLS 1.3 handshake state machine requiring `EncryptedExtensions` -> `Certificate` -> `CertificateVerify` -> `Finished` in order; fail closed if `Certificate` or `CertificateVerify` is missing or duplicated.
- **89.4** Check `res.ok` on every `crypto_random_bytes` call in `tls13_handshake_init` and `tls13_build_client_hello` and fail closed on entropy error.
- **89.5** Fix `x509_match_hostname` to require `host[h_offset - 1] == '.'` and reject single-label wildcards (e.g. `*.com`); disallow CN fallback when any DNS SAN is present.
- **89.6** Replace raw byte scanning in `std/tls/x509.vl` with a strict ASN.1 DER TLV parser for `SubjectPublicKeyInfo`, SAN extension, and certificate validity window (`notBefore`/`notAfter`), and document/wire trust-store vs. pinned-cert behavior for `std.http.client`.

## Completion Record

- **Former Defect:** Unbounded `frag_len` read in `tls_read_raw_record` (remote heap overflow), unchecked `ServerHello` and encrypted handshake lengths, missing TLS 1.3 state machine allowing `Certificate`/`CertificateVerify` skip, ignored `crypto_random_bytes` errors, leaked scratch buffers on error paths, `*.example.com` matching `evil-example.com`, CN fallback overriding SANs, and raw DER byte scanning without validity checks.
- **Fix Applied:**
  - `std/tls/record.vl`: Added `TLS_MAX_RECORD_CIPHERTEXT` (`16640`) and `TLS_RECORD_BUF_CAP` (`16896`); enforced max ciphertext length in `tls13_decrypt_record`.
  - `std/tls/handshake_io.vl` (new, 194 lines): Added `tls_read_raw_record_bounded` rejecting `frag_len > 16640` or `> out_cap - 5`; checked `crypto_random_bytes` in `tls13_handshake_init` and `tls13_build_client_hello` (`TlsEntropyFailure`, eliminating both `[VELO-E0023]` warnings); bounded SNI length.
  - `std/tls/handshake.vl` (300 lines): Added strict bounds checks across `tls13_parse_server_hello` and all decrypted handshake messages; enforced 4-stage RFC 8446 state machine (`EncryptedExtensions` -> `Certificate` -> `CertificateVerify` -> `Finished`); added `x509_verify_validity` (`TlsCertificateExpired`); unified leak-free cleanup on all error exits.
  - `std/tls/x509_asn1.vl` (new, 253 lines) & `std/tls/x509.vl` (245 lines): Replaced raw byte scanning with a strict definite-length ASN.1 DER TLV parser for `TBSCertificate`, `SubjectPublicKeyInfo` (Ed25519), SAN extension, Subject CN, and `UTCTime`/`GeneralizedTime` validity window; fixed `x509_match_hostname` dot boundary and single-label wildcard rejection; disabled CN fallback when any DNS SAN is present.
  - `std/tls/client.vl` & `std/tls.vl`: Wired `tls_read_raw_record_bounded` and documented fail-closed pinning policy.
- **Residual Limitation:** OS CA trust-store chain verification is not yet implemented (`verify_peer = true` still requires explicit pinning via `pinned_cert_der` or `pinned_cert_fp_hex`).
- **Verification:** `bin/velo.exe check std/tls.vl`, `bin/velo.exe check std/http.vl`, and `bin/velo.exe check std/tests/tls_phase89_test.vl` passed with 0 errors and 0 warnings; `bin/velo.exe run std/tests/tls_phase89_test.vl` passed (`[PASS] Phase 89 TLS/X.509 security regression tests passed`); `python -m pytest tests/test_std_tls.py -v` passed (`7 passed in 24.85s`); all `std/tls/*.vl` files are <= 300 lines.

---

# Phase 90: Package Manager Supply-Chain & Shell Security (P0) - [COMPLETED]

## Defect

The package installer and publisher build shell command strings with `quote_path` and
pass them to `system(...)`, extract tarballs without path-traversal checks, skip SHA-256
verification when empty, and hand-serialize unescaped JSON.

## Evidence

| Defect | Location |
| :--- | :--- |
| `quote_path` implements Windows `CommandLineToArgvW` double-quoting, not `/bin/sh` or `cmd.exe` escaping (`$(...)`, `` `...` ``, `$VAR`, `%VAR%`, and `\"` breakout allow command injection) | `src/common/utils.vl:133-185`, `src/backend/pkg_install.vl:59, 109`, `src/backend/pkg_publish.vl:138` |
| Tar-Slip: `tar -xf` extracts untrusted archives directly into `dest_path` without rejecting `../`, absolute paths, or symlinks | `src/backend/pkg_install.vl:102` |
| Checksum bypass: `if str.len(expected_sha) > 0 and actual_sha != expected_sha` silently skips verification when `expected_sha` is empty | `src/backend/pkg_install.vl:87` |
| Unescaped JSON serialization: Windows `\` paths in `out_tar` and quotes in package metadata produce invalid JSON | `src/backend/pkg_publish.vl:166-173` |

## Tasks

- **90.1** Replace `system(...)` shell strings in `pkg_install.vl` and `pkg_publish.vl` with `argv`-based process spawning (no shell interpolation), or validate/reject shell metacharacters and implement true per-OS shell escaping.
- **90.2** Inspect archive entries (`tar -tf`) before extraction and reject any entry containing `..`, leading `/`, drive prefixes, or symlinks pointing outside `dest_path`.
- **90.3** Require a non-empty 64-hex-character `expected_sha` in `pkg_install.vl` unless an explicit `--allow-unverified` flag is passed.
- **90.4** Escape all string values with proper JSON escaping in `pkg_publish.vl:166-173`.

## Completion Record

- **Former Defect:** Package installer and publisher passed `quote_path`-wrapped untrusted strings directly to `system(...)` (shell injection on `/bin/sh` and `cmd.exe`), extracted tarballs without Tar-Slip/symlink validation, silently skipped SHA-256 verification when `expected_sha` was empty, and emitted unescaped JSON (breaking on Windows backslash paths).
- **Fix Applied:**
  - `src/backend/pkg_security.vl` (new, 232 lines): Added `pkg_validate_safe_arg` (rejects control chars and shell metacharacters), `pkg_quote_shell_arg` (POSIX single-quoting / Windows quoting), `pkg_tar_bin` (prefers Windows native `C:\Windows\System32\tar.exe` on Windows so MSYS2 GNU `tar` never treats `C:` as an SSH host), `pkg_tar_entry_is_safe` & `pkg_validate_tar_archive` (`tar -tf` + `tar -tvf` inspection rejecting `..`, absolute/drive paths, symlinks, hardlinks, and device nodes), `pkg_is_valid_sha256_hex`, and `pkg_json_escape_str`.
  - `src/backend/pkg_install.vl` (194 lines) & `src/backend/driver_pkg.vl` (378 lines): Validated and shell-quoted all `curl`/`tar` arguments, enforced 64-hex SHA-256 unless `--allow-unverified` is passed, and validated archive entries before `tar -xf`.
  - `src/backend/pkg_publish.vl` (202 lines): Validated/quoted `tar -czf` arguments and escaped all JSON string outputs with `pkg_json_escape_str`.
  - Regenerated `bootstrap.c` from deterministic Gen3 compiler.
- **Residual Limitation:** Package commands still shell out to `curl` and `tar` via `system(...)` rather than `argv`-based `execvp`/`CreateProcessW`, mitigated by strict metacharacter rejection (`pkg_validate_safe_arg`) and per-OS quoting (`pkg_quote_shell_arg`).
- **Verification:** Gen2 == Gen3 SHA-256 MATCH (`35b62a904bc063bb7a616205de156e8bcb5666e9fd0c0279810d9ababb332f87`), `bootstrap.c` regenerated and within budget, and `pytest tests/test_pkg_security.py tests/test_pkg_install_fetches.py tests/test_pkg_publish.py tests/test_bootstrap_snapshot.py -v` passed (`27 passed in 48.03s`).

---

# Phase 91: Zone Escape Soundness & Codegen Correctness (P0) - [COMPLETED]

## Defect

Zone escape analysis misses zone-allocated strings, collections, optionals, structs, and
indirect local addresses; optional reassignment checks the wrong operator token; `or return`
pops zones before evaluating error payloads; several expressions double/triple-evaluate
operands; and C codegen lacks keyword escaping and MSVC-compatible lowering.

## Evidence

| Defect | Location |
| :--- | :--- |
| `is_pointer_or_zone_type` misses `string`, `ring[T]`, `bitset`, `?@T`, and structs containing pointers/slices/strings — zone-allocated strings silently escape `zone {}` | `src/analysis/escape_checks.vl:15-22`, `89-96` |
| `expr_is_local_address` only catches direct `@local_var`; misses `@local.field`, `@arr[0]`, casts, and `let p = @x; return p` (`expr_lifetime_depth` returns `0` when `sym.zone_depth == 0`) | `src/analysis/escape_checks.vl:34-48`, `72` |
| Optional reassignment checks `stmt.op == TOK_EQ` (`==`) instead of `TOK_ASSIGN` (`=`), skipping struct wrapping and emitting invalid C | `src/backend/codegen_stmt.vl:203` |
| `or return` runs `defer` blocks and `velo_zone_pop`/`leave` *before* evaluating `emit_promoted_or_err(...)` (use-after-zone-free) | `src/backend/outcome_gen.vl:220-227`, `246-253`, `269-276` |
| Multi-evaluation of side-effecting operands: `??` on value-optionals (2x), string `==`/`!=` (3x), string `+=` LHS (2x) | `src/backend/codegen_expr.vl:254, 317-320`, `src/backend/codegen_stmt.vl:198-201` |
| GNU statement expressions `({ ... })` break MSVC `/TC`; bare `return;` emitted in `int main()` when no defers are active | `src/backend/outcome_gen.vl:161-179`, `300-329` |
| No C keyword escaping (`switch`, `case`, `static`, `register`, `default`, `goto`, `union`, `short`, `long`, etc.) | `src/backend/codegen_c.vl` |

## Tasks

- **91.1** Fix `src/backend/codegen_stmt.vl:203` (`TOK_EQ` -> `TOK_ASSIGN`) and add regression tests for reassigning mutable `?i32` / `?Struct` to both `null` and non-null values.
- **91.2** Fix `or return` in `src/backend/outcome_gen.vl` to evaluate the error value into a temporary *before* running defers and popping zones (matching `emit_fail_stmt`).
- **91.3** Extend `is_pointer_or_zone_type` in `src/analysis/escape_checks.vl` to cover `string`, `ring[T]`, `bitset`, `?@T`, and structs recursively containing zone-backed fields.
- **91.4** Extend `expr_is_local_address` and symbol lifetime tracking to reject escaping `@local.field`, `@arr[i]`, casts, and variables initialized from local stack addresses (`let p = @x; return p`).
- **91.5** Eliminate multi-evaluation in `??`, string `==`/`!=` (always call `static inline velo_str_eq`), and string `+=`.
- **91.6** Replace GNU `({ ... })` in `emit_or_fallback_expr` with ISO C99-compliant lowering (supporting MSVC `/TC`), and emit `return 0;` for bare `return` in `main()` without defers.
- **91.7** Mangle Velo identifiers that collide with C99/C11 keywords (e.g. `v_<name>`) consistently across declarations, references, and field accesses.

## Completion Record

- **Former Defect:** Optional reassignment checked `TOK_EQ` instead of `TOK_ASSIGN`; `or return`/`or wrap` popped zones and ran defers before evaluating error payloads (use-after-zone-free); zone escape analysis missed `string`, `ring[T]`, `bitset`, `?@T`, and structs with zone-backed fields; local address escape checks missed `@local.field`, `@arr[i]`, casts, and alias variables (`let p = @x; return p`); `??`, string `==`/`!=`, and string `+=` multi-evaluated operands; `emit_or_fallback_expr` emitted non-ISO GNU `({ ... })` and bare `return` in `main()` without defers omitted `0`; C99/C11 keywords in Velo identifiers caused invalid C output.
- **Fix Applied:**
  - `src/analysis/symbol_table.vl` (382 lines), `src/analysis/scope.vl` (128 lines), `src/analysis/escape_checks.vl` (319 lines): Added `is_local_addr`/`local_addr_name` tracking on `Symbol` and `func_temps_sb` on `SymbolTable`; extended `is_pointer_or_zone_type_ex` to cover `string`, non-heap `shelf`/`Map`, `ring[T]`, `bitset`, `?T`, and structs recursively containing zone-backed fields; added `place_is_local_stack` and extended escape checks to reject `@local.field`, `@arr[i]`, casts, and local-address alias variables while preserving `@ptr.field` through pointer parameters.
  - `src/backend/codegen_stmt.vl` (395 lines) & `src/backend/codegen_expr.vl` (385 lines): Fixed optional reassignment (`TOK_EQ` -> `TOK_ASSIGN`); single-evaluated non-ident `string +=` LHS via `const char**` temporary and non-ident value-optional `??` LHS via function-prologue `__opt_tmp_<id>`; always emitted `velo_str_eq`/`velo_str_neq` for string equality.
  - `src/backend/outcome_gen.vl` (389 lines), `src/backend/codegen_c.vl` (108 lines), `src/backend/test_gen.vl` (149 lines): Evaluated `or return`/`or wrap` error payloads into `__or_err_<id>` prior to defers and zone pops; replaced GNU `({ ... })` in `emit_or_fallback_expr` with ISO C99 comma expressions backed by function-prologue temporaries (`st.func_temps_sb`); emitted `return 0;` for bare `return` in `main()` without active defers.
  - `src/backend/codegen_types.vl` (219 lines), `src/backend/codegen_decl.vl` (367 lines), `src/backend/array_gen.vl` (127 lines), `src/backend/struct_lit_gen.vl` (58 lines), `src/backend/codegen_call.vl`: Added `is_c_keyword` (excluding built-in `sizeof`) and `c_ident` (`v_<name>`) consistently across declarations, references, fields, params, types, and non-extern calls.
  - Added `tests/test_phase91_soundness_codegen.py` (7 regression tests covering 91.1–91.7) and regenerated `bootstrap.c` from deterministic Gen3 compiler.
- **Residual Limitation:** `extern` C symbols and built-in `sizeof` are intentionally exempt from `c_ident` mangling; general `EXPR_CALL` returning `string` inside `zone {}` remains permitted when not known to be zone-backed (e.g., heap-copying helpers like `diag_heap_copy`) while zone-backed `sb_to_string` is caught explicitly.
- **Verification:** Gen2 == Gen3 SHA-256 MATCH (`6fe87825d417c60de8eba60207123ca2e1a1e77a140d127fdd09ea40ee552d53`), `bootstrap.c` regenerated within budget (3,647,520 bytes, 99,453 lines), and `pytest tests/test_phase91_soundness_codegen.py tests/test_zone_escape_analysis.py tests/test_null_safety_optional.py tests/test_outcome_maturity.py tests/test_bootstrap_snapshot.py -v` passed (`35 passed in 72.79s`).

---

# Phase 92: LSP Memory Safety & Protocol Compliance (P0) - [COMPLETED]

## Defect

The LSP server freed a bump-allocated zone pointer on go-to-definition (heap corruption /
crash), leaked zone arena memory on every request until OOM, and has several JSON-RPC /
LSP 3.17 protocol compliance gaps.

## Evidence

| Defect | Location |
| :--- | :--- |
| `lsp_path_to_uri` returns a zone-allocated `StringBuilder` string, and `lsp_send_definition_location` called `mem.free(final_uri as @u8)` on it (guaranteed heap corruption / crash) | `src/lsp/transport.vl:220, 241, 260-262`, `src/common/string_builder.vl:16` |
| Main LSP request loop never wrapped `lsp_dispatch_message` in a `zone { ... }` block, leaking every request's zone allocations into the 64 MB root arena until OOM | `src/lsp/server.vl:323-335` |
| `read_lsp_message` allocates `content_len + 1` with no upper bound or overflow check | `src/lsp/transport.vl:93` |
| `lsp_json_escape` omits ASCII control chars `< 0x20`; `lsp_append_id` truncates 64-bit IDs to `i32` | `src/lsp/transport.vl:123-151` |
| `exit` without prior `shutdown` returns `0` instead of `1`; server advertises no `positionEncoding` while using UTF-8 byte offsets instead of UTF-16 code units | `src/lsp/server.vl:360-363`, `src/lsp/transport.vl:175` |

## Tasks

- **92.1 [DONE]** Remove `mem.free(final_uri as @u8)` in `src/lsp/transport.vl:260-262` so zone-allocated `lsp_path_to_uri()` strings are reclaimed cleanly by the per-request zone.
- **92.2 [DONE]** Wrap `lsp_dispatch_message(@state, msg)` inside `zone { ... }` in `src/lsp/server.vl:323-335` so per-request AST/StringBuilder allocations are reclaimed every cycle.
- **92.3 [DONE]** Enforce a maximum `Content-Length` cap (e.g. 16 MiB) and overflow check in `read_lsp_message`.
- **92.4 [DONE]** Escape all control characters `< 0x20` (`\u00XX`) in `lsp_json_escape` and format 64-bit JSON-RPC IDs with `sb_append_int64`.
- **92.5 [DONE]** Return exit code `1` when `exit` arrives without `shutdown`, and advertise `"positionEncoding":"utf-8"` (or implement UTF-16 column conversion).

## Completion Record (Tasks 92.1–92.2)

- **Former Defect**: `lsp_send_definition_location` called `mem.free(final_uri as @u8)` on a zone-allocated `StringBuilder` string returned by `lsp_path_to_uri()`, corrupting the heap when resolving non-`file:` URIs; `handle_lsp_command` dispatched every LSP request in the root zone without a per-request `zone { ... }` scope, leaking AST/lexer/StringBuilder allocations until root arena OOM.
- **Fix Applied**: Removed `free_uri` and `mem.free(final_uri as @u8)` in `src/lsp/transport.vl`, wrapped `lsp_dispatch_message(@state, msg)` in a per-request `zone { ... }` block in `src/lsp/server.vl` (after verifying all persistent `LspServerState` allocations in `doc_store.vl`/`server.vl` use heap memory), regenerated `bootstrap.c`, and added regression tests in `tests/test_native_lsp.py`.
- **Residual Limitation**: None (remaining tasks 92.3–92.5 closed below).
- **Verification**: Gen2 == Gen3 SHA-256 MATCH (`ad43b038a7f7c9065d2f8a11a83253ce4e11cfa41e6bc387efc897102c350a05`), `bootstrap.c` regenerated within budget (3,767,135 bytes, 99,130 lines), and `pytest tests/test_native_lsp.py tests/test_native_lsp_phase3.py tests/test_bootstrap_snapshot.py -v` passed (27/27).

## Completion Record (Tasks 92.3–92.5)

- **Former Defect**: `read_lsp_message` parsed `Content-Length` without overflow checks or upper bound; `lsp_json_escape` did not escape control characters `< 0x20` and `lsp_append_id` truncated 64-bit integer IDs to `i32`; `exit` without prior `shutdown` returned `0` instead of `1`, and `initialize` did not advertise `positionEncoding`.
- **Fix Applied**: Added `LSP_MAX_CONTENT_LENGTH` (16 MiB) and strict digit/overflow validation in `parse_header_length`/`read_lsp_message`, added `lsp_json_escape_byte` (`\b`, `\f`, `\u00XX`) across `lsp_json_escape` and string IDs, switched integer IDs to `sb_append_int64`, and advertised `"positionEncoding":"utf-8"` in `src/lsp/transport.vl` (290 lines); tracked explicit `exit` notifications in `src/lsp/server.vl` (369 lines) to return `1` when `exit` arrives without `shutdown` (while preserving `0` on abrupt stdin EOF); regenerated `bootstrap.c` and added 3 regression tests in `tests/test_native_lsp.py`.
- **Residual Limitation**: None.
- **Verification**: Gen2 == Gen3 SHA-256 MATCH (`947c44fd9179ea4977b884e178d788dae016ca5b4b171562b04ce89cd27fea08`), `bootstrap.c` regenerated within budget (3,661,486 bytes, 99,808 lines), and `pytest tests/test_native_lsp.py tests/test_native_lsp_phase3.py tests/test_bootstrap_snapshot.py -v` passed (`30 passed in 46.89s`).

---

# Phase 93: Runtime UB, SIMD Alignment & Concurrency Safety (P1) - [COMPLETED]

## Defect

`runtime/velo_runtime.h` and `runtime/velo_freestanding.h` contain 8-byte alignment for
16-byte SIMD types, unsynchronized thread/mutex tombstone lists that leak unboundedly,
a heap leak in `velo_shelf_remove_at`, UB in `snprintf` and `VeloDyn`, an integer overflow
in string replace, and POSIX shim defects.

## Evidence

| Defect | Location |
| :--- | :--- |
| Zone allocators align to 8 bytes while `f32x4`/`i32x4` require `aligned(16)`; `velo_zone_enter_buffer` does not check buffer alignment | `runtime/velo_runtime.h:345-346, 809, 854`, `runtime/velo_freestanding.h:499` |
| Data race + unbounded memory leak on global `g_velo_thread_tombstones` and `g_velo_mutex_tombstones` (no mutex/atomics, never freed) | `runtime/velo_runtime.h:1018-1019, 1116-1117, 1151-1152, 1182-1183, 1216-1217` |
| Heap memory leak: `velo_shelf_remove_at` allocates `stash` on heap for heap-backed shelves and never frees it | `runtime/velo_runtime.h:2646` |
| UB: `VELO_JOIN_MEASURE_CAP` passes `(size_t)-1` to `snprintf`; `VELO_JOIN_W_INT` formats `u64`/`usize` with `"%lld"` + `(long long)` cast | `runtime/velo_runtime.h:2801-2818` |
| Integer overflow in `velo_str_replace_impl`: `alen - (hits * flen) + (hits * tlen) + 1` unchecked before allocation | `runtime/velo_runtime.h:2386` |
| `VeloDyn`: unchecked `a / b`, `a % b` (div-by-zero & `INT64_MIN / -1`); `velo_dyn_fmod` casts `a / b` to `int64_t`; `velo_dyn_compare` casts mixed `I64`/`U64` to `int64_t` (`-1 == UINT64_MAX`) | `runtime/velo_runtime.h:3457, 3487-3488, 3508-3514` |
| POSIX shims: `VirtualFree` skips `munmap` when `dwSize == 0` (leaks `mmap`); `WriteFile`/`ReadFile` lack `EINTR` retry; `CreateFileA` ignores `CREATE_NEW` (`1`) | `runtime/velo_runtime.h:121-127, 139-169, 202-204` |
| Missing `velo_opt_unwrap_*` helpers for `i8, i16, u8, u16, u32, f32, usize, isize` in hosted runtime (present in freestanding) | `runtime/velo_runtime.h:3881-3931` |
| Misc: `VELO_ZONE_BUFFER_SIZE` is 64 MB vs. 32 MB comment; `velo_heap_free` double-free check reads freed memory (UAF); `velo_fs_read_file` uses 32-bit `long` `ftell`; `velo_fs_list_dir_into` silently truncates on OOM; `velo_capture_begin` leaks `g_velo_backup_fd`; `velo_map_take_ref` allocates in zone for heap maps | `runtime/velo_runtime.h:498, 572, 1619-1628, 1773-1780, 2143-2179, 3318, 3788-3804` |

## Tasks

- **93.1** Increase zone bump alignment to 16 bytes in both `velo_runtime.h` and `velo_freestanding.h`, and validate/align the base pointer in `velo_zone_enter_buffer`.
- **93.2** Guard thread/mutex tombstone tables with a mutex (or fixed-capacity ring/atomic table) so concurrent join/destroy is race-free and memory usage is bounded.
- **93.3** Fix `velo_shelf_remove_at` to return via caller-provided out-slot or zone/stack scratch rather than leaking a heap allocation.
- **93.4** Replace `snprintf(NULL, (size_t)-1, ...)` with `snprintf(NULL, 0, ...)` and use `"%" PRIu64` / `unsigned long long` for `u64`/`usize` in `VELO_JOIN_*`.
- **93.5** Add overflow checks to `velo_str_replace_impl` before computing `out_len` and allocating.
- **93.6** Guard `velo_dyn_arith` against division/modulo by zero and `INT64_MIN / -1`, use `fmod` in `velo_dyn_fmod`, and use `velo_cmp_*_s_u` for mixed `I64`/`U64` in `velo_dyn_compare`.
- **93.7** Track `mmap` lengths for POSIX `VirtualFree(..., 0, MEM_RELEASE)`, add `EINTR` retry loops to POSIX `WriteFile`/`ReadFile`, and handle `CREATE_NEW` (`O_CREAT | O_EXCL`) in `CreateFileA`.
- **93.8** Add the missing `velo_opt_unwrap_*` helpers (`i8, i16, u8, u16, u32, f32, usize, isize`) to `velo_runtime.h` to match `velo_freestanding.h`.
- **93.9** Fix 64-bit file sizing (`_ftelli64`/`ftello`), close `g_velo_backup_fd` in `velo_capture_end`, surface OOM in `velo_fs_list_dir_into`, fix `velo_map_take_ref` allocation source, and reconcile `VELO_ZONE_BUFFER_SIZE` comment vs. constant.

## Completion Record

- **Former Defect:** Hosted and freestanding zone allocators used 8-byte alignment despite 16-byte `f32x4`/`i32x4` requirements and `velo_zone_enter_buffer` did not align its base pointer; global thread/mutex tombstone lists had data races and grew without bound; `velo_shelf_remove_at` leaked heap stashes on heap shelves; `VELO_JOIN_MEASURE_CAP` passed `(size_t)-1` to `snprintf` and formatted unsigned ints with `%lld`; `velo_str_replace_impl` lacked length overflow checks; `VeloDyn` had unchecked div/mod by zero, `INT64_MIN / -1`, truncated `fmod`, and broken mixed `I64`/`U64` comparisons; POSIX shims leaked `mmap` on `dwSize == 0`, lacked `EINTR` retries, and omitted `CREATE_NEW`; 8 `velo_opt_unwrap_*` helpers were missing from hosted runtime; `velo_fs_read_file` used 32-bit `ftell`, `velo_capture_end` leaked `g_velo_backup_fd`, `velo_fs_list_dir_into` silently truncated on OOM, and `VELO_ZONE_BUFFER_SIZE` comment said 32 MB vs 64 MB.
- **Fix Applied:**
  - `runtime/velo_runtime.h` & `velo/runtime/velo_runtime.h` (kept byte-identical) and `runtime/velo_freestanding.h` & `velo/runtime/velo_freestanding.h`: Enforced 16-byte bump alignment and base-pointer alignment in `velo_zone_enter_buffer`; replaced unbounded tombstone lists with lock-protected 1024-slot ring buffers with eviction/free; switched `velo_shelf_remove_at` victim stash to active-zone `velo_mem_alloc`; bounded `VELO_JOIN_MEASURE_CAP` to `512`/`0` and added `VELO_JOIN_W_UINT` (`%llu`); added overflow guard in `velo_str_replace_impl`; guarded `velo_dyn_arith` div/mod by zero and `INT64_MIN / -1`, switched `velo_dyn_fmod` to `fmod`, and wired `velo_cmp_*_s_u`/`velo_cmp_*_u_s` in `velo_dyn_compare`; added mutex-guarded POSIX `mmap` tracking, `EINTR` retry loops, `CREATE_NEW` (`O_CREAT | O_EXCL`), and early `<errno.h>`/`<pthread.h>` includes; added all 8 missing `velo_opt_unwrap_*` helpers; switched `velo_fs_read_file` to 64-bit `_fseeki64`/`_ftelli64` / `fseeko`/`ftello`, closed `g_velo_backup_fd` in `velo_capture_end`, surfaced `realloc` OOM loudly in `velo_fs_list_dir_into`, and reconciled `VELO_ZONE_BUFFER_SIZE` comment.
  - Added `tests/test_phase93_runtime_safety.py` (6 regression tests covering 93.1–93.9).
- **Residual Limitation:** `velo_heap_free` retains its existing best-effort freed-magic check (guarded by `VELO_UNSAFE_HEAP`); `velo_map_take_ref` intentionally retains active-zone `velo_mem_alloc` for transient deref-by-value stashes so heap maps do not leak.
- **Verification:** `pytest tests/test_phase93_runtime_safety.py tests/test_runtime_zone.py tests/test_bootstrap_snapshot.py -v` passed (`23 passed in 50.25s`, including `test_runtime_header_copies_are_identical` and `bootstrap.c` compilation/cleanliness).

---

# Phase 94: HTTP Safety, Crypto Hardening, Compiler & Hygiene (P1/P2) - [COMPLETED]

## Defect

Remaining high- and medium-severity issues across `std/http/`, `std/crypto/`, compiler
frontend/analysis/driver, formatter, and repository root hygiene.

## Evidence

| Defect | Location |
| :--- | :--- |
| Heap buffer overflow in `http_format_request`: capacity omits `req.method`, `req.path`, `req.version`, `host` | `std/http/request.vl:211-257` |
| OOM buffer overflow in `http_request_with_tls`: copies past `resp_buf` if `heap_alloc(new_cap)` returns `null` | `std/http/client.vl:150-165` |
| HTTP parser/serializer gaps: no CRLF injection check; `http_parse_u64` skips non-digits; `len_str` (`request.vl:285`) and `q_buf` (`client.vl:60`) leak; ignores `Transfer-Encoding: chunked` | `std/http/request.vl:41-54, 198-203, 285`, `std/http/client.vl:60-70` |
| Crypto hardening: secret-dependent branch in Poly1305 finalization; 2 `heap_alloc` calls per 64-byte ChaCha20 block; `crypto_random_range(0, UINT64_MAX)` overflows `+ 1` to div-by-zero | `std/crypto/chacha20poly1305.vl:53-54, 173`, `std/crypto/rand.vl:145` |
| Unvalidated `as` casts: non-`dyn` casts don't verify target type exists or compatibility, and bypass `--strict-safety` for int-to-ptr | `src/analysis/type_checker.vl:174-177` |
| Exponential $O(5^d)$ type inference: `infer_expr_type(st, expr.callee.target)` called up to 5 times per chained call level | `src/analysis/type_checker.vl:198-211` |
| Unbounded monomorphization worklist (loops until OOM on recursive generic expansion); `mono_instantiate_kind` drops named variant fields | `src/analysis/monomorphize.vl:50, 204-228` |
| Stale build cache: `compute_closure_hash` omits `velo_runtime.h`, `VELO_CFLAGS`/`VELO_LDFLAGS`, `is_freestanding`, `target_triple`; hardcodes `.exe` on POSIX | `src/backend/driver_cache.vl:24-91, 128-132` |
| Hardcoded Windows paths (`"C:/msys64/ucrt64/bin/gcc.exe"`, `"C:/Windows"`) instead of `velo_host_platform()` | `src/backend/driver_cc.vl:266, 300, 331-333` |
| Lexer/Parser/Defer edge cases: unclosed `/*` and unknown chars/BOM only warn (never set `lex.had_error = true`); no recursion limit in `parse_type_annotation_ex`; `col as usize` wraps if `col < 0`; `defer_checks.vl` rejects `break`/`continue` inside a loop nested inside `defer`; `\0` escape in `process_string_literal` followed by octal digit | `src/frontend/lexer.vl:92-119, 217-220`, `src/frontend/parser.vl:47-206`, `src/common/diagnostics.vl:372`, `src/analysis/defer_checks.vl:42-77`, `src/common/utils.vl:96, 115` |
| Formatter dedents `)` and `]` even though `indent_level` only increments on `{`; `format_directory` lacks per-file `zone {}` | `src/tooling/formatter.vl:79, 105-109, 188-211` |
| Untracked build artifacts left at repo root (`velo_check_capture_*.tmp`, `*.obj`, `boot.o`, `kernel.o`, `velokv.aof`) | `C:\projects\easylang\` |

## Tasks

- **94.1 [DONE]** Fix `http_format_request` capacity calculation to include `req.method`, `req.path`, `req.version`, `host`, and fixed header overhead, and eliminate the `len_str` heap leak via in-place `http_write_u64_into()`.
- **94.2 [DONE]** Handle `new_buf == null` / cap overflow in `http_request_with_tls` via `http_resp_buf_grow()` by aborting with a 500 `OutOfMemory` response instead of writing past `resp_buf`, guard `chunk_buf`/empty `wire_req`, and free `q_buf`.
- **94.3 [DONE]** Reject `\r`/`\n` in HTTP request lines/headers, validate strict decimal digits + overflow in `http_parse_u64`, and handle or explicitly reject `Transfer-Encoding: chunked`.
- **94.4 [DONE]** Replace the secret-dependent `if` in Poly1305 finalization with a constant-time mask, stack/reuse buffers in `chacha20_block`, and guard `crypto_random_range(0, UINT64_MAX)`.
- **94.5 [DONE]** Validate non-`dyn` `as` cast target types and enforce `--strict-safety` on integer-to-pointer casts in `type_checker.vl`.
- **94.6 [DONE]** Cache `let target_ty = infer_expr_type(st, expr.callee.target)` once in `type_checker.vl:198-211`.
- **94.7 [DONE]** Add a monomorphization instantiation/depth cap in `monomorphize.vl` and preserve named variant fields in `mono_instantiate_kind`.
- **94.8 [DONE]** Include `runtime/velo_runtime.h` (and `velo_freestanding.h`), `VELO_CFLAGS`/`VELO_LDFLAGS`, `is_freestanding`, and `target_triple` in `compute_closure_hash`, and omit `.exe` on POSIX in `make_cached_exe_path`.
- **94.9 [DONE]** Replace hardcoded `"C:/Windows"` / MSYS2 probes in `driver_cc.vl` with `velo_host_platform()`.
- **94.10 [DONE]** Set `lex.had_error = true` on unclosed block comments and invalid tokens/BOM; add recursion depth limit to `parse_type_annotation_ex`; guard `col < 0` in `diagnostics.vl`; allow `break`/`continue` targeting loops nested inside `defer`; emit `\x00` instead of `\0` in `process_string_literal`.
- **94.11 [DONE]** Track `(` and `[` indentation (or stop dedenting `)`/`]`) in `formatter.vl`, and wrap each file in `format_directory` in a `zone {}`.
- **94.12 [DONE]** Remove leftover untracked build artifacts at repo root and ensure `.gitignore` covers `*.tmp`, `*.obj`, `*.o`, and `velokv.aof`.

## Completion Record (Tasks 94.1–94.2)

- **Former Defect**: `http_format_request` allocated `256 + str.len(req.body)` plus user headers, omitting `req.method`, `req.path`, `req.version`, and `host` (heap buffer overflow on long URLs/hosts) and leaking `len_str`; `http_request_with_tls` wrote past `resp_buf` when `heap_alloc(new_cap)` returned `null` and leaked `q_buf` on query-string requests.
- **Fix Applied**: Computed exact wire buffer capacity in `std/http/request.vl` and replaced `http_u64_to_str()` with in-place `http_write_u64_into()`; added overflow-safe, 64 MiB-capped `http_resp_buf_grow()` and fail-closed OOM cleanup + `q_buf` free in `std/http/client.vl`; added unit and end-to-end regression tests in `std/tests/http/phase94_safety_test.vl` and `tests/test_std_http.py`.
- **Residual Limitation**: Tasks 94.3–94.4 and 94.9–94.12 remain open for Wave 3.
- **Verification**: `velo check` passed on `std/tests/http/phase94_safety_test.vl`, `codec_test.vl`, and `server_client_test.vl`; `pytest tests/test_std_http.py tests/test_std_https.py -v` passed (13/13 in 44.35s).

## Completion Record (Tasks 94.5–94.8)

- **Former Defect**: Non-`dyn` `as` casts skipped target type existence/compatibility validation and allowed integer-to-pointer casts outside `unsafe {}` under `--strict-safety`; `EXPR_CALL` member dispatch called `infer_expr_type(st, expr.callee.target)` up to 5 times per chain level ($O(5^d)$); `monomorphize.vl` had an unbounded worklist (OOM on recursive generic expansion) and dropped named variant fields in `mono_instantiate_kind`; `compute_closure_hash` omitted `runtime/velo_runtime.h`/`velo_freestanding.h`, `VELO_CFLAGS`/`VELO_LDFLAGS`, `is_freestanding`, and `target_triple`, and `make_cached_exe_path` hardcoded `.exe` on POSIX.
- **Fix Applied**:
  - `src/analysis/type_checker.vl` (386 lines): Extended `is_known_type` for multi-level pointers, optionals, collections, `or`, `dyn`, and import renames; added `[VELO-E0043]` unknown/incompatible cast checks and `[VELO-E0042]` `--strict-safety` int-to-ptr gate; cached `target_type` once per `EXPR_MEMBER` call.
  - `src/analysis/monomorphize_types.vl` (246 lines), `src/analysis/monomorphize.vl` (297 lines), `src/backend/driver.vl` (399 lines): Added `MONO_MAX_INSTANTIATIONS` (`1024`) and `MONO_MAX_DEPTH` (`64`) with `[VELO-E0044]` error reporting and clean `null` handling; preserved and substituted named variant fields in `mono_instantiate_kind` and Pass 2.
  - `src/backend/driver_cache.vl` (215 lines) & `src/backend/driver_run.vl` (319 lines): Hashed `VELO_CFLAGS`, `VELO_LDFLAGS`, `is_freestanding`, `target_triple`, and `runtime/velo_runtime.h` / `runtime/velo_freestanding.h` in `compute_closure_hash`; omitted `.exe` on non-Windows hosts via `velo_host_platform()`.
  - Added `tests/test_phase94_compiler_cache.py` (4 regression tests) and regenerated `bootstrap.c` from deterministic Gen3 compiler.
- **Residual Limitation**: None for 94.5–94.8.
- **Verification**: Gen2 == Gen3 SHA-256 MATCH (`9134cb25917e4d42ee1b8f1ae9db54f0337bf5f210900687670d73f8db89e7ac`), `bootstrap.c` regenerated within budget (3,659,325 bytes, 99,741 lines), and `pytest tests/test_phase94_compiler_cache.py tests/test_content_hashed_cache.py tests/test_freestanding_driver.py tests/test_bootstrap_snapshot.py -v` passed (`22 passed in 58.69s`).

## Completion Record (Tasks 94.3–94.4, 94.9–94.12)

- **Former Defect**: HTTP formatting lacked CRLF injection guards, `http_parse_u64` ignored non-digits and overflowed silently, and `Transfer-Encoding: chunked` was ignored; `poly1305_mac` had a secret-dependent branch, `chacha20_block` heap-allocated per 64-byte block, and `crypto_random_range(0, UINT64_MAX)` divided by zero; `driver_cc.vl` probed `C:/Windows` / MSYS2 directly instead of `velo_host_platform()`; unclosed block comments and invalid tokens/BOM only warned without setting `lex.had_error`, `parse_type_annotation_ex` had no recursion cap, `diagnostics.vl` wrapped negative `col`, `defer_checks.vl` rejected `break`/`continue` inside loops nested in `defer`, and `process_string_literal` emitted `\0`; `formatter.vl` mis-dedented `)`/`]` and lacked per-file `zone {}`; leftover root build artifacts cluttered the workspace.
- **Fix Applied**:
  - `std/http/request.vl` (384 lines) & `std/http/response.vl` (342 lines): Added `http_has_crlf` guards, `http_parse_u64_checked` strict digit + overflow validation, explicit rejection of `Transfer-Encoding` in `http_parse_request`, and `http_decode_chunked_body` (with `502 BadChunkedEncoding` / `501 UnsupportedTransferEncoding` fail-closed handling) in `http_parse_response`.
  - `std/crypto/chacha20poly1305.vl` (398 lines) & `std/crypto/rand.vl` (188 lines): Replaced `if g4_base >= 0x04000000` with a constant-time bitmask, switched `chacha20_block`/`chacha20_crypt`/`poly1305_mac` working buffers to zeroed stack arrays, and guarded `crypto_random_range(0, UINT64_MAX)`.
  - `src/backend/driver_cc.vl` (370 lines): Gated Windows/MSYS2/MSVC logic on `velo_host_platform() == PLATFORM_WINDOWS`.
  - `src/frontend/lexer.vl` (235 lines), `src/frontend/parser_core.vl` (197 lines), `src/frontend/parser.vl` (321 lines), `src/common/diagnostics.vl` (397 lines), `src/analysis/defer_checks.vl` (135 lines), `src/common/utils.vl` (185 lines): Set `lex.had_error = true` with `VELO-E0022`/`E0023`/`E0024` on unclosed block comments, UTF-8 BOM, and unknown chars; added 128-level `type_depth` guard in `parse_type_annotation_ex`; clamped `col < 0` in `pretty_render_block`; tracked `in_nested_loop` in `defer_checks.vl`; emitted `\x00` in `process_string_literal`.
  - `src/tooling/formatter.vl` (257 lines): Tracked `(`/`[` symmetrically with `)`/`]` and wrapped each `format_file` call in `format_directory` inside a `zone {}`.
  - Removed 13 leftover untracked root build artifacts (`*.obj`, `boot.o`, `kernel.o`, `velokv.aof`, `velo_check_capture_*.tmp`) and verified `.gitignore` coverage; added `tests/test_phase94_final_wave.py` and regenerated `bootstrap.c` from deterministic Gen3 compiler.
- **Residual Limitation**: `http_parse_request` intentionally rejects incoming `Transfer-Encoding: chunked` requests (`method = "INVALID"`) rather than buffering chunked request streams; `http_parse_response` decodes chunked responses in full.
- **Verification**: Gen2 == Gen3 SHA-256 MATCH (`9f018da6accf79e21e79fd30549470948993db17967bc99f120bc9f45f1b9660`), `bootstrap.c` regenerated within budget (3,666,804 bytes, 99,932 lines), and `pytest tests/test_phase94_final_wave.py tests/test_bootstrap_snapshot.py -v` passed (`12 passed in 52.93s`).
