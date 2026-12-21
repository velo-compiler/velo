# Velo Language — Future Goals & Evolution Blueprint

> **Scope:** Long-term language, standard library, and compiler architecture goals for Velo (complementary to [`docs/ZONE_IDENTITY.md`](ZONE_IDENTITY.md), which covers the multi-stage `zone` arena roadmap).
> **Baseline:** Self-hosted Stage-2 Velo compiler (`src/`), C99 codegen backend, `zone` arenas with escape analysis, `or` / `Outcome` error handling, `pact` + `dyn pact`, closures, `when` conditional compilation, const generics, SIMD, reflection, and freestanding bare-metal support.

---

## Guiding Design Principles

Every future feature in Velo must preserve the language's core identity:

1. **Zero Hidden Allocations:** No garbage collector, no implicit heap boxing, no hidden reference counting. Every allocation happens on the stack, inside an explicit `zone`, or via an explicit allocator.
2. **Predictable Systems Performance:** High-level abstractions (`[]T`, `Iter[T]`, `async`/`await`, `comptime`) must lower to flat, monomorphized C99 code with zero hidden runtime overhead.
3. **Compile-Time Honesty:** Prefer static compiler errors (nullability, exhaustiveness, data-race boundaries, invalid format strings) over runtime panics or silent undefined behavior.
4. **C99 Interoperability Without C's Footguns:** Seamless FFI to C libraries and POSIX/Win32 APIs, while keeping C's unsafe conventions (null pointers, raw `(ptr, len)` pairs, null-terminated strings) isolated at the FFI boundary.
5. **No Preprocessor Macros, No Borrow-Checker Lifetimes:** Replace C macros with `when` + `comptime`, and replace complex lifetime annotations with `zone` arenas + escape analysis.

---

## Goal 1: First-Class Fat Slices (`[]T`) & Non-Null Pointers (`@T` vs `?@T`)

### Problem Today
- Raw pointers `@T` are implicitly nullable everywhere, forcing defensive `if ptr == null { return null }` boilerplate at the top of nearly every function and leaving null-dereference bugs to runtime.
- Buffers and arrays must be passed as disconnected `(ptr: @u8, len: usize)` pairs (e.g., `os_get_env_buf(name, out_buf: @u8, buf_cap: usize)`), which invites off-by-one and mismatched-length bugs.
- `std/str/slice.vl` provides a manual `Slice` struct for bytes only, not a generic language-level slice for arbitrary element types `T`.

### Design & Representation
- **Non-Null Pointers (`@T`):** Guaranteed non-null by the type checker. Cannot be assigned `null`.
- **Optional Pointers (`?@T`):** Explicitly nullable pointer (same machine size as `@T` via null-pointer niche optimization). Must be narrowed via `if p != null`, `match`, or `or` before dereferencing.
- **Fat Slices (`[]T` and `[]mut T`):** Built-in 2-word value type `{ ptr: @T, len: usize }` (with `len == 0` allowed safely). Supports automatic bounds checking, `s[start..end]` sub-slicing, `.len`, `.is_empty()`, and unified conversion from fixed arrays, shelves, and strings.

### Syntax
```velo
// Non-null pointer vs nullable pointer
act increment(counter: @mut i32) {
    counter.* += 1 // guaranteed non-null; no null check needed
}

act find_user(users: []User, id: u64) -> ?@User {
    mut i: usize = 0
    loop i < users.len {
        if users[i].id == id {
            return @users[i]
        }
        i += 1
    }
    return null
}

// Sub-slicing syntax
let window: []u8 = packet[4..12]
let tail: []u8 = packet[12..]
```

### Use Cases
- **Binary protocol parsers & packet decoders:** Zero-copy sub-slicing (`header = frame[0..16]`, `payload = frame[16..frame.len]`) with guaranteed bounds safety.
- **Standard library I/O:** Replace `(buf: @u8, cap: usize)` across `std.fs`, `std.net`, `std.os`, and `std.crypto` with `read(buf: []mut u8) -> usize or Error` and `write(data: []u8) -> usize or Error`.
- **Kernel & embedded buffers:** Safe bounds-checked views over static DMA/ring buffers in freestanding mode without heap allocation.

