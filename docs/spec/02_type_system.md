## 2. Type System

### 2.1 Primitive Types
Velo requires explicit bit sizes to guarantee cross-platform predictability:

| Type | Description | Size | C Equivalent |
| :--- | :--- | :--- | :--- |
| `i8`, `i16`, `i32`, `i64` | Signed integers | 1, 2, 4, 8 bytes | `int8_t`, `int16_t`, `int32_t`, `int64_t` |
| `u8`, `u16`, `u32`, `u64` | Unsigned integers | 1, 2, 4, 8 bytes | `uint8_t`, `uint16_t`, `uint32_t`, `uint64_t` |
| `f32`, `f64` | IEEE 754 floating-point | 4, 8 bytes | `float`, `double` |
| `f32x4`, `i32x4` | 128-bit hardware SIMD vectors | 16 bytes | `__m128`, `__m128i` / vector extensions |
| `bool` | Boolean (`true` or `false`) | 1 byte | `bool` (`stdbool.h`) |
| `usize`, `isize` | Pointer-sized integers | 4 or 8 bytes | `size_t`, `ptrdiff_t` |
| `string` | UTF-8 string view/slice | Pointer + Length | `const char*` (in C99) |
| `void` | Absence of value | 0 bytes | `void` |

#### Integer Overflow Policy
Velo specifies **two's-complement wraparound arithmetic by default** for all signed integer types (`i8`, `i16`, `i32`, `i64`, `isize`) and unsigned integer types (`u8`, `u16`, `u32`, `u64`, `usize`) across standard arithmetic operators (`+`, `-`, `*`).

* **Predictable Semantics:** Signed integer overflow in Velo is well-defined modular arithmetic and never invokes C undefined behaviour (UB). For example, `2147483647_i32 + 1 == -2147483648_i32`, and `9223372036854775807_i64 + 1 == -9223372036854775808_i64`.
* **Toolchain Enforcement:** When compiling via GCC or Clang, the compiler backend automatically emits the `-fwrapv` flag, ensuring the C backend compiler does not optimize away overflow checks or assume that signed overflow cannot occur. On MSVC, two's-complement wrapping is the guaranteed native representation.
* **Checked and Saturating Arithmetic:** Applications requiring explicit overflow detection or clamp-on-overflow semantics should use the `std.math.int` standard library module:
  * Saturating arithmetic: `add_sat_*`, `sub_sat_*`, `mul_sat_*`.
  * Checked arithmetic: `checked_add_*`, `checked_sub_*`, `checked_mul_*`, `checked_div_*`, `checked_rem_*` (returns `bool` indicating whether the calculation completed without overflow, storing the wrapped value into an out-pointer `@T`).

### 2.2 Pointer Types (`@T`)
A pointer to a type `T` is denoted as `@T`:
* `@i32`: Pointer to a 32-bit integer (emits `int32_t*` in C).
* `@Particle`: Pointer to a `Particle` struct (emits `Particle*` in C).
* `@@f32`: Pointer to a pointer to a 32-bit float (emits `float**` in C).

### 2.3 User-Defined Types (`data`)
Composite types are declared with the `data` keyword. They have guaranteed flat C-ABI memory layouts:

```rust
data Point {
    x: f32
    y: f32
}
```

### 2.4 First-Class Enums & Tagged Unions (`kind`)
Sum types and enumerations are declared using the 4-letter `kind` keyword. Velo supports pure scalar enums, explicit discriminants, and payload-bearing tagged unions:

```rust
// 1. Pure scalar enum (0 overhead, int32_t in C)
kind Direction {
    North
    East
    South
    West
}

// 2. Enum with explicit discriminants
kind HttpStatus {
    Ok = 200
    NotFound = 404
}

// 3. Tagged union with single and multi-field payloads
kind Event {
    Quit
    KeyDown: i32
    Click(button: i32, x: f32, y: f32)
}
```

#### Instantiation & Dot-Shorthand:
* Contextual dot-shorthand is supported whenever the target type is known:
  ```rust
  let d: Direction = .North
  let e: Event = .KeyDown(65)
  let click: Event = .Click(1, 100.0, 200.0)
  ```
