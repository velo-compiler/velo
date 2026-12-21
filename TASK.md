# Velo Language & Standard Library Strengthening — Task Plan

> **Focus:** Deepen, unify, and harden Velo's **existing** compiler features and `std/` library on today's Stage-2 compiler (no release/publishing steps; complementary to `docs/ZONE_IDENTITY.md` and `docs/FUTURE_GOALS.md`).
>
> **Verification Rule for Every Task:**
> - Every modified `.vl` file must stay under 400 lines (`python scripts/count_lines.py`) and pass `velo fmt --check`.
> - Every task must ship with dedicated unit/integration tests passing on **both Windows (GCC + MSVC) and Linux (GCC)**.

---

## Track 1: Unify `std/` Around Structured `T or Error`

Currently only `std/fs/try_ops.vl` and `std/os/try_ops.vl` expose composable `T or Error` (`std.error.Error`) APIs. Unify the rest of `std/` so `or return` and `or wrap` compose cleanly end-to-end across I/O, networking, parsing, and encoding.

- [x] **T1.1 — Expand `ErrorKind` taxonomy in `std/error.vl`**
  - **Files:** `std/error.vl`, `tests/tooling/test_rust_error_system.py`
  - **Scope:** Ensure `ErrorKind` covers `Network`, `Tls`, `Timeout`, `Parse`, `InvalidInput`, `NotFound`, `PermissionDenied`, `Overflow`, and `Unsupported`, with consistent `error_kind_name()` formatting.
  - **Acceptance:** All new kinds construct, format, and wrap cleanly via `or wrap`.

- [x] **T1.2 — Add `std/net/try_ops.vl` (`T or Error` networking APIs)**
  - **Files:** `std/net/try_ops.vl`, `std/net.vl`, `tests/stdlib/test_std_net.py`
  - **Scope:** Add `tcp_try_listen`, `tcp_try_accept`, `tcp_try_connect`, `tcp_try_read`, `tcp_try_write`, `udp_try_bind`, and `dns_try_resolve` returning structured `T or Error` (`ErrorKind.Network` / `ErrorKind.Timeout`).
  - **Acceptance:** Connection refusal, invalid address, and DNS failure produce typed `Error` values composable with `or wrap`.

- [x] **T1.3 — Add `std/http/try_ops.vl` & `std/tls/try_ops.vl`**
  - **Files:** `std/http/try_ops.vl`, `std/http.vl`, `std/tls/try_ops.vl`, `std/tls.vl`, `tests/stdlib/test_std_http.py`, `tests/stdlib/test_std_tls.py`
  - **Scope:** Add `http_try_get`, `http_try_post`, `http_try_request`, `http_try_parse_request`, `http_try_parse_response`, and `tls_try_connect` returning `T or Error`.
  - **Acceptance:** Malformed HTTP responses, bad status lines, and TLS handshake failures return typed `Error` with context.

- [x] **T1.4 — Add `T or Error` companions for `std/json`, `std/csv`, `std/url`, `std/uuid`, `std/encoding`, and `std/fmt`**
  - **Files:** `std/json/parser.vl`, `std/csv/`, `std/url/parse.vl`, `std/uuid/parse.vl`, `std/encoding/base64.vl`, `std/encoding/hex.vl`, `std/fmt/atoi.vl`
  - **Scope:** Add `json_try_parse`, `csv_try_parse`, `url_try_parse`, `uuid_try_parse`, `base64_try_decode`, `hex_try_decode`, and `parse_try_i64` / `parse_try_u64` / `parse_try_f64` returning `T or Error` (`ErrorKind.Parse` / `ErrorKind.Overflow`).
  - **Acceptance:** End-to-end test chaining `fs_try_read_file -> json_try_parse -> url_try_parse` using `or return` / `or wrap` with zero manual null checks.

---

## Track 2: Harden `std.http` & `std.net` for Real Server Workloads

Upgrade `std.net` and `std.http` from basic request/response helpers into resilient, production-capable server and client primitives.