### Complete Example & Expected Output
```velo
use sys.io

data User {
    id: u64
    name: string
}

act sum_slice(nums: []i32) -> i32 {
    mut total: i32 = 0
    mut i: usize = 0
    loop i < nums.len {
        total += nums[i]
        i += 1
    }
    return total
}

act find_user(users: []User, target_id: u64) -> ?@User {
    mut i: usize = 0
    loop i < users.len {
        if users[i].id == target_id {
            return @users[i]
        }
        i += 1
    }
    return null
}

act main() {
    let scores = [10, 20, 30, 40, 50]
    let mid: []i32 = scores[1..4]
    io.println("mid len={mid.len}, sum={sum_slice(mid)}")

    let users = [
        User{ id: 1, name: "Asha" },
        User{ id: 2, name: "Rohan" },
    ]
    if let u = find_user(users[..], 2) {
        io.println("found: {u.name}")
    } else {
        io.println("not found")
    }
}
```

**Expected Output:**
```text
mid len=3, sum=90
found: Rohan
```

### Compiler & Codegen Notes
- Lower `[]T` to `typedef struct { T* ptr; size_t len; } VeloSlice_T;` in C99.
- Emit bounds checks `(idx < s.len) ? s.ptr[idx] : velo_bounds_panic(...)` (elidable when proven in-bounds or under `--unsafe-bounds`).
- Lower `?@T` directly to `T*` in C99 (zero size overhead compared to `@T`).

---

## Goal 2: Length-Prefixed UTF-8 `string`

### Problem Today
- `string` is represented as a C-style null-terminated `const char*` (`@u8`), which causes:
  - `O(n)` length scans (`raw_str_len` / `strlen`) across formatting, JSON, HTTP, and OS modules.
  - Substring operations must allocate and copy bytes just to append a trailing `\0`.
  - Embedded null bytes (`\0`) silently truncate strings.

### Design & Representation
- Represent `string` natively as a validated UTF-8 fat slice: `{ ptr: @u8, len: usize }`.
- String literals remain null-terminated in static `.rodata` (for zero-cost FFI passing when static), while dynamic slices do not require a trailing `\0`.
- Provide an explicit, zero-ambiguity FFI bridge: `s.to_cstr(arena)` (or `c"literal"` for static C-string literals) when calling C/POSIX/Win32 APIs.

### Syntax
```velo
let path: string = "/var/log/velo/server.log"
let n: usize = path.len                  // O(1)
let ext: string = path[path.len - 3..]   // zero-copy O(1) slice ("log")

// Explicit C FFI conversion
let raw_c: @u8 = c"/etc/hosts"           // compile-time null-terminated C string
let dyn_c: @u8 = path.to_cstr(arena)     // explicit null-terminated copy for FFI
```

### Use Cases
- **HTTP / JSON / Compiler lexing:** Tokenizing and slicing megabytes of source code or JSON payloads with zero allocations and `O(1)` length checks.
- **Security & binary safety:** Prevents null-byte injection bugs in path and header handling because length is authoritative, not `\0`.
- **Fast string formatting:** Pre-computing exact output buffer sizes in `O(1)` before writing a single byte.

### Complete Example & Expected Output
```velo
use sys.io

act split_scheme(uri: string) -> (string, string) {
    mut i: usize = 0
    loop i + 2 < uri.len {
        if uri[i] == ':' as u8 and uri[i + 1] == '/' as u8 and uri[i + 2] == '/' as u8 {
            return (uri[0..i], uri[i + 3..])
        }
        i += 1
    }
    return ("", uri)
}

act main() {
    let uri = "velo://local/docs/spec"
    let (scheme, rest) = split_scheme(uri)
    io.println("scheme={scheme} ({scheme.len} bytes)")
    io.println("rest={rest} ({rest.len} bytes)")
}
```

**Expected Output:**
```text
scheme=velo (4 bytes)
rest=local/docs/spec (15 bytes)
```

---

## Goal 3: Expression-Oriented, Exhaustive Pattern Matching (`match` & `if`)

### Problem Today
- `match` (`STMT_MATCH`) is statement-only — assigning a value from a `match` requires declaring a `mut` variable before the block and assigning inside every branch.
- Tagged unions (`kind`) do not yet support full compile-time exhaustiveness verification, nested payload destructuring, or `if` pattern guards.

### Design & Rules
- **Expression-oriented `match` and `if`:** Both can appear anywhere an expression is expected when all branches agree on a result type.
- **Exhaustiveness checking:** Matching on a `kind`, `bool`, `?T`, or `T or E` without covering every variant is a compile-time error unless a wildcard `_` arm is provided.
- **Payload destructuring & guards:** Bind variant fields directly in the arm and refine with `if <cond>`.