* Fully-qualified syntax is always valid: `Direction.North`, `Event.Quit`.
* Pure enums lower directly to C99 `int32_t` scalar values.
* Tagged unions lower to a C99 `struct` containing `int32_t kind;` and a payload `union { ... } as;`.

### 2.5 Generics & Parametric Polymorphism
Velo provides zero-runtime-cost parametric polymorphism using square-bracket generic parameters (`[T]`, `[K, V]`). Generic templates for data structs, kinds (tagged unions), and functions are monomorphized into specialized C99 code at compile-time:

#### Generic Structs (`data`):
```rust
data Box[T] {
    value: T
}

data Pair[K, V] {
    key: K
    val: V
}
```

#### Generic Tagged Unions (`kind`):
```rust
kind Option[T] {
    None
    Some: T
}
```

#### Generic Functions (`act`):
```rust
act min[T](a: T, b: T) -> T {
    if a < b { return a }
    return b
}

act swap[T](a: @T, b: @T) {
    let tmp = a.@
    a.@ = b.@
    b.@ = tmp
}
```

#### Instantiation & Type Inference:
* **Struct & Kind Literals**: Instantiated using concrete type arguments:
  ```rust
  let b: Box[i32] = Box[i32]{ value: 42 }
  let opt: Option[string] = .Some("ready")
  ```
* **Call-Site Type Inference**: Generic functions can be called directly without explicit type arguments; Velo automatically infers `T` from argument types:
  <!-- not-compiled -->
  ```rust
  let m = min(15, 25) // infers T = i32 -> calls min_i32
  ```
* **Explicit Type Arguments**: Can also be supplied explicitly:
  <!-- not-compiled -->
  ```rust
  let mf = min[f32](3.14, 2.71) // calls min_f32
  ```
* **Zero Overhead**: Generics are monomorphized into specialized C99 functions and types (`Box_i32`, `Option_string`, `min_i32`, `Pair_string_i32`) with zero runtime indirection or virtual method table overhead.

### 2.6 Function Pointers & First-Class Callbacks (`act(...) -> Ret`)
Velo supports first-class function pointer types using the canonical `act(...) -> Ret` syntax, harmonizing directly with the function definition keyword `act`.

#### Function Type Signatures:
<!-- not-compiled -->
```rust
act(i32, i32) -> i32        // Takes two i32, returns i32
act(@Button) -> void         // Takes pointer to Button, returns void
act() -> void                // Takes no arguments, returns void
```

#### Storing & Passing Function Pointers:
Named functions can be referenced as expressions and stored in variables or passed as arguments to higher-order functions:
<!-- not-compiled -->
```rust
act add(a: i32, b: i32) -> i32 { return a + b }

let op: act(i32, i32) -> i32 = add
let res = op(10, 20) // Direct execution: 30

act apply_binary(a: i32, b: i32, op: act(i32, i32) -> i32) -> i32 {
    return op(a, b)
}
let sum = apply_binary(7, 8, add)
```

#### Struct Callback Fields & Vtables:
Structs can store function pointer fields for callbacks, event handlers, and manual vtables:
<!-- not-compiled -->
```rust
data Button {
    id: i32
    label: string
    on_click: act(@Button) -> void
}

mut btn = Button{ id: 101, label: "OK", on_click: handle_click }

// Null checking & direct invocation
if btn.on_click != null {
    btn.on_click(@btn)
}
```

#### Inline Anonymous Functions & Fat-Arrow Syntax:
Velo supports first-class anonymous functions (`act`) using both single-expression fat-arrow syntax (`=>`) and multi-statement block syntax:

* **Single-Expression Fat-Arrow Form (`act(params...) => expr`):**
  Omitting the return type infers it automatically from the return expression:
  ```velo
  let doubler = act(x: i32) => x * 2
  let sum = act(a: i32, b: i32) => a + b
  ```

* **Fat-Arrow Form with Explicit Return Type (`act(params...) -> Ret => expr`):**
  ```velo
  let add_ten = act(x: i32) -> i32 => x + 10
  ```

