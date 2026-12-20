## 5. Pointers & Memory Semantics

### 5.1 Address-Of (`@`)
The `@` operator placed before an expression takes its memory address:
```rust
mut x: i32 = 42
ptr: @i32 = @x  // ptr holds the memory address of x
```

### 5.2 Auto-Dereferencing Member Access (`.`)
When accessing fields of a struct through a pointer, developers write `.`:
```rust
data Player {
    health: i32
}

act heal(p: @Player, amount: i32) {
    p.health += amount  // Emits: p->health += amount;
}
```

### 5.3 Direct Pointer Value Dereferencing (`.@`)
To read or overwrite the raw value pointed to by a pointer:
```rust
mut val: i32 = 10
p: @i32 = @val
p.@ = 25  // Overwrite memory pointed to by p (emits *p = 25;)
```

### 5.4 The `zone` Memory Allocator
A `zone` block defines a hardware-level bump arena:
* **Mechanism**: 
  1. Entering a `zone` saves the current arena offset (the watermark).
  2. Allocations via `mem.alloc` simply advance the offset ($O(1)$ pointer bump).
  3. Exiting the `zone` restores the saved offset ($O(1)$ instant reset).
* **Guarantees**: Zero GC pauses, zero fragmentation, zero memory leaks.
* **Zone Escape Analysis**: The compiler statically ensures that pointers allocated in an inner `zone` or stack addresses cannot escape into outer variables or return values.

<!-- not-compiled -->
```rust
zone {
    // Allocated on the active thread-local arena
    particles: @Particle = mem.alloc(@Particle, 1000)
    
    // Work with particles...
} // All allocations wiped in 1 CPU instruction here!
```

### 5.5 The `mem.*` Intrinsic Surface
The `mem` namespace is a **closed set** of fourteen compiler intrinsics. A call
to any other member is a compile-time error, so a typo can never reach C
generation or the runtime:

| Member | Signature | Result |
| :--- | :--- | :--- |
| `mem.alloc` | `(count)` or `(@Type, count)` | `@u8` or `@Type` |
| `mem.heap_alloc` | `(count)` or `(@Type, count)` | `@u8` or `@Type` |
| `mem.free` | `(pointer-or-heap-string)` | `void` |
| `mem.realloc` | `(pointer, @Type, count)` | `@Type` |
| `mem.copy` | `(pointer dest, pointer src, byte count)` | `void` |
| `mem.move` | `(pointer dest, pointer src, byte count)` | `void` |
| `mem.set` | `(pointer dest, byte value, byte count)` | `void` |
| `mem.overlaps` | `(pointer a, pointer b, byte count a, byte count b)` | `bool` |
| `mem.used` | `()` | `usize` |
| `mem.heap_used` | `()` | `usize` |
| `mem.current` | `()` | `@Allocator` |
| `mem.alloc_with` | `(allocator, @Type, count)` | `@Type` |
| `mem.create_arena` | `(capacity)` | `@Allocator` |
| `mem.destroy_arena` | `(arena)` | `void` |
| `mem.volatile_read` | `(pointer)` | `@Type` (element type) |
| `mem.volatile_write` | `(pointer, value)` | `void` |

* `mem.alloc` bumps the active `zone` arena; `mem.heap_alloc` takes a persistent
  block from the shared ledger. The one-argument form allocates bytes, the
  two-argument form allocates `count` elements of `@Type`.
* `mem.copy`, `mem.move`, and `mem.set` count **bytes**, not elements, and
  mirror `memcpy`, `memmove`, and `memset`. A statically negative count is
  rejected at compile time; a variable-held negative count fails at runtime.
* `mem.overlaps(a, b, len_a, len_b)` returns true if byte regions $[a, a + len_a)$
  and $[b, b + len_b)$ overlap.
* Overlapping regions are only permitted through `mem.move` (the designated
  overlapping-safe primitive). In Debug builds (`--debug`), `mem.copy` asserts
  non-overlap between destination and source buffers and aborts with a fatal
  diagnostic (`Velo Fatal Error: mem.copy destination and source overlap (use mem.move instead)!`)
  if they overlap; in Release builds, raw C `memcpy` behavior is invoked.
* `mem.free` accepts raw pointers and heap strings (`str.heap_*` returns an
  owning `string`). Freeing `null` is a safe no-op.