### Syntax
```velo
kind HttpResult {
    Ok(status: u16, body: string)
    Redirect(location: string)
    Timeout
    NetErr(code: i32)
}

let summary: string = match res {
    HttpResult.Ok(status, body) if status == 200 => "200 OK ({body.len}B)"
    HttpResult.Ok(status, _)                     => "HTTP {status}"
    HttpResult.Redirect(loc)                     => "Redirect -> {loc}"
    HttpResult.Timeout                           => "Request timed out"
    HttpResult.NetErr(code)                      => "Network error {code}"
}
```

### Use Cases
- **Compiler AST & IR passes:** Eliminates missed-case bugs when adding a new `ExprKind` or `StmtKind` variant — the compiler immediately flags every unhandled `match`.
- **Protocol & state-machine handlers:** Concise, bug-free dispatch for HTTP, TLS handshake states, and CLI command routing.
- **Error recovery:** Cleanly branching on `Outcome` error kinds and codes without mutable temporary variables.

### Complete Example & Expected Output
```velo
use sys.io

kind Token {
    Int(val: i64)
    Ident(name: string)
    Eof
}

act describe(tok: Token) -> string {
    return match tok {
        Token.Int(n) if n == 0 => "zero"
        Token.Int(n) if n < 0  => "negative({n})"
        Token.Int(n)           => "positive({n})"
        Token.Ident(s)         => "ident({s})"
        Token.Eof              => "eof"
    }
}

act main() {
    io.println(describe(Token.Int(0)))
    io.println(describe(Token.Int(-7)))
    io.println(describe(Token.Int(42)))
    io.println(describe(Token.Ident("zone")))
    io.println(describe(Token.Eof))
}
```

**Expected Output:**
```text
zero
negative(-7)
positive(42)
ident(zone)
eof
```

---

## Goal 4: Structured Concurrency & Zone-Backed `async`/`await`

### Problem Today
- `std/async` exposes a low-level callback event loop (`epoll` / `kqueue` / `IOCP` / `poll`), which forces developers to write manual state structs and callback chains for non-blocking I/O.
- `std/thread` provides raw OS thread wrappers with no structured join guarantees and no compile-time check preventing unsynchronized shared-mutable access across threads.

### Design: Two Complementary Layers
1. **Structured Thread Concurrency (`task.scope`, `chan[T]`, `select`, `Send`/`Sync`):**
   - Scoped tasks cannot outlive their parent `task.scope` block (guaranteed join on exit, zero orphan threads).
   - Typed bounded/unbounded channels `chan[T]` with `select` multiplexing.
   - Compile-time marker pacts `Send` (safe to transfer across threads) and `Sync` (safe to share immutably across threads) reject unsynchronized `@mut T` sharing across thread boundaries.
2. **Zone-Backed Stackless `async` / `await`:**
   - `async act` compiles to a flat C99 state-machine struct whose frame lives on the stack or inside an explicit `zone` — zero hidden heap allocations per `.await`.
   - Integrates directly with `std/async`'s existing `epoll`/`kqueue`/`IOCP` poller.

### Syntax
```velo
// Layer 1: Structured concurrency + channels
let ch = chan[i32].bounded(8)

task.scope |s| {
    s.spawn(|| {
        ch.send(10)
        ch.send(20)
        ch.close()
    })

    mut sum: i32 = 0
    for v in ch {
        sum += v
    }
}

// Layer 2: Zone-backed async/await
async act fetch_status(host: string) -> u16 or Error {
    let conn = await net.connect(host, 443) or return
    defer conn.close()
    await conn.write("GET /health HTTP/1.1\r\nHost: {host}\r\n\r\n") or return
    let resp = await http.read_response(conn) or return
    return resp.status
}
```

### Use Cases
- **High-concurrency network servers:** Tens of thousands of concurrent HTTP/WebSocket/gRPC connections on Linux `epoll` / Windows `IOCP` with predictable per-connection `zone` memory.
- **Parallel build & data pipelines:** Fan-out/fan-in worker pools with typed channels and compile-time data-race prevention.
- **Timeouts & cancellation:** `select` over an I/O future and a timer channel cleanly cancels in-flight work and reclaims its `zone`.

### Complete Example & Expected Output
```velo
use sys.io
use std.sync

act main() {
    let jobs = chan[i32].bounded(4)
    let results = chan[i32].bounded(4)

    task.scope |s| {
        // Worker task
        s.spawn(|| {
            for n in jobs {
                results.send(n * n)
            }
            results.close()
        })

        // Producer
        jobs.send(2)
        jobs.send(4)
        jobs.send(6)
        jobs.close()

        // Collector
        mut total: i32 = 0
        for sq in results {
            io.println("square={sq}")
            total += sq
        }
        io.println("total={total}")
    }
}
```