* **Full Block Anonymous Function Form (`act(params...) [-> Ret] { body }`):**
  If `-> Ret` is omitted, the return type defaults to `void`:
  <!-- not-compiled -->
  ```velo
  btn.on_click = act(b: @Button) {
      io.println("Clicked button: {b.id}")
  }

  let calc = act(x: i32, y: i32) -> i32 {
      return x * 2 + y
  }
  ```

* **Named Fat-Arrow Functions (`act name(params...) [-> Ret] => expr`):**
  Named function declarations also support single-expression fat-arrow syntax:
  ```velo
  act square(x: i32) => x * x
  act cube(x: i32) -> i32 => x * x * x
  ```

* **Passing Anonymous Acts to Higher-Order Functions:**
  Anonymous acts can be passed directly as arguments to any function expecting a matching `act(...) -> Ret` function pointer:
  <!-- not-compiled -->
  ```velo
  act apply_int(val: i32, f: act(i32) -> i32) -> i32 {
      return f(val)
  }

  let result = apply_int(7, act(n: i32) => n * 3) // 21
  ```

### 2.7 Method Syntax / Uniform Function Call Syntax (UFCS)
Velo supports pure Uniform Function Call Syntax (UFCS) without requiring `class`, `impl`, or object-oriented keywords. Any top-level function whose first parameter matches the receiver type can be called using method syntax (`receiver.method(args...)`):

<!-- not-compiled -->
```rust
data Vector2 {
    x: f32
    y: f32
}

act length_sq(v: Vector2) -> f32 {
    return v.x * v.x + v.y * v.y
}

act scale(v: @Vector2, factor: f32) {
    v.x *= factor
    v.y *= factor
}

mut vec = Vector2{ x: 3.0, y: 4.0 }

// Direct UFCS calls:
let len = vec.length_sq()    // calls length_sq(vec) -> 25.0
vec.scale(2.0)              // auto-borrows address: scale(&vec, 2.0)
```

#### Auto-Referencing and Auto-Dereferencing:
* **Auto-Borrow (`&`)**: If the target function expects a pointer `@T` and the caller provides an lvalue of value type `T`, the compiler automatically passes the address of the receiver (`&receiver`).
* **Auto-Dereference (`*`)**: If the target function expects a value `T` and the caller provides a pointer `@T`, the compiler automatically dereferences the pointer (`*receiver`).
* **Direct Match**: If the receiver type already matches the first parameter type (e.g. pointer-to-pointer or value-to-value), it is passed directly without transformation.

#### Struct Field Priority:
Struct fields always take priority over free functions with the same name. If a struct has a function pointer field `on_click`, invoking `btn.on_click(...)` calls the struct's callback field, not a top-level `act on_click(...)`.

### 2.8 Operator Overloading (`act op <symbol>`)
Velo enables custom types (such as game math vectors, matrices, and colors) to overload standard binary and unary operators using the punchy 2-letter `op` prefix. Overloaded operators compile directly to specialized C99 function calls with zero overhead.

```rust
data Vector2 {
    x: f32
    y: f32
}

// 1. Binary addition: Vector2 + Vector2
act op +(a: Vector2, b: Vector2) -> Vector2 {
    return Vector2{ x: a.x + b.x, y: a.y + b.y }
}

// 2. Scalar multiplication: Vector2 * f32 and f32 * Vector2
act op *(v: Vector2, s: f32) -> Vector2 {
    return Vector2{ x: v.x * s, y: v.y * s }
}
act op *(s: f32, v: Vector2) -> Vector2 {
    return Vector2{ x: v.x * s, y: v.y * s }
}

// 3. Unary negation
act op -(v: Vector2) -> Vector2 {
    return Vector2{ x: -v.x, y: -v.y }
}

// 4. Equality comparisons
act op ==(a: Vector2, b: Vector2) -> bool {
    return a.x == b.x and a.y == b.y
}
```

Compound assignments (`pos += vel`) automatically desugar into `pos = pos + vel`, calling the overloaded `+` operator.

### 2.9 Advanced Struct Features (Type Aliases, Field Defaults, `#align`/`#packed`)