- [x] **T2.1 — Socket options & clean shutdown in `std/net`**
  - **Files:** `std/net/socket_linux.vl`, `std/net/socket_windows.vl`, `std/net/socket_macos.vl`, `std/net/tcp.vl`, `tests/stdlib/test_std_net.py`
  - **Scope:** Expose `tcp_set_nodelay(sock, bool)`, `tcp_set_reuseaddr(sock, bool)`, `tcp_set_read_timeout(sock, ms)`, `tcp_set_write_timeout(sock, ms)`, and `tcp_shutdown_write(sock)`.
  - **Acceptance:** Read timeout test verifies a stalled peer times out cleanly with `ErrorKind.Timeout` on both Windows and Linux.

- [x] **T2.2 — IPv6 (`AF_INET6`) support in `std/net`**
  - **Files:** `std/net/addr.vl`, `std/net/types_*.vl`, `std/net/socket_*.vl`, `std/net/dns_*.vl`, `tests/stdlib/test_std_net.py`
  - **Scope:** Support IPv6 address parsing (`::1`, `[::1]:8080`), dual-stack/IPv6 TCP listen & connect, and `AAAA` DNS resolution.
  - **Acceptance:** Loopback IPv6 (`[::1]`) listen/connect/echo test passes on Linux and Windows.

- [x] **T2.3 — HTTP/1.1 keep-alive & chunked transfer encoding in `std/http`**
  - **Files:** `std/http/request.vl`, `std/http/response.vl`, `std/http/server.vl`, `std/http/client.vl`, `tests/stdlib/test_std_http.py`
  - **Scope:** Support `Transfer-Encoding: chunked` decoding (requests + responses) and encoding, plus `Connection: keep-alive` connection reuse across multiple requests on one TCP stream.
  - **Acceptance:** Client sends 3 sequential HTTP/1.1 requests over one persistent connection and exchanges chunked bodies cleanly.

- [x] **T2.4 — Request limits, timeouts, query/form parsing, and lightweight router in `std/http`**
  - **Files:** `std/http/router.vl` (new), `std/http/url.vl`, `std/http/server.vl`, `std/http.vl`, `tests/stdlib/test_std_http.py`
  - **Scope:**
    - Enforce configurable `max_header_bytes` (default 16 KB) and `max_body_bytes` (default 10 MB), returning `413 Payload Too Large` / `431 Request Header Fields Too Large` instead of OOMing.
    - Add percent-decoded query-string and `application/x-www-form-urlencoded` parsing.
    - Add a zero-regex path router supporting static routes and named params (`/users/:id/posts/:pid`).
  - **Acceptance:** Oversized headers/bodies return 431/413 cleanly; router extracts `:id` and query parameters accurately.

---

## Track 3: Battle-Test `std.json`, `std.csv`, `std.patt`, & Parsers on Adversarial Inputs

Guarantee that every parser in `std/` is memory-safe, stack-safe, and spec-compliant under malformed or hostile input.

- [x] **T3.1 — Harden `std/json` (depth limits, surrogate pairs, pretty-printing)**
  - **Files:** `std/json/parser.vl`, `std/json/unescape.vl`, `std/json/writer.vl`, `tests/stdlib/test_std_json.py`
  - **Scope:**
    - Enforce a configurable max nesting depth (default `128`) so `[[[[...` returns a clean parse error instead of overflowing the C stack.
    - Handle UTF-16 surrogate pairs (`\uD83D\uDE00` -> 4-byte UTF-8) and reject lone surrogates / invalid escapes / trailing garbage.
    - Add `json_write_pretty(doc, indent_spaces)` to `std/json/writer.vl`.
  - **Acceptance:** Deep-nesting (10,000 `[`), truncated strings, surrogate pairs, and pretty-print round-trip tests all pass.

- [x] **T3.2 — Harden `std/csv` (RFC 4180 compliance & streaming reader)**
  - **Files:** `std/csv/`, `tests/stdlib/test_std_csv.py`
  - **Scope:** Verify/fix quoted multiline fields, escaped double-quotes (`""`), CRLF vs LF line endings, custom delimiters (`\t`, `;`), and add a streaming row-by-row reader that doesn't load entire files into memory.
  - **Acceptance:** RFC 4180 edge-case corpus passes without truncation or allocation spikes.