**Expected Output:**
```text
square=4
square=16
square=36
total=56
```

---

## Goal 5: Compile-Time Function Evaluation (`comptime`)

### Problem Today
- Velo intentionally omits C preprocessor macros (`#define`, `#ifdef`), and currently supports `when` for conditional compilation and const generics for constant type parameters.
- However, pure computations (lookup tables, CRC tables, format-string validation, schema codegen) still have to be computed at runtime startup or generated by external scripts.

### Design & Rules
- **`comptime act` / `comptime { ... }`:** Evaluates pure, deterministic Velo functions inside the compiler's own interpreter during semantic analysis, baking the resulting constant values directly into the generated C99 `.rodata`.
- **Strict determinism sandbox:** `comptime` code cannot perform I/O, FFI, system clock reads, or non-deterministic pointer casts — guaranteeing 100% reproducible builds (`Gen2 == Gen3` SHA-256 determinism).
- **Reflection synergy:** Combine `comptime` with Velo's existing `reflect` metadata to synthesize zero-overhead JSON/binary serializers and CLI flag parsers without runtime reflection loops.

### Syntax
```velo
comptime act build_crc32_table() -> [256]u32 {
    mut table: [256]u32 = [0; 256]
    mut i: u32 = 0
    loop i < 256 {
        mut c = i
        mut k: i32 = 0
        loop k < 8 {
            c = if (c & 1) != 0 { 0xEDB88320 ^ (c >> 1) } else { c >> 1 }
            k += 1
        }
        table[i as usize] = c
        i += 1
    }
    return table
}

let CRC32_TABLE: [256]u32 = comptime build_crc32_table()
```

### Use Cases
- **Cryptography & compression:** Bake AES S-boxes, SHA round constants, and CRC32 tables directly into `.rodata` at compile time.
- **Compile-time validation:** Reject malformed regex patterns, SQL queries, or format strings during `velo check` instead of crashing in production.
- **Zero-cost serialization:** Generate specialized `to_json` / `from_json` routines per struct at compile time using `comptime` + reflection.

### Complete Example & Expected Output
```velo
use sys.io

comptime act fib(n: i32) -> i64 {
    if n <= 1 { return n as i64 }
    mut a: i64 = 0
    mut b: i64 = 1
    mut i: i32 = 2
    loop i <= n {
        let next = a + b
        a = b
        b = next
        i += 1
    }
    return b
}

comptime act validate_port(port: u16) -> u16 {
    if port == 0 {
        comptime_error("port must be non-zero")
    }
    return port
}

let FIB_20: i64 = comptime fib(20)
let DEFAULT_PORT: u16 = comptime validate_port(8080)

act main() {
    io.println("fib(20)={FIB_20}, port={DEFAULT_PORT}")
}
```

**Expected Output:**
```text
fib(20)=6765, port=8080
```

---

## Goal 6: Unified Iterator Protocol (`pact Iter[T]`) & `for x in ...`

### Problem Today
- Traversing arrays, shelves, maps, and custom data structures requires repetitive manual index loops (`mut i: usize = 0; loop i < xs.len { ...; i += 1 }`) or bespoke cursor APIs (`dir_it.has_current` / `fs_dir_next`).

### Design & Rules
- Define a core standard library pact:
  ```velo
  view pact Iter[T] {
      act next(self: @mut Self) -> ?T
  }
  ```
- Lower `for item in iterable { body }` directly to a zero-overhead `loop` calling `it.next()` until `null`.
- Provide monomorphized, allocation-free iterator adapters: `.enumerate()`, `.zip(other)`, `.filter(pred)`, `.map(f)`, `.take(n)`, `.skip(n)`.

### Syntax
```velo
// Direct iteration over slices, ranges, maps, and custom types
for (idx, name) in names.iter().enumerate() {
    io.println("{idx}: {name}")
}

// Chained zero-allocation pipeline
for x in numbers.iter().filter(|n| n % 2 == 0).map(|n| n * 10) {
    io.println("{x}")
}
```

### Use Cases
- **Cleaner application & compiler code:** Eliminates off-by-one loop bugs and replaces 5-line index boilerplate with 1 readable line.
- **Directory, stream, and database cursors:** `for entry in fs.read_dir(path)` and `for line in reader.lines()` share the exact same control-flow idiom.
- **Zero-cost numerical pipelines:** Monomorphized adapters inline completely into a single tight C99 loop under `-O2`.