* `mem.free` and `mem.realloc` enforce provenance verification by default. Every
  heap allocation prepends a 16-byte header containing payload length and magic tag
  (`VELOHEAP` = `0x56454C4F48454150ULL`). On free or realloc, the runtime verifies:
  1. Pointer alignment and range (must be aligned to 8 bytes and >= 4096).
  2. Pointer source (must not point into an active `zone` bump arena).
  3. Header magic tag: must match `VELOHEAP`. Passing an already-freed pointer
     (tombstoned with `VELOFREE` = `0x56454C4F46524545ULL`) or invalid/stack address
     fails with an explanatory fatal error.
* Passing `--unsafe-heap` to `velo run`, `velo build`, `velo test`, or `velo emit-c`
  bypasses the 16-byte header and provenance checks (`#define VELO_UNSAFE_HEAP 1`)
  for zero-overhead hot paths where raw `free()` / `realloc()` speed is paramount.

```rust
use std.io
use std.mem

act main() {
    let buf: @u8 = mem.heap_alloc(@u8, 16)
    mem.set(buf, 7, 16)
    let grown: @u8 = mem.realloc(buf, @u8, 32)
    let held: usize = mem.heap_used()
    io.println("held={held}")
    mem.free(grown)
}
```

### 5.6 Unknown `mem.*` Members
An unknown member reports the closed set and never reaches code generation:

<!-- not-compiled -->
```
unknown mem member 'malloc' (functions: alloc, heap_alloc, free, realloc, copy,
move, set, overlaps, used, heap_used, current, alloc_with, create_arena, destroy_arena,
volatile_read, volatile_write)
```

### 5.7 Out-of-Memory Behaviour
Allocation in Velo is **fail-stop**. The `mem.*` intrinsics return `@T` or `@u8`
— never an optional — so there is no language-level way to observe a failed
allocation. Rather than hand back a `null` that the caller would immediately
dereference, the runtime prints a diagnostic to stderr and terminates with a
non-zero exit status.

| Condition | Diagnostic | Outcome |
| :--- | :--- | :--- |
| Arena or heap allocation fails | `Velo Fatal Error: Zone Arena allocation failed (<n> bytes)` / `Velo Fatal Error: Out of Heap Memory` | process exits |
| `zone` / `mem.create_arena` exceeds a fixed budget | `Velo Fatal Error: Zone Arena Out of Memory (...)` / `Velo Fatal Error: Allocator Out of Memory (...)` | process exits |
| `size * count` would overflow | `Velo Fatal Error: Allocation size overflow (...)` | process exits |
| `zone` capacity is `0` | `Velo Fatal Error: Zone Arena capacity must be > 0` | process exits |
| A watermark stack push cannot grow | `Velo Fatal Error: Zone Arena Watermark Stack OOM` | process exits |
| `mem.copy`/`move`/`set`/`realloc` receive a negative count | `Velo Fatal Error: mem.<op> got a negative byte count` | process exits |
| `mem.copy` regions overlap in Debug mode | `Velo Fatal Error: mem.copy destination and source overlap (use mem.move instead)!` | process exits |
| `mem.free` on zone arena pointer | `Velo Fatal Error: mem.free called with non-heap pointer (pointer is in zone arena)!` | process exits |
| `mem.free` on already-freed pointer (double free) | `Velo Fatal Error: mem.free called on already-freed pointer (double free)!` | process exits |
| `mem.free` on invalid/stack/foreign pointer | `Velo Fatal Error: mem.free called with invalid pointer (not a valid heap allocation)!` | process exits |
| `mem.realloc` on zone arena pointer | `Velo Fatal Error: mem.realloc called with non-heap pointer (pointer is in zone arena)!` | process exits |
| `mem.realloc` on already-freed pointer | `Velo Fatal Error: mem.realloc called on already-freed pointer!` | process exits |
| `mem.realloc` on invalid/stack/foreign pointer | `Velo Fatal Error: mem.realloc called with invalid pointer (not a valid heap allocation)!` | process exits |

The consequences for user code:

* **Budget explicitly when failure matters.** `mem.create_arena(capacity)` gives
  an arena with a fixed budget; exceeding it is a diagnosed failure rather than
  an unbounded request. With the implicit thread-local arena, compare
  `mem.used()` against your own ceiling before a large allocation.
* **No partial results.** The process does not continue with a truncated buffer
  or a half-initialised structure, so there is no "check for null and carry on"
  idiom to learn — and no way to accidentally skip the check.
* **Defensive paths reset, they do not guess.** An invalid watermark index is
  treated as corruption: the arena is reset to empty rather than rewound to a
  plausible guess, so a bookkeeping bug surfaces instead of hiding.

See `SECURITY.md` § Out-of-Memory Policy for the full per-site table and the
rationale.

---