- [x] **T3.3 — Adversarial fuzz & sanitizer corpus for `std/` parsers**
  - **Files:** `tests/tooling/test_stdlib_fuzz_corpus.py` (new)
  - **Scope:** Build a deterministic malformed-input regression corpus covering `std.json`, `std.http`, `std.url`, `std.csv`, `std.compress`, `std.encoding`, and `std.patt` (empty inputs, truncated headers, invalid UTF-8, huge lengths, pathological regex patterns).
  - **Acceptance:** Zero crashes, zero panics, and clean pass under Linux `scripts/bootstrap_sanitized.sh` (ASan + UBSan).

---

## Track 4: Fill Everyday Gaps in `std.fs`, `std.os`, `std.coll`, & `std.str`

Close the small daily friction points that show up immediately when writing real CLI tools, build scripts, and Linux/Windows services.

- [x] **T4.1 — Filesystem helpers in `std/fs`**
  - **Files:** `std/fs/ops.vl`, `std/fs/dir.vl`, `std/fs/try_ops.vl`, `tests/stdlib/test_std_fs.py`
  - **Scope:** Add `fs_mkdir_all(path)` (recursive directory creation), `fs_remove_all(path)` (recursive delete), `fs_walk_dir(path, callback)`, `fs_write_atomic(path, data)` (write temp sibling + rename), and `fs_temp_dir(arena)`.
  - **Acceptance:** Nested create/walk/remove and atomic overwrite tests pass on both Windows and Linux.

- [x] **T4.2 — Process & OS runtime helpers in `std/os`**
  - **Files:** `std/os/env_linux.vl`, `std/os/env_windows.vl`, `std/os/env_macos.vl`, `std/os/signal.vl` (new), `std/os.vl`, `tests/stdlib/test_std_os.py`
  - **Scope:** Add `os_cpu_count() -> usize`, `os_args_count()` / `os_arg(i)`, and graceful shutdown signal handling (`os_on_shutdown(handler)` hooking `SIGINT`/`SIGTERM` on POSIX and `SetConsoleCtrlHandler` on Windows).
  - **Acceptance:** `os_cpu_count() >= 1` and signal-handler registration tests pass on Linux and Windows.

- [x] **T4.3 — Ergonomic helpers & consistency in `std/coll`**
  - **Files:** `std/coll/shelf_ops.vl`, `std/coll/map_ops.vl`, `std/coll/sort.vl`, `tests/stdlib/test_std_coll.py`
  - **Scope:** Add `shelf_retain`, `shelf_dedup`, `shelf_binary_search`, `map_get_or_insert`, `map_contains_key`, and custom-comparator `sort_by` across `Shelf`. Audit naming consistency across `Shelf`, `Map`, `Set`, `Deque`, `Heap`, and `Ring`.
  - **Acceptance:** Unit tests cover empty, single-element, duplicate, and large-collection (10k+) cases.

- [x] **T4.4 — String & UTF-8 ergonomics in `std/str` and `std/text`**
  - **Files:** `std/str/`, `std/text/`, `tests/stdlib/test_std_str.py`
  - **Scope:** Add/verify UTF-8 codepoint decoding & validation (`utf8_is_valid`, `utf8_char_count`), `str_split`, `str_join`, `str_replace_all`, `str_trim_prefix` / `str_trim_suffix`, and an arena/zone-compatible `StringBuilder`.
  - **Acceptance:** Multi-byte UTF-8 (ASCII, Devanagari, emoji), empty delimiters, and repeated replacements pass cleanly.

---

## Track 5: Stress-Test Existing Compiler Feature Intersections

Harden the Stage-2 compiler (`src/`) by exercising combinations of existing features that are individually tested but rarely combined together.

- [x] **T5.1 — Cross-feature compiler stress suite**
  - **Files:** `tests/compiler/test_feature_intersections.py` (new)
  - **Scope:** Write end-to-end compile-and-run tests combining:
    1. Generics + `pact` constraints + `or return` / `or wrap` + `defer`
    2. `dyn pact` dispatch inside a `zone` block with escape-analysis checks
    3. Capturing closures passed into generic higher-order functions
    4. `when target_os == ...` inside generic functions and `data` blocks
    5. Const generics + SIMD vectors + tuples + `match`
  - **Acceptance:** Every intersection compiles cleanly with zero C warnings under both GCC and MSVC and executes with exact expected output; any compiler bug uncovered is fixed in `src/` with a regression test.