### Complete Example & Expected Output
```velo
use sys.io

data RangeStep {
    cur: i32
    end: i32
    step: i32
}

act next(self: @mut RangeStep) -> ?i32 {
    if self.cur >= self.end {
        return null
    }
    let val = self.cur
    self.cur += self.step
    return val
}

act main() {
    mut r = RangeStep{ cur: 0, end: 10, step: 3 }
    for v in r {
        io.println("val={v}")
    }
}
```

**Expected Output:**
```text
val=0
val=3
val=6
val=9
```

---

## Goal 7: Compiler Internals — Interned `TypeId` Table & Per-Module Incremental Compilation

### Problem Today
- **String-encoded types:** Many parts of the AST and type checker represent types as raw strings (`type_name: string` in `src/ast/types.vl` and `src/ast/stmt.vl`), requiring repeated string parsing/concatenation during generic substitution, pointer unwrapping, and error formatting.
- **Monolithic C emission:** Every `velo build` resolves and emits the entire program + imported stdlib into a single `.c` file and invokes GCC/MSVC on the whole translation unit. As projects grow to 50K–500K lines, rebuild latency scales linearly with total program size instead of the changed file.

### Design
1. **Interned `TypeId` Pool (`u32` handle):**
   - Every canonical type (`i32`, `@User`, `[]u8`, `?@Token`, `Map[string, i64]`) is interned once in a compiler-wide `TypePool` table and compared in `O(1)` by integer equality (`a == b`).
   - Unlocks bidirectional type inference, cleaner generic constraint solving, and structured type-diff diagnostics (`expected []u8, found ?@u8`).
2. **Per-Module `.c` / `.o` Incremental Compilation:**
   - Each `.vl` module emits its own header (`.vh.h` with `view` declarations) and C implementation unit (`.c` -> `.o`) keyed by a content hash of `(module source + imported interface hashes + compiler flags)`.
   - Editing one file only re-emits and recompiles that module's `.o` and re-links, cutting incremental edit-compile-test cycles on large projects from seconds to tens of milliseconds.

### Use Cases
- **Large codebases & self-hosting compiler speed:** Rebuilding the Velo compiler itself after editing a single file in `src/lsp/` or `src/analysis/` recompiles only 1 object file instead of ~105K lines of C.
- **Instant LSP responsiveness:** Fast `TypeId` lookup and cached module interfaces make hover, go-to-definition, and real-time diagnostics instantaneous in large workspaces.
- **Clearer diagnostics:** Structural type diffs pinpointing exact mismatched fields, generic arguments, or nullability wrappers.

### Example: Incremental Build Behavior
```text
$ velo build src/main.vl
[Velo] Compiling 142 modules (cold cache)...
[Velo] Linked bin/app (1.84s)

# Edit only src/http/router.vl
$ velo build src/main.vl
[Velo] Recompiling 1/142 modules (src/http/router.vl) — 141 cached
[Velo] Linked bin/app (0.09s)
```

---

## Recommended Implementation Sequence

These goals compound on each other — building them in order minimizes churn across the compiler and standard library:

| Phase | Goal | Why This Order |
| :---: | :--- | :--- |
| **1** | **Interned `TypeId` Table** (Goal 7a) | Gives the type checker a clean foundation before adding new built-in type constructors (`[]T`, `?@T`, `async` frames). |
| **2** | **Fat Slices (`[]T`) & Non-Null `@T` / `?@T`** (Goal 1) | Immediately upgrades memory safety and simplifies every stdlib signature. |
| **3** | **Length-Prefixed UTF-8 `string`** (Goal 2) | Reuses the exact `[]u8` slice machinery from Phase 2. |
| **4** | **Expression-Oriented Exhaustive `match`** (Goal 3) | Makes working with `?T`, `Outcome`, and `kind` ergonomic across the whole language. |
| **5** | **Unified `Iter[T]` & `for x in ...`** (Goal 6) | Builds directly on `?T` (from Phase 2) and `[]T` / `string` (Phases 2–3). |
| **6** | **`comptime` Evaluation** (Goal 5) | Leverages the typed `TypeId` IR and reflection to eliminate runtime boilerplate and external codegen scripts. |
| **7** | **Per-Module Incremental Compilation** (Goal 7b) | Keeps compile times sub-second as Velo projects and the stdlib scale up. |
| **8** | **Structured Concurrency & Zone-Backed `async`/`await`** (Goal 4) | Combines `zone` arenas (`docs/ZONE_IDENTITY.md`), `[]T`, `match`, and `Iter[T]` into a cohesive, zero-GC concurrency story. |
