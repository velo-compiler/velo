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

- [ ] **T5.1 — Cross-feature compiler stress suite**
  - **Files:** `tests/compiler/test_feature_intersections.py` (new)
  - **Scope:** Write end-to-end compile-and-run tests combining:
    1. Generics + `pact` constraints + `or return` / `or wrap` + `defer`
    2. `dyn pact` dispatch inside a `zone` block with escape-analysis checks
    3. Capturing closures passed into generic higher-order functions
    4. `when target_os == ...` inside generic functions and `data` blocks
    5. Const generics + SIMD vectors + tuples + `match`
  - **Acceptance:** Every intersection compiles cleanly with zero C warnings under both GCC and MSVC and executes with exact expected output; any compiler bug uncovered is fixed in `src/` with a regression test.

- [ ] **T5.2 — Compiler diagnostic clarity audit**
  - **Files:** `src/common/diag/`, `tests/compiler/test_diagnostics_pretty.py`
  - **Scope:** Audit the 10 most common type/escape/privacy/pact errors (`type mismatch`, `zone escape`, `private symbol`, `missing pact method`, `undefined symbol`) to ensure every diagnostic includes exact file:line:col, source snippet, and actionable fix hint.
  - **Acceptance:** Snapshot tests verify clear, non-cascading diagnostics on all 10 failure patterns.

---

## Suggested Execution Order

1. **Track 1 (T1.1 → T1.4):** Unifies error handling across `std/` so every later track builds on clean `T or Error` APIs.
2. **Track 4 (T4.1 → T4.4):** Delivers immediate day-to-day ergonomic wins in `fs`, `os`, `coll`, and `str`.
3. **Track 2 (T2.1 → T2.4):** Hardens `net` and `http` for real Linux/Windows servers.
4. **Track 3 (T3.1 → T3.3):** Locks down parser safety with adversarial corpora and sanitizer runs.
5. **Track 5 (T5.1 → T5.2):** Catches and eliminates subtle cross-feature compiler edge cases.