- [x] **T5.2 — Compiler diagnostic clarity audit**
  - **Files:** `src/common/diag/`, `tests/tooling/test_diagnostics_pretty.py`
  - **Scope:** Audit the 10 most common type/escape/privacy/pact errors (`type mismatch`, `zone escape`, `private symbol`, `missing pact method`, `undefined symbol`) to ensure every diagnostic includes exact file:line:col, source snippet, and actionable fix hint.
  - **Acceptance:** Snapshot tests verify clear, non-cascading diagnostics on all 10 failure patterns.

---

## Track 6: Parser, Lexer & Diagnostic Hardening

- [x] **T6.1 — Parser error-recovery & infinite-loop hardening**
  - **Files:** `src/frontend/parser/parser_decl_types.vl`, `src/frontend/parser/parser_decl.vl`, `src/frontend/parser/parser_stmt.vl`, `src/frontend/parser/parser_stmt_match.vl`, `tests/compiler/test_parser_recovery_hardening.py` (new)
  - **Scope:** Audit every parser loop (`data`, `kind`, `pact`, `act`, `on`, generic parameter lists, statement blocks) to guarantee strict token-advance progress on unexpected tokens (eliminating runaway zone-arena OOMs such as `when` inside `data { ... }`).
  - **Acceptance:** Malformed declarations, truncated blocks, and unexpected keywords always report clean syntax errors and terminate immediately without hanging or exhausting the zone arena.

- [x] **T6.2 — Lexer & semantic diagnostic code separation**
  - **Files:** `src/frontend/lexer/lexer.vl`, `src/common/diag/diagnostics.vl`, `src/common/diag/error_codes_ext.vl`, `tests/tooling/test_diagnostics_pretty.py`
  - **Scope:** Eliminate lexer/semantic diagnostic message collisions where `VELO-E0022`, `VELO-E0023`, and `VELO-E0024` emit unrelated semantic summaries (`Resource limit exceeded`, `Unused outcome value of type 'T or E'`, `Type mismatch in variable declaration`) on lexer errors (`Unclosed block comment`, `UTF-8 BOM`, `Unknown character`).
  - **Acceptance:** Lexer errors emit accurate, non-colliding summaries and explanations without breaking existing wire-row or JSON diagnostic contracts.

- [x] **T6.3 — Compiler crash-resistance & malformed-input fuzz suite**
  - **Files:** `tests/tooling/test_compiler_fuzz_resilience.py` (new)
  - **Scope:** Build a deterministic malformed-input fuzz corpus (truncated files, deeply nested brackets/braces, unexpected keywords inside `data`/`kind`/`pact`/`on`, BOM prefixes, null/control bytes, invalid escapes) and verify `velo check` terminates cleanly with zero hangs, crashes, or OOMs.
  - **Acceptance:** Every corpus entry exits cleanly within timeout with no fatal arena abort or unhandled crash.

---

## Track 7: Memory, Zone & Closure Soundness Hardening

- [x] **T7.1 — Indirect zone-escape analysis hardening**
  - **Files:** `src/analysis/checks/escape_checks.vl`, `tests/compiler/test_zone_escape_analysis.py`
  - **Scope:** Close indirect escape paths where zone-allocated pointers, local stack addresses, or `dyn Pact` fat pointers are stored inside struct literals, tuples, fixed arrays, or outer containers that outlive the `zone { ... }` block or function frame.
  - **Acceptance:** Direct and indirect zone/stack escape patterns are rejected statically with exact location and help hints.

- [x] **T7.2 — `defer`, `zone`, and closure control-flow soundness**
  - **Files:** `src/analysis/checks/defer_checks.vl`, `src/analysis/checks/closure_lower.vl`, `tests/compiler/test_feature_intersections.py`
  - **Scope:** Stress-test and harden `defer` LIFO unwinding across `return`, `fail`, `or return`, `or wrap`, `break`, and `continue` inside nested `zone` + `loop` blocks, plus capture/mutability aliasing checks in stack closures (`dyn act(...)`).
  - **Acceptance:** All control-flow exits run deferred cleanups in exact LIFO order before popping zones; invalid captures/mutations are rejected statically.