#### Type Aliases (`aka Name = T`):
A type alias gives a primitive type a domain-specific name:
```rust
aka EntityId = u64
aka HealthPoints = i32
aka TexBuf = @u8

let entity: EntityId = 42
let next = entity + 1   // alias resolves to u64 statically
```

#### Default Field Initializers:
Struct fields may declare constant default initializers:
```rust
data Vec4 {
    x: f32 = 0.0
    y: f32 = 0.0
    z: f32 = 0.0
    w: f32 = 1.0
}

let v = Vec4{ x: 2.5 }   // v.y == 0.0, v.z == 0.0, v.w == 1.0
```

#### Struct Layout Attributes (`#align(N)` / `#packed`):
<!-- not-compiled -->
```rust
data Vec4 #align(16) { ... }    // struct __attribute__((aligned(16))) Vec4 { ... };
data Blob #packed { ... }       // struct __attribute__((packed)) Blob { ... };
data Item #align(64) #packed { ... }
```

---

### 2.10 Fixed-Size Stack Arrays (`[N]T`)

Velo supports first-class fixed-size stack arrays (`[N]T`), providing deterministic $O(1)$ zero-overhead allocation on the native call stack without heap or arena overhead:

```rust
// 1. Stack buffer declaration (zero-initialized)
mut packet: [64]u8

// 2. Direct element assignment and indexing
packet[0] = 0xAA as u8
packet[1] = 0x55 as u8

// 3. Array properties: .len and .ptr
let count: usize = packet.len   // 64
let raw: @u8 = packet.ptr       // pointer to first element

// 4. Array literals
let primes: [4]i32 = [2, 3, 5, 7]

// 5. Value copy
mut backup: [64]u8
backup = packet                 // lowers to memcpy(backup, packet, sizeof(packet))
```

#### Semantic Rules:
* **Size Constraint**: The array length `N` must be an integer constant strictly greater than 0 (`N > 0`).
* **Compile-Time Bounds Checking**: Constant index expressions (`arr[idx]`) are validated at compile-time. Accessing an index where `idx >= N` or `idx < 0` produces a compile-time error: `[Velo Error] Array index out of bounds`.
* **Mutability Enforcement**: Elements of an array declared with `let` cannot be modified (`cannot assign to element of immutable variable`).
* **Pointer Decay & Compatibility**: A fixed-size array `[N]T` automatically decays to `@T` and `@void` when passed to functions expecting a raw pointer.
* **Function Parameters**: Arrays passed by value (`act handle(buf: [64]u8)`) emit standard C parameter declarations `uint8_t buf[64]`.
* **Struct Embedding**: Structs may contain embedded array fields (`data Header { magic: [4]u8 }`), maintaining flat C memory layout.

---

### 2.11 First-Class Tuples & Multiple Return Values (`-> (A, B)`)

Functions in Velo can return multiple values simultaneously using first-class tuples. Tuples require zero heap allocations and lower to anonymous C99 value structs:

<!-- not-compiled -->
```rust
// 1. Function returning multiple values
act div_rem(n: i32, d: i32) -> (i32, i32) {
    return (n / d, n % d)
}

// 2. Tuple destructuring declaration
let (quotient, remainder) = div_rem(10, 3)

// 3. Mutable destructuring
mut (x, y) = (100, 200)
x += 5

// 4. Wildcard discard (_)
let (result, _) = div_rem(50, 8)

// 5. Positional member access (.0, .1)
let pair = (42, "velo")
let first = pair.0              // 42
let second = pair.1             // "velo"
```

#### Semantic Rules:
* **Tuple Types**: Denoted as `(T0, T1, ...)`.
* **Tuple Literals**: Constructed with parenthesized expressions containing at least one comma: `(e0, e1, ...)`. Single-element grouping expressions `(expr)` remain grouping expressions.
* **Evaluation Guarantee**: During tuple destructuring (`let (a, b) = expr`), the right-hand side expression `expr` is evaluated strictly once into a scoped temporary before binding to variables.
* **Zero Overhead**: Tuples are lowered to lightweight mangled structs (`_Velo_Tuple_T0_T1`) passed and returned directly by value in CPU registers or the stack per the standard platform C-ABI.

---

### 2.12 Optional Types & Compile-Time Null Safety (`?T`)

