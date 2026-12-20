## 11. Deliberate Limitations & Workarounds

To maintain a predictable, zero-overhead systems runtime, fast compilation speeds, and a sound static type system, Velo intentionally omits several features common in high-level garbage-collected languages or complex multi-pass compilers. This section documents these deliberate absences, their architectural rationale, their associated costs, and the official, idiomatic workarounds (Security Invariant I77.1).

### 11.1 Closures and Environment Capture

* **Absence:** Velo functions (`act`) and function pointers do not support anonymous lexical closures that implicitly capture variables from enclosing scopes.
* **Architectural Rationale:** Silent heap allocation of closure environments or hidden reference counting directly undermines Velo's explicit region/zone-based memory model. Stack-capturing closures introduce risks of use-after-free and dangling pointers if escaped across lifetimes without complex borrow analysis.
* **The Cost:** Higher-order functions, event listeners, and asynchronous callbacks cannot capture local state implicitly.
* **Official Workaround:** Bare function pointers with an explicit context pointer (`user_data: @void` or a typed context struct pointer `@Context`).

```velo
data TimerContext {
    ticks: i32
    label: string
}

act on_timer_tick(ctx: @TimerContext) {
    ctx.ticks += 1
    io.println("[{ctx.label}] tick {ctx.ticks}")
}

act register_timer(ctx: @TimerContext, callback: act(@TimerContext) -> void) {
    callback(ctx)
}
```

> [!NOTE]
> Task 77.2 introduced first-class fat-arrow anonymous functions (`act(params...) => expr`) and block-form anonymous functions (`act(params...) [-> Ret] { body }`). Furthermore, standard library asynchronous APIs (`std.async.tcp` and `std.http.async_server`) were refactored to eliminate the legacy untyped `user_data: @void` callback baggage, utilizing clean function pointer signatures while preserving explicit context struct pointers (`@Context`) where stateful environments are required (Security Invariant I77.2).

### 11.2 Dynamic Interfaces, Traits, and Vtables

* **Absence:** Velo does not provide runtime dynamic dispatch, interface pointers, or trait objects with hidden virtual method tables (vtables).
* **Architectural Rationale:** Vtable pointer indirection incurs runtime penalties (cache misses, indirect branch mispredictions) and complicates binary ABI layout. All generic code in Velo is monomorphized at compile time for maximum performance and zero runtime indirection.
* **The Cost:** Heterogeneous collections of different types sharing an interface cannot be stored in a single flat array without a tagged union or manual vtable struct.
* **Official Workaround:**
  1. **Compile-Time Polymorphism:** Use monomorphized generics (`T`) for compile-time polymorphism.
  2. **Runtime Polymorphism:** Use tagged unions (`enum` or `data` with `kind` discriminant + `match`) or explicit struct-based function pointer tables (first-class vtables).

<!-- not-compiled -->
```velo
// 1. Compile-time generic polymorphism with pact constraints (monomorphized, zero overhead)
pact Formatter {
    act format(self: @Self) -> string
}

act log_item[T: Formatter](item: @T) {
    io.println(item.format())
}

// 2. Explicit runtime polymorphism via manual dispatch table
data WriterVTable {
    write: act(ctx: @void, bytes: @u8, len: usize) -> usize
    flush: act(ctx: @void) -> bool
}

data AnyWriter {
    ctx: @void
    vtable: @WriterVTable
}
```

> [!NOTE]
> Static compile-time contracts (`pact Name { ... }`) checked during generic monomorphization with zero runtime vtable overhead are fully supported via the `pact` keyword (see §2.15). For dynamic runtime polymorphism, manual function-pointer tables remain the explicit, zero-hidden-overhead pattern.

### 11.3 Module Privacy and Export Control

* **Status:** Implemented in Task 77.4.
* **Mechanism:** Declarations are private by default to their defining file. Public exports are marked with the 4-character keyword `view` (`view act`, `view data`, `view kind`, `view pact`, `view let`).
* **Semantic Enforcement:** Any cross-file access to an unmarked declaration produces a compile-time diagnostic: `'<Name>' is private to '<file>' and cannot be accessed from '<current_file>'`. See §2.16 for complete syntax and specification.

### 11.4 Preprocessor Directives and Conditional Compilation

* **Absence:** Velo contains no `#if`, `#ifdef`, `#define`, or preprocessor macro subsystem.
* **Architectural Rationale:** Preprocessor macros create non-deterministic ASTs, obscure source code semantics, degrade syntax highlighting and IDE/LSP navigation, and prevent single-pass compilation. Velo source code is always syntactically and semantically unambiguous.
* **The Cost:** Code paths for different platforms or configurations cannot be interleaved line-by-line within the same function or file.
* **Official Workaround:**
  1. **Platform-Suffixed Files:** Use the build driver's platform resolution suffix: `_windows.vl`, `_linux.vl`, `_macos.vl`, and `_posix.vl`. The driver selects the matching file at compile time without preprocessing.
  2. **Runtime Platform Checks:** Use standard library platform helpers: `os_is_windows()`, `os_platform_name()`. The compiler optimizes constant-folded branches during code generation.

<!-- not-compiled -->
```velo
// Clean cross-platform abstraction via runtime query
if os_is_windows() {
    // Windows branch
} else {
    // POSIX branch
}
```

### 11.5 Import Aliasing and Selective Imports

* **Status:** Resolved in Task 77.5 via the `:>` operator (see §2.17).
* **Syntax Delivered:**
  - Module aliasing: `use "path/to/mod.vl" :> alias` (accessible via `alias.func()` and `alias.global_var`)
  - Selective import: `use "path/to/mod.vl" :> { Sym1, Sym2 }`
  - Selective import with rename: `use "path/to/mod.vl" :> { Sym1 :> NewName, Sym2 }`
* **Scoping Guarantee:** The compiler enforces strict lexical and semantic encapsulation: aliased modules block bare access, selective imports reject unlisted symbols, and renamed symbols hide the original symbol name in the importer's scope.

### 11.6 Expression Defer

* **Status:** Resolved in Task 77.6 (see §2.18). Both single-expression defer (`defer fs.close(file)`) and multi-statement block defer (`defer { ... }`) are fully supported, executing in strict LIFO order upon scope exit. Control transfer statements (`return`, `break`, `continue`, `fail`) remain strictly prohibited inside defer.

---