---

## Track 8: Type System & Monomorphizer Hardening

- [x] **T8.1 — Recursive monomorphization depth guard & nested generic substitution**
  - **Files:** `src/analysis/mono/monomorphize.vl`, `src/analysis/mono/mono_subst.vl`, `src/analysis/mono/mono_clone.vl`, `tests/compiler/test_generics_hardening.py` (new)
  - **Scope:** Guard against infinite recursive generic instantiation (e.g. `data Loop[T] { next: Loop[@T] }`) with a bounded depth limit and clean diagnostic; audit nested generic substitution across tuples, optionals (`?T`), outcomes (`T or E`), arrays (`[N]T`), and closures.
  - **Acceptance:** Recursive generic blowups fail cleanly with a clear error instead of OOM; nested compound generics substitute cleanly.

- [x] **T8.2 — Pattern exhaustiveness & definite-return hardening**
  - **Files:** `src/analysis/core/type_checker_stmt.vl`, `src/analysis/checks/misc_checks.vl`, `tests/compiler/test_control_flow_hardening.py` (new)
  - **Scope:** Tighten `on` exhaustiveness over `kind` variants (missing or duplicate arms) and definite-return analysis across `if`/`else`, `on`, and `loop` branches.
  - **Acceptance:** Missing variants and non-returning control paths are caught consistently at check time.

---

## Track 9: C99 Codegen & Runtime UB Hardening

- [x] **T9.1 — Runtime overflow, `NULL`, and unsafe C call audit**
  - **Files:** `runtime/velo_runtime.h`, `velo/runtime/velo_runtime.h`, `runtime/velo_freestanding.h`, `tests/tooling/test_runtime_hardening.py` (new)
  - **Scope:** Add checked `size_t` multiplication overflow guards before allocations, verify `NULL` checks on `malloc`/`realloc`, replace raw `strcpy`, guard zero-length `memcpy` with `NULL` pointers, and add an automated header-parity test between `runtime/velo_runtime.h` and `velo/runtime/velo_runtime.h`.
  - **Acceptance:** Runtime headers are strictly synced, free of unchecked overflow/raw `strcpy`/zero-len `NULL` `memcpy`, and verified by automated checks.

- [x] **T9.2 — Emitted C99 warning & UB audit**
  - **Files:** `src/backend/codegen/`, `src/backend/emit/`, `tests/compiler/test_codegen_c99_hardening.py` (new)
  - **Scope:** Audit emitted C for signed shift UB, strict-aliasing issues, shadowed identifiers, and unused temporaries across core language features and stdlib modules.
  - **Acceptance:** Emitted C99 across the corpus compiles cleanly without UB or compiler warnings under GCC/Clang `-Wall -Wextra` and MSVC `/W4`.

---

## Track 10: Tooling & `std/` Edge-Case Hardening

- [x] **T10.1 — Formatter idempotency & round-trip verification**
  - **Files:** `tests/tooling/test_fmt_idempotency.py` (new)
  - **Scope:** Verify `velo fmt` is strictly idempotent (`fmt(fmt(x)) == fmt(x)`) across `src/` and `std/` and preserves valid syntax/typecheck results.
  - **Acceptance:** Every checked `.vl` file is idempotent under `velo fmt` with zero regressions.

- [x] **T10.2 — `std/` boundary & failure-path hardening**
  - **Files:** `std/tests/edge_cases_test.vl` (new), targeted fixes in `std/`
  - **Scope:** Stress-test existing `std/` modules (`mem`, `str`, `coll`, `fs`, `os`, `net`, `http`, `json`, `csv`) against empty inputs, `null` pointers, capacity/integer boundaries, and Windows/POSIX path edge cases without adding new APIs.
  - **Acceptance:** All boundary cases pass `velo check`, `velo emit-c`, and runtime assertions with zero memory errors or panics.

---

## Track 11: TLS 1.3 & X.509 DER Hardening

