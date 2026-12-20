## 6. String Subsystem & Operations

### 6.1 String Interpolation
Strings containing `{expression}` syntax are desugared at compile time into formatted output:

<!-- not-compiled -->
```rust
name = "Velo"
speed = 100
io.println("Running {name} at {speed}% speed!")
```

Arbitrary expressions, function calls, and UFCS methods are supported inside `{}`:
```rust
io.println("Next power of two: {calc_next(speed)}")
```

### 6.2 Native String Concatenation (`+` and `+=`)
Velo supports native string concatenation using binary `+` and in-place `+=`:

```rust
let first = "Hello, "
let full = first + "world!"     // allocates in active zone/heap

mut banner = "Velo"
banner += " v2.0"
```

Concatenation automatically computes the combined string length, allocates the required memory in the active arena, and copies bytes with guaranteed null-termination.

### 6.3 The `str.*` Intrinsic Surface
The `str` namespace is a **closed set** of eighteen compiler intrinsics. A call
to any other member is a compile-time error:

| Member | Signature | Result | Storage |
| :--- | :--- | :--- | :--- |
| `str.len` | `(string s)` | `usize` | — |
| `str.contains` | `(string s, string sub)` | `bool` | — |
| `str.starts_with` | `(string s, string prefix)` | `bool` | — |
| `str.ends_with` | `(string s, string suffix)` | `bool` | — |
| `str.index_of` | `(string s, string needle)` | `i64` | — |
| `str.trim` | `(string s)` | `string` | active zone |
| `str.heap_trim` | `(string s)` | `string` | heap |
| `str.to_upper` | `(string s)` | `string` | active zone |
| `str.heap_to_upper` | `(string s)` | `string` | heap |
| `str.to_lower` | `(string s)` | `string` | active zone |
| `str.heap_to_lower` | `(string s)` | `string` | heap |
| `str.replace` | `(string s, string old, string new)` | `string` | active zone |
| `str.heap_replace` | `(string s, string old, string new)` | `string` | heap |
| `str.concat` | `(string a, string b)` | `string` | active zone |
| `str.heap_concat` | `(string a, string b)` | `string` | heap |
| `str.split` | `(string s, string delimiter)` | `shelf[string]` | active zone |
| `str.format` | `(string fmt, ...)` | `string` | active zone |
| `str.heap_format` | `(string fmt, ...)` | `string` | heap |

* The `heap_*` family allocates on the persistent heap and must be released with
  `mem.free`. The un-prefixed family allocates in the active `zone` arena and is
  reclaimed automatically when that zone exits.
* `str.format` uses `printf`-style specifications when the format string has no
  `{...}` interpolation. The checker validates that the number of `%`
  conversions matches the number of additional arguments.
* `str.split` returns a `shelf[string]` of arena-backed tokens; it is not a
  `string` and does not support `str.*` members.

```rust
use std.io
use std.str

act main() {
    let raw = "  Velo  "
    let clean: string = str.trim(raw)
    let upper: string = str.to_upper(clean)
    let loud: string = str.heap_concat(upper, "!")
    let idx: i64 = str.index_of(loud, "ELO")
    let n: usize = str.len(loud)
    io.println("{loud} idx={idx} len={n}")
}
```

### 6.4 Unknown `str.*` Members
An unknown member reports the closed set and never reaches code generation:

<!-- not-compiled -->
```
unknown str member 'substr' (functions: len, contains, starts_with, ends_with,
index_of, trim, heap_trim, to_upper, heap_to_upper, to_lower, heap_to_lower,
replace, heap_replace, concat, heap_concat, split, format, heap_format)
```

Internal runtime helpers such as `velo_str_eq` and `velo_str_nonnull` are **not**
members. Reaching them through `str.*` is an unknown-member error, not a C
codegen failure.

---