Velo enforces compile-time null safety using optional types (`?T`). Variables that can hold `null` must be explicitly declared as optional:

```rust
// 1. Optional declarations
mut maybe_name: ?string = null
mut maybe_count: ?i32 = 42

// 2. Direct property checking
if maybe_count.has {
    let val = maybe_count.val   // explicit unwrapping
}
```

#### Flow-Sensitive Type Narrowing:
Velo features flow-sensitive type narrowing. Inside a null-check guard (`if x != null`), the compiler automatically narrows `x` from `?T` to `T`, allowing direct field, method, and operator access without manual unwrapping:

<!-- not-compiled -->
```rust
data Node {
    val: i32
    name: string
}

act process_node(opt: ?@Node) -> i32 {
    // Early exit guard clause narrows 'opt' for the remainder of the block
    if opt == null { return 0 }

    // 'opt' is statically narrowed to @Node here:
    return opt.val + opt.name.len()
}
```

#### Rules & Lowering:
* **Pointer Optionals (`?@T`, `?string`)**: Directly lower to C pointers (`T*`), where `null` maps to `NULL` with zero overhead.
* **Value Optionals (`?i32`, `?bool`, `?Struct`)**: Lower to an unboxed struct `_Velo_Opt_T` containing `bool has;` and `T val;`.
* **Conjunctions**: Conjunctions `if a != null and b != null` simultaneously narrow both `a` and `b`.

---

### 2.13 Algebraic Outcome Types & Error Handling (`T or E`)

Velo eliminates runtime exceptions and unhandled panics by providing first-class algebraic outcome types (`T or E`), representing either a successful value `T` or an error payload `E`:

<!-- not-compiled -->
```rust
// 1. Function returning an outcome type
act parse_port(s: string) -> i32 or string {
    if s.len() == 0 {
        fail "port string is empty"     // constructs error outcome and returns
    }
    let port = s.to_i32()
    if port < 1 or port > 65535 {
        fail "port out of range"
    }
    return port                         // constructs success outcome
}

// 2. Error propagation with 'or return'
act start_server(port_str: string) -> bool or string {
    // Unwraps port on success; immediately returns error on failure:
    let port = parse_port(port_str) or return

    io.println("Server listening on port {port}")
    return true
}

// 3. Fallback defaults and outcome chaining ('or <fallback>')
let port_or_default = parse_port(port_str) or 8080
let chained = parse_port("bad") or parse_port("443") or 80

// 4. Inline error catch/transform ('or |err| { ... }' / 'or |err| <expr>')
let recovered = parse_port(port_str) or |err| {
    io.println("fallback after: {err}")
    0
}

// 5. Contextual propagation ('or wrap') and zero-boilerplate promotion to Error
let cfg = fs_try_read_file("app.cfg") or wrap "loading application config"
let port_val = parse_port("8080").unwrap_or(80)
let explicit_val = parse_port("8080").expect("valid default port required")

// 6. Explicit inspection via .ok, .val, .err, .is_ok(), .is_err()
let outcome = parse_port("8080")
if outcome.ok {
    io.println("Valid port: {outcome.val}")
} else {
    io.println("Error: {outcome.err}")
}
```