- [x] **T11.1 — TLS 1.3 record & handshake OOM / integer-overflow hardening**
  - **Files:** `std/tls/record.vl`, `std/tls/handshake_io.vl`
  - **Scope:** Guard `pt_len` before adding framing/tag overhead in `tls13_encrypt_record`, add explicit `wire_ct_len < 17` check in `tls13_decrypt_record`, add missing `null` checks and cleanup on `heap_alloc` across record encryption/decryption and handshake state/ClientHello setup.
  - **Acceptance:** Oversized/wraparound lengths and partial OOM paths fail closed without null dereference or memory leaks.

- [x] **T11.2 — X.509 ASN.1 DER canonical length, bounds, and calendar-date hardening**
  - **Files:** `std/tls/x509_asn1.vl`, `std/tests/tls_phase89_test.vl`
  - **Scope:** Replace addition-based slice bounds checks in `der_read_tlv` with overflow-safe subtraction checks, reject leading-zero multi-octet DER lengths (`0x82 0x00 ...`), and enforce per-month/leap-year day limits in `der_utc_to_epoch`.
  - **Acceptance:** Non-canonical DER encodings, out-of-range offsets, and invalid calendar dates are rejected cleanly and verified by regression tests.

---

## Track 12: `std/async` Reactor & TCP Error-Path Hardening

- [x] **T12.1 — EventLoop capacity-growth & post-free safety**
  - **Files:** `std/async/loop.vl`
  - **Scope:** Return `bool` from `loop_ensure_*_cap` with overflow/OOM guards, reset `*_cap` to `0` in `loop_free`, and roll back `watcher_count` in `loop_add_io` if `poller_add` fails.
  - **Acceptance:** OOM growth failures, poller registration failures, and post-free calls never cause out-of-bounds or null writes.

- [x] **T12.2 — Async TCP allocation & socket-leak hardening**
  - **Files:** `std/async/tcp.vl`, `std/tests/async/hardening_test.vl` (new)
  - **Scope:** Add `null` checks on fallback read buffer and accepted `AsyncTcpStream` allocations (closing `client_sock` on OOM) and add boundary/error-path tests.
  - **Acceptance:** All async TCP error paths fail cleanly without leaking sockets or dereferencing `null`.

---

## Track 13: LSP Framing & C99 Codegen Edge-Case Hardening

- [x] **T13.1 — LSP stdio framing & oversized-header resilience**
  - **Files:** `src/lsp/core/transport.vl`
  - **Scope:** Guard `read_lsp_line` against `null`/`0`-length buffers, drain oversized header lines to `\n` so framing never desynchronizes, and cap header line counts per message in `read_lsp_message`.
  - **Acceptance:** Oversized or malformed header streams cannot desynchronize framing or spin indefinitely.

- [x] **T13.2 — C99 codegen `defer` / `or return` & identifier collision hardening**
  - **Files:** `src/backend/emit/outcome_promo_gen.vl`, `tests/compiler/test_codegen_c99_hardening.py`
  - **Scope:** Audit and harden C99 emission for `defer` + `or return` / early-return cleanup ordering and C99 identifier/keyword collisions, backed by `emit-c` regression tests.
  - **Acceptance:** Complex `defer`/`or return` and identifier edge cases emit valid, warning-free C99.

---

## Track 14: `std/crypto` OOM, Overflow & Secret-Hygiene Hardening

- [x] **T14.1 — HKDF-SHA256 RFC 5869 length, overflow, and OOM hardening**
  - **Files:** `std/crypto/hkdf.vl`
  - **Scope:** Guard `okm_len > 255 * 32` before `(okm_len + 31) / 32`, reject `info == null and info_len > 0`, guard `info_len` before `32 + info_len + 1`, and add `null` checks with partial-OOM cleanup across `hkdf_sha256_extract`, `hkdf_sha256_expand`, and `hkdf_sha256`.
  - **Acceptance:** Invalid lengths and OOM paths fail closed without overflow, null dereference, or leaks.

- [x] **T14.2 — HMAC-SHA256 OOM & secret-zeroization hardening**
  - **Files:** `std/crypto/hmac.vl`, `std/tests/crypto_module_import_test.vl`
  - **Scope:** Add `null` checks and partial-OOM zeroization/cleanup for intermediate key/pad/digest buffers in `hmac_sha256` and `hmac_sha256_hash`, zero `hex_str` before freeing in `hmac_sha256_verify`, and extend crypto regression tests.
  - **Acceptance:** All HMAC/HKDF error paths fail cleanly with secrets wiped before free.

---

## Track 15: `std/http` Chunked Codec & Request Smuggling Hardening

- [x] **T15.1 — HTTP/1.1 chunked codec RFC 9112 compliance & overflow hardening**
  - **Files:** `std/http/chunked.vl`
  - **Scope:** Reject non-extension garbage after hex chunk-size digits, require the terminating CRLF after the final `0` chunk, and guard `http_encode_chunked_body` against size-calculation overflow.
  - **Acceptance:** Malformed chunk lines and truncated terminal chunks are rejected cleanly.

- [x] **T15.2 — HTTP/1.1 request smuggling & header-validation hardening**
  - **Files:** `std/http/request.vl`, `std/tests/http_module_import_test.vl`
  - **Scope:** Audit and harden request header parsing against smuggling vectors (conflicting `Content-Length` + `Transfer-Encoding`, duplicate `Content-Length`, malformed headers) with regression tests.
  - **Acceptance:** Ambiguous or smuggled HTTP/1.1 requests are rejected deterministically.

---

## Track 16: Package Manager Security Hardening

- [x] **T16.1 — Tar-archive temp-path & entry validation hardening**
  - **Files:** `src/backend/pkg/pkg_security.vl`
  - **Scope:** Validate `name` (rejecting path separators and shell metacharacters) in `pkg_validate_tar_archive` before building temp file paths passed to `system(...)`, reject DEL (`0x7F`) in `pkg_validate_safe_arg`, and reject control chars and NTFS ADS colons (`:`) in `pkg_tar_entry_is_safe`.
  - **Acceptance:** Package name injection and control-char/ADS tar entries are rejected before shell or archive execution.

- [x] **T16.2 — Compiler & package security verification**
  - **Files:** `tests/tooling/test_pkg_security_hardening.py` (new)
  - **Scope:** Verify full compiler check (`velo.exe check src\main.vl`) and add security regression tests covering the hardened package validation rules.
  - **Acceptance:** Full compiler check and security tests pass cleanly.

---

## Track 17: `std/net` Address Parsing & Formatting Hardening

- [x] **T17.1 — Strict IPv4/IPv6 & host-port validation and OOM guards**
  - **Files:** `std/net/addr.vl`
  - **Scope:** Fix `is_numeric_ipv4` to validate 4 non-empty octets `<= 255`, add `null` checks on `heap_alloc` in `net_format_ipv4` and `net_format_ipv6`, and reject empty bracketed hosts (`"[]:80"`) in `net_parse_host_port`.
  - **Acceptance:** Malformed IPv4 literals and empty bracketed host-ports are rejected cleanly without OOM null dereferences.

- [x] **T17.2 — `std/net` address hardening regression tests**
  - **Files:** `std/tests/net_module_import_test.vl`
  - **Scope:** Add regression assertions for malformed IPv4 literals, valid/invalid IPv6 parsing, and empty bracketed host-ports.
  - **Acceptance:** All address hardening checks pass `velo.exe check` and `velo.exe emit-c`.

---

## Track 18: `std/encoding` RFC 4648 Validation, Overflow & OOM Hardening

- [x] **T18.1 — Base64, Base32, and Hex RFC 4648 length/padding & OOM guards**
  - **Files:** `std/encoding/base64.vl`, `std/encoding/base32.vl`, `std/encoding/hex.vl`
  - **Scope:** Reject impossible RFC 4648 lengths and malformed padding in `base64_is_valid` and `base32_is_valid`, add `null` checks on `heap_alloc(1)` in `base64_decode`/`base32_decode`/`hex_decode`, and guard encoder output sizes against overflow.
  - **Acceptance:** Invalid RFC 4648 lengths/padding are rejected and OOM/overflow paths fail cleanly.

- [x] **T18.2 — `std/encoding` hardening regression tests**
  - **Files:** `std/tests/encoding_module_import_test.vl`
  - **Scope:** Add regression assertions for impossible Base64/Base32 lengths, malformed padding, and hex decode boundaries.
  - **Acceptance:** All encoding tests pass `velo.exe check` and `velo.exe emit-c`.

---

## Track 19: `std/mem` Allocator Overflow, Alignment & OOM Hardening