#### Semantic Rules:
* **`fail <expr>` Statement**: Can only be used inside a function whose return type is an outcome `T or E`. Constructs an error variant with the given error payload and immediately exits the function.
* **`or return` Operator**: Evaluates an outcome expression. If `outcome.ok` is `true`, it evaluates to `outcome.val`. If `outcome.ok` is `false`, it propagates `fail outcome.err` (auto-promoting `string`/`i32` errors into `std.error.Error` when the caller returns `T or Error`, or invoking a 1-arg `to_error`/`from_error`/`to_<Outer>`/`from_<Inner>` converter) out of the calling function, running active `defer` cleanups.
* **`or wrap <ctx>` Operator**: Contextual lazy propagation. On `.ok == false`, attaches `<ctx>` + compile-time file/line trace provenance onto `Error` (or prepends `<ctx>: ` for `T or string`) and propagates with `defer` cleanup. Never evaluates `<ctx>` on `.ok == true`.
* **`or <fallback>` Operator**: Evaluates its left operand once; `<fallback>` is strictly short-circuited and evaluated only when `.ok == false`. Supports outcome chaining (`a or b or default`) and integer literal adaptation.
* **`or |err| { ... }` Catch Handler**: Binds an immutable `err: E` variable scoped to the handler. Supports diverging (`fail`, `return`, `break`, `continue`), inline expression recovery (`or |err| <expr>`), and trailing block result expressions of type `T`.
* **Outcome Combinators & Traps**: Every `T or E` supports `.is_ok()`, `.is_err()`, `.unwrap_or(fallback)`, `.expect(msg)`, `.unwrap()`, and `!` (panicking cleanly with `[Velo Panic] ... (at file:line:col)` and exit code `1`).
* **Unused Outcomes (`VELO-E0023`)**: Bare statement calls returning `T or E` emit compiler warning `VELO-E0023` by default and fail compilation under `--strict-safety`. Explicit `let _ = expr` suppresses the warning without creating a runtime binding.
* **Standard Composable Errors & Stdlib Companion APIs (`std.error`, `std.fs`, `std.os`)**: `std.error` provides `ErrorKind`, `Error` (`code`, `kind`, `message`, `context`, `cause`, `at_file`, `at_line`, `trace`), and `error_format_trace`; `std.fs` and `std.os` expose companion `fs_try_*` / `os_try_*` APIs returning `T or Error`.
* **Combined Destructuring**: Seamlessly integrates with tuples: `let (data, bytes) = read_socket() or return`.

### 2.14 Integer Literals & Unsuffixed Literal Type Ladder

#### 2.14.1 Literal Bases & Syntax
Velo supports integer literals in four numerical bases, with optional digit separators (`_`) for enhanced readability:
* **Decimal**: digits `0-9` (e.g. `42`, `1_000_000`).
* **Hexadecimal**: prefix `0x` or `0X` followed by hex digits `0-9`, `a-f`, `A-F` (e.g. `0xFF`, `0xDead_Beef`).
* **Binary**: prefix `0b` or `0B` followed by binary digits `0` or `1` (e.g. `0b1010`, `0b11111111_00000000`).
* **Octal**: prefix `0o` or `0O` followed by octal digits `0-7` (e.g. `0o755`, `0o17777777777`).

All integer literals are verified at compile time to fit within the 64-bit unsigned magnitude range `[0, 18446744073709551615]`. Values exceeding $2^{64}-1$ trigger a loud compile-time error. Empty literals (`0x`, `0b`, `0o`) and literals containing invalid digits (e.g. `0b102`, `0o78`) are strictly rejected.

#### 2.14.2 Explicit Suffixes (Strict Typing)
Integer literals may carry an explicit type suffix designating their exact static type:
* Signed: `i8`, `i16`, `i32`, `i64`, `isize` (e.g. `100i8`, `-42i64`, `0isize`).
* Unsigned: `u8`, `u16`, `u32`, `u64`, `usize` (e.g. `255u8`, `1000u32`, `0xFFu64`, `64usize`).

When an explicit suffix is supplied, the literal's static type is strictly pinned to that type. No implicit widening, narrowing, or cross-family conversions are permitted:
```rust
let a = 100u64         // Type is strictly u64
let b: u32 = 100u64    // Compile Error: Cannot implicitly convert 'u64' to narrower type 'u32'
```

#### 2.14.3 Unsuffixed Literal Type Ladder
When an integer literal has no explicit type suffix, its inferred static type is determined by the unsuffixed literal type ladder:
1. **Fits `i32`**: Values in `[-2147483648, 2147483647]` are inferred as `i32`.
2. **Else fits `i64`**: Values in `[-9223372036854775808, 9223372036854775807]` are inferred as `i64`.
3. **Else fits `u64`**: Positive values in `[9223372036854775808, 18446744073709551615]` are inferred as `u64`.
4. **Out of Range**: Values outside `[-9223372036854775808, 18446744073709551615]` trigger a compile-time overflow error.