- [x] **T19.1 — Arena, slab, and heap allocator overflow, alignment, and pointer-range guards**
  - **Files:** `std/mem/arena.vl`, `std/mem/slab.vl`, `std/mem/heap.vl`
  - **Scope:** Zero `capacity` on OOM in `arena_init`, validate power-of-two alignment and overflow-safe subtraction bounds in `arena_alloc`, guard `slab_init` size/capacity overflow and `slab_free` pointer-range checks, and guard `heap_alloc`/`heap_realloc`/`heap_free` against rounding/chunk overflow, freed-block realloc, and header-underflow pointers.
  - **Acceptance:** Huge sizes, invalid alignments, foreign slab pointers, and OOM paths fail closed without wraparound or corruption.

- [x] **T19.2 — `std/mem` allocator hardening regression tests**
  - **Files:** `std/tests/mem/hardening_test.vl` (new)
  - **Scope:** Add regression assertions for arena alignment/overflow/OOM, slab overflow/foreign-pointer rejection, and heap overflow/freed-realloc guards.
  - **Acceptance:** All memory allocator hardening tests pass `velo.exe fmt --check`, `velo.exe check`, and `velo.exe emit-c`.

---

## Track 20: `std/coll` Ring, Binary Heap & Deque Overflow, Leak & OOM Hardening

- [ ] **T20.1 — Ring buffer, binary heap, and deque overflow, leak, and null-data guards**
  - **Files:** `std/coll/ring.vl`, `std/coll/heap.vl`, `std/coll/deque.vl`
  - **Scope:** Fix `ring_round_pow2` infinite loop on `n > (1 << 63)`, fix empty-ring buffer leak in `ring_ensure_capacity`, add checked capacity/byte-size overflow and OOM `cap = 0` guards in `ring.vl` and `heap.vl`, and add missing `data == null` / `elem_size == 0` guards across `heap.vl` and `deque.vl`.
  - **Acceptance:** Overflowing capacities, OOM paths, and empty-ring growth fail cleanly with zero leaks or infinite loops.

- [ ] **T20.2 — `std/coll` hardening regression tests**
  - **Files:** `std/tests/coll_hardening_test.vl` (new)
  - **Scope:** Add regression assertions for ring/heap/deque boundary, overflow, empty-ring growth, and null-safety edge cases.
  - **Acceptance:** All collection hardening tests pass `velo.exe fmt --check`, `velo.exe check`, and `velo.exe emit-c`.

---

## Suggested Execution Order

1. **Track 1 (T1.1 → T1.4):** Unifies error handling across `std/` so every later track builds on clean `T or Error` APIs.
2. **Track 4 (T4.1 → T4.4):** Delivers immediate day-to-day ergonomic wins in `fs`, `os`, `coll`, and `str`.
3. **Track 2 (T2.1 → T2.4):** Hardens `net` and `http` for real Linux/Windows servers.
4. **Track 3 (T3.1 → T3.3):** Locks down parser safety with adversarial corpora and sanitizer runs.
5. **Track 5 (T5.1 → T5.2):** Catches and eliminates subtle cross-feature compiler edge cases.
6. **Track 6 → Track 10 (Hardening):** Hardens parser/lexer resilience, escape/defer/closure soundness, monomorphizer/control-flow checks, C99 runtime UB safety, and formatter/`std/` edge cases.
7. **Track 11 → Track 13 (Deep Hardening):** Hardens TLS 1.3 & X.509 DER parsing, `std/async` reactor/TCP error paths, LSP transport framing, and C99 codegen edge cases.
8. **Track 14 → Track 16 (Security & Protocol Hardening):** Hardens `std/crypto` HKDF/HMAC OOM & secret hygiene, `std/http` chunked/request smuggling defenses, and package manager archive/shell validation.
9. **Track 17 → Track 18 (`std/net` & `std/encoding` Hardening):** Hardens IPv4/IPv6/host-port parsing and RFC 4648 Base64/Base32/Hex validation & OOM guards.
10. **Track 19 → Track 20 (`std/mem` & `std/coll` Hardening):** Hardens arena/slab/heap allocators and ring/heap/deque collections against overflow, leaks, and OOM hazards.