```rust
let a = 42                   // Inferred as i32 (fits i32)
let b = 2147483648           // Inferred as i64 (exceeds INT32_MAX, fits i64)
let c = 0x80000000           // Inferred as i64 (2147483648 fits i64)
let d = 9223372036854775808  // Inferred as u64 (exceeds INT64_MAX, fits u64)
let e = -2147483648          // Inferred as i32 (INT32_MIN fits i32)
let f = -9223372036854775808 // Inferred as i64 (INT64_MIN fits i64)
```

#### 2.14.4 Contextual Literal Adaptation
To maintain clean ergonomics without compromising type safety, unsuffixed integer literals adapt to the target integer type of their enclosing context (variable annotations, struct fields, assignments, returns, and function arguments) if and only if the constant value fits within the target type's representable range:
```rust
let x: u8 = 255              // OK: 255 fits in u8
let y: u8 = 256              // Compile Error: Integer literal '256' out of range for type 'u8'
let z: i64 = -9223372036854775808 // OK: fits in i64
let w: usize = 2305843009213693952 // OK: fits in usize
```

---

### 2.15 Static Contracts & Generic Constraints (`pact`)

Velo supports compile-time static contracts and interface constraints using the unique, punchy 4-character keyword `pact`. A `pact` defines a set of required method signatures that a concrete type must satisfy:

```velo
// 1. Defining a static contract (pact)
pact Printable {
    act print(self: @Self) -> void
}

pact Measurable {
    act area(self: @Self) -> i32
    act perimeter(self: @Self) -> i32
}
```

#### Generic Constraints (`[T: PactName]`):
Generic functions and data structures can constrain their type parameters using `: PactName`:

```velo
// 2. Generic function bounded by Printable
act display[T: Printable](item: @T) {
    item.print()
}

// 3. Multi-parameter generic function with pact bound
act pair_inspect[T: Printable, U](item: @T, tag: U) {
    item.print()
    io.println("Tag: {tag}")
}
```

#### Implementing a Pact:
In accordance with Velo's philosophy of structural elegance and zero boilerplate, types do not need explicit `implements` or `conforms` keywords. Any type that provides matching methods (via free functions using Uniform Function Call Syntax) automatically satisfies the pact:

<!-- not-compiled -->
```velo
data User {
    name: string
}

// Satisfies pact Printable for User
act print(u: @User) {
    io.println(u.name)
}

act main() {
    mut u = User{ name: "Alice" }
    display(@u) // Monomorphized static call, zero runtime overhead
}
```

#### Semantic Rules & Guarantees:
* **Zero Runtime Overhead**: Pacts are verified strictly at compile time during semantic analysis and monomorphization. No dynamic dispatch tables (vtables), pointer indirections, or runtime boxing overhead are introduced.
* **UFCS Receiver Flexibility**: Pact methods can be satisfied by functions accepting either pointer receivers (`@T`) or value receivers (`T`), taking full advantage of Velo's automatic referencing and dereferencing.
* **Deterministic Compiler Diagnostics**: When a concrete type fails to satisfy a pact constraint during generic instantiation, the compiler reports a clear, actionable error:
  <!-- not-compiled -->
  ```
  [Velo Error] semantic:<line>:<col> - Type '<ConcreteType>' does not satisfy pact '<PactName>': missing method '<method>'
  ```

---

### 2.16 Module Privacy & Export Control (`view`)

Velo enforces strict file-level modular encapsulation by default. To make a top-level declaration accessible to other modules that import the defining file via `use`, the declaration must be explicitly prefixed with the 4-character keyword `view` (short for *viewable* / *public view*):

```velo
// math.vl
view act add(a: i32, b: i32) -> i32 {
    return a + b
}

// Unmarked declarations are strictly private to this file
act internal_helper() -> i32 {
    return 42
}

view data Point {
    x: i32
    y: i32
}

view kind Status {
    Ok
    Err
}

view pact Serializable {
    act serialize(self: @Self) -> string
}

view let MAX_LIMIT: i32 = 1000
```

#### Module Privacy Rules:
* **Private by Default:** Any top-level `act`, `data`, `kind`, `pact`, or `let` without the `view` modifier is private to the file in which it is declared.
* **Prohibited on Non-Exportable Constructs:** Applying `view` to `use` or `test` declarations is a compile-time syntax error (`'view' cannot be applied to 'use'` / `'view' cannot be applied to 'test'`).
* **Cross-Module Access Enforcement:** Attempting to call a private function, instantiate/reference a private struct, access a private enum kind, reference a private pact, or read a private global variable from an importing file triggers a compile-time semantic error:
  <!-- not-compiled -->
  ```
  [Velo Error] semantic:<line>:<col> - '<Name>' is private to '<defining_file>' and cannot be accessed from '<importing_file>'
  ```
* **Intra-File Freedom:** Private declarations can be freely referenced anywhere within the file where they are defined.
* **Standard Library:** All public functions, structs, kinds, and constants across `std/` are exported with `view`.

---

### 2.17 Import Aliasing & Selective Imports (`:>`)

Velo uses the distinct, easy `:>` operator for import aliasing and selective symbol imports:

#### 1. Module Aliasing
Modules can be imported under a local namespace alias using `:> <alias>`:
<!-- not-compiled -->
```velo
use "std/math.vl" :> m

act main() {
    let r = m.add(10, 20)
    let pi = m.PI
}
```
* **Enforced Encapsulation:** When a module is imported under an alias, its declarations cannot be accessed bare from that importing file. Attempting bare access produces an informative compiler diagnostic:
  <!-- not-compiled -->
  ```
  [Velo Error] semantic:<line>:<col> - '<Sym>' is not imported into '<importer>' (module '<file>' is imported under alias '<alias>'; use '<alias>.<Sym>')
  ```

#### 2. Selective Imports
Specific declarations can be selectively imported using `:> { ... }`:
<!-- not-compiled -->
```velo
use "std/math.vl" :> { add, sub }

act main() {
    let a = add(10, 5) // OK
    let b = sub(10, 5) // OK
    // mul(10, 5)      // Compile Error: 'mul' is not imported from 'std/math.vl' into 'main.vl'
}
```
* **Strict Whitelist:** Only the explicitly listed symbols are brought into bare scope. Accessing unlisted symbols from the target file triggers:
  <!-- not-compiled -->
  ```
  [Velo Error] semantic:<line>:<col> - '<Sym>' is not imported from '<file>' into '<importer>'
  ```

#### 3. Selective Import with Renaming
Symbols within a selective import list can be renamed using `OrigName :> LocalAlias`:
<!-- not-compiled -->
```velo
use "calc.vl" :> { add :> calc_add, Point :> Coord }

act sum(c: Coord) -> i32 {
    return calc_add(c.x, c.y)
}
```
* **Original Name Hidden:** When a symbol is imported with a rename, only the local name is visible in the importing file. Referencing the original un-aliased name produces an unimported symbol error.

---

### 2.18 Deferred Execution (`defer`)

The `defer` keyword registers a cleanup action to be executed automatically when the enclosing scope exits (via return, break, continue, or natural block completion). Multiple `defer` statements execute in strict **LIFO** (last-in, first-out) order.

#### 1. Single-Expression Defer
For simple cleanup tasks (such as closing a file, releasing a mutex, or freeing memory), `defer` takes a single expression or call without curly braces:
<!-- not-compiled -->
```velo
act read_config(path: string) -> string {
    let file = fs.open(path, "r")
    defer fs.close(file) // runs automatically upon exiting read_config

    return fs.read_all(file)
}
```

#### 2. Multi-Statement Block Defer
When cleanup requires multiple steps or statements, `defer` takes a block enclosed in curly braces:
<!-- not-compiled -->
```velo
act process_data(session_id: i32) {
    let log = fs.open("session.log", "a")
    let arena = mem.create_arena()

    defer {
        fs.flush(log)
        fs.close(log)
        mem.destroy_arena(arena)
    }

    // do work...
}
```

#### 3. Control Flow Invariants
* **Strict LIFO Order:** Later deferred actions run before earlier ones.
* **Prohibited Statements:** Control transfer statements (`return`, `break`, `continue`, `fail`) are strictly prohibited inside `defer` at compile time, preventing undefined control targets and ensuring clean scope unwinding.

---

