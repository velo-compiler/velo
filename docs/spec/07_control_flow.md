## 7. Control Flow

### 7.1 Conditionals (`if` / `else`)
Parentheses around conditions are optional. Braces `{}` are mandatory:
<!-- not-compiled -->
```rust
if health <= 0 {
    io.println("Game Over")
} else if health < 25 {
    io.println("Warning: Low Health")
} else {
    io.println("Healthy")
}
```

### 7.2 Loops (`loop`)
Velo standardizes on a single `loop` keyword covering all iteration patterns:

#### 1. Infinite Loop (`loop { ... }`)
```rust
loop {
    if it == 5 { break }
}
```

#### 2. Count / Repeat Loop (`loop <count> { ... }`)
```rust
loop 5 {
    io.println("Iteration {it}")
}
```

#### 3. Condition Loop (`loop <condition> { ... }`)
```rust
mut x = 10
loop x > 0 {
    io.println("tick #{it}, x is {x}")
    x -= 1
}
```

#### 4. Count-vs-Condition Disambiguation Rule
When a single expression follows `loop` (i.e. `loop <expr> { ... }`), the compiler resolves count repeat vs. condition iteration strictly by the static type of `<expr>`:

| Expression Type | Loop Kind | Evaluation & Execution Semantics |
|---|---|---|
| **Integer** (`i8`, `i16`, `i32`, `i64`, `u8`, `u16`, `u32`, `u64`, `isize`, `usize`) | **Count Loop** | Evaluated **exactly once** before loop entry. Executes $N$ times (`it` from `0` to $N - 1$). If $N \le 0$, executes 0 times and terminates immediately. |
| **Boolean** (`bool`) | **Condition Loop** | Evaluated **before each iteration** (like `while`). Runs while condition evaluates to `true`. Implicit `it: i32` starts at 0 and increments every iteration. |
| **All Other Types** (`f32`, `f64`, `string`, `@T`, struct, array, etc.) | **Compile Error** | Semantic error: `Loop expression must be an integer (count) or 'bool' (condition), got '<type>'`. |

##### Security Invariants & Disambiguation Guarantees:
1. **Single Evaluation for Counts**: The count expression is evaluated once into an internal temporary. Function calls and side-effects in `loop get_count() { ... }` are never repeated per iteration.
2. **Zero and Negative Counts**: A negative or zero count (`loop 0`, `loop -1`, `let c = -5; loop c`) executes zero times and terminates immediately without wrapping or running infinitely.
3. **No Implicit Truthiness**: Velo rejects C-style truthiness. Neither pointers (`loop ptr`), strings (`loop str`), nor floats (`loop 1.0`) can be used as conditions. Explicit boolean comparisons are required (e.g. `loop ptr != null`, `loop str.len() > 0`).
4. **Syntax Independence**: Classification is determined exclusively by type inference in the semantic checker, never by AST syntax (literals, variables, binary expressions, and function calls of integer type all behave identically as count loops).

#### 5. Named Range Loop (`loop <var> in <start>..<end>[:<step>]`)
Iterates `<var>` across the numeric interval defined by `<start>` and `<end>`, with an optional positive `:step`:
```rust
loop i in 0..10:2 {
    io.println("Step 2: {i}") // 0, 2, 4, 6, 8
}
```

#### 6. Smart Reverse Auto-Countdown (`loop <start>..<end>`)
Velo enforces symmetrical **Smart Reverse Auto-Countdown** across both compile-time literal ranges and runtime dynamic ranges:
```rust
// Compile-time literal countdown:
loop 5..0 {
    io.println("Liftoff in {it}...") // 5, 4, 3, 2, 1
}

// Runtime dynamic countdown:
let n = 5
loop i in n..0 {
    io.println("{i}") // 5, 4, 3, 2, 1
}
```

#### 7. Inclusive Range (`..=`)
The `..=` operator includes the terminal endpoint value:
```rust
loop i in 1..=5 {
    io.println("{i}") // 1, 2, 3, 4, 5
}
loop i in 5..=1 {
    io.println("{i}") // 5, 4, 3, 2, 1
}
```

#### 8. Dynamic Direction Selection & Evaluation Semantics
When either `<start>` or `<end>` is a runtime variable, expression, or function call, direction selection is resolved via **runtime dynamic direction lowering**:

| Endpoint Relation | Range Kind | Direction | Iterations | Lowered Exit Test | Stepping |
|---|---|---|---|---|---|
| `start < end` | Exclusive (`..`) | Ascending | `end - start` | `i < end` | `i += step` |
| `start < end` | Inclusive (`..=`) | Ascending | `end - start + 1` | `end - i < step` (evaluated after the body) | `i += step` |
| `start > end` | Exclusive (`..`) | Descending | `start - end` | `i > end` | `i -= step` |
| `start > end` | Inclusive (`..=`) | Descending | `start - end + 1` | `i - end < step` (evaluated after the body) | `i -= step` |
| `start == end` | Exclusive (`..`) | Ascending | `0` | `i < end` (evaluates `false`) | None (0 runs) |
| `start == end` | Inclusive (`..=`) | Ascending | `1` | `end - i < step` (true on entry) | Exactly 1 run (`start`) |

Inclusive rows terminate by remaining distance rather than by `<=`/`>=`, so the loop never forms a value past the endpoint and cannot overflow at the maximum of its type (Section 7.2, item 9, Rule W2). Item 9 governs when the two descriptions differ: the `Iterations` column is unchanged, only the exit test differs.

##### Guarantees and Invariants:
1. **Single Evaluation of Dynamic Bounds (No Re-evaluation)**:
   - `<start>`, `<end>`, and optional `<step>` are evaluated **exactly once** in strict left-to-right lexical order prior to loop initialization and stored into temporary stack registers (`__start`, `__end`, `__step`).
   - Side effects (e.g. function calls `loop i in pop()..peek()`, increments, mutating methods) execute exactly once.
   - Prevents Time-of-Check to Time-of-Use (TOCTOU) direction changes or mid-loop bound drift.
2. **Predictable Direction Without Explicit Step**:
   - Descending dynamic ranges (`let n = 5; loop i in n..0`) **do not require an explicit negative step**. Velo automatically selects countdown (`i -= step`) when `start > end`.
   - If an explicit step is provided (`loop i in n..0:step`), the step magnitude must be positive ($> 0$). In descending direction, the step is subtracted (`i -= step`); in ascending direction, the step is added (`i += step`).
3. **Deterministic Equal Endpoints**:
   - Exclusive `n..n` always produces 0 iterations regardless of initial direction assumption.
   - Inclusive `n..=n` always produces exactly 1 iteration with value `n`.
4. **Compile-Time Optimization for Literal Bounds**:
   - When both endpoints are compile-time integer constants, the direction is resolved statically during compilation via `is_reverse_loop_range` with zero runtime branching or temporary hoisting overhead.
5. **Strict Positive Step Invariant & Termination Guarantees**:
   - The range loop step must be strictly positive ($> 0$). Zero steps (`:0`) and negative steps (`:-1`) are illegal and strictly prevented from creating infinite loops.
   - **Compile-Time Rejection**: Any step expression that can be evaluated at compile time (integer literals, constant unary/binary arithmetic like `1 - 1`, `5 - 5`, `2 * 0`, bitshifts, or casts) with value $\le 0$ produces a fatal compile-time semantic error (`Range step must be positive, got <val>`).
   - **Dynamic Fail-Fast Panic**: For dynamic step expressions (variables, parameter expressions, function calls), the compiler emits a fail-fast runtime guard prior to loop entry. If the evaluated step is $\le 0$ (signed) or $== 0$ (unsigned), the program immediately halts with an explicit runtime panic (`velo_panic_range_step`) reporting line and column:
     `[Velo Panic] Range step must be positive (> 0) at line <line>, col <col>`
    - **Codegen Defense-in-Depth**: Code generation never emits `i += 0` or `i -= 0` under any code path. Backend invariants guarantee every range loop iteration strictly advances toward termination.

#### 9. Induction Width & Overflow-Free Termination
Every loop that exposes an induction value — range loops (`loop i in a..b`), count loops (`loop n`), and condition loops (`loop cond`) — has its induction variable typed by a single rule, and every loop terminates without ever incrementing past its type's maximum.

**Rule W1 — width is derived from the bounds, with an `i32` floor.**

| Loop kind | Induction type |
|---|---|
| Range (`loop i in a..b`) | Widest integer type among `a` and `b` under the widening order `u64` > `i64` > `usize`/`isize` > `u32` > `i32`; never narrower than `i32`. |
| Count (`loop n`) | The static type of `n` (`loop c` where `c: u64` gives `u64`); never narrower than `i32`. |
| Condition (`loop cond`) | `i32` (`it` only). |

Mixed signed/unsigned bounds remain a compile error (Section 7.2, item 5); `W1` therefore never has to reconcile signedness, only width.

Consequences that are part of the contract:
1. **No truncation.** A bound wider than `int32` must not be narrowed to make the loop compile. `let lim: isize = 3000000000; loop i in 0..lim` iterates the full range, because `isize` is `i64`-wide on every supported target.
2. **No gratuitous widening.** A loop over `i32` bounds keeps an `int32_t` induction. Widening every loop to `i64` would change the emitted C for the whole standard library, cost cache and register pressure, and — see `W2` — would not fix the boundary defect anyway.
3. **The `i32` floor is intentional.** `loop i in a..b` with `i8`/`i16`/`u8`/`u16` endpoints still iterates in `i32`, so the induction cannot overflow when a narrow bound sits at its own maximum.

**Rule W2 — inclusive ranges terminate by distance, not by overflow.**

`for (T i = start; i <= end; i++)` is unsound when `end` is the maximum of `T`: the increment after the last iteration overflows. For signed `T` this is undefined behaviour (gcc `-O2` reports `iteration N invokes undefined behavior` under `-Waggressive-loop-optimizations` and may delete the loop exit); for unsigned `T` it wraps to 0 and the loop runs again from the bottom.

This is **not a width problem**. It reproduces at `INT32_MAX`, at `UINT32_MAX`, and at `UINT64_MAX`. A width change cannot fix it, which is why `W1` is about not truncating rather than about going wider.

Therefore an inclusive range loop (`..=`) is lowered as an unbounded `for` whose exit test is emitted **after** the body, comparing the remaining distance against the step:

<!-- not-compiled -->
```c
/* ascending,  step 1  */   if (end - i < 1) break;   i++;
/* descending, step 1  */   if (i - end < 1) break;   i--;
/* dynamic direction   */   if (rev ? (i - end < step) : (end - i < step)) break;
```

- When fewer than `step` values remain the loop breaks **without** incrementing, so no value outside the range is ever formed. This holds at every width, including the maximum of the type.
- Both differences are non-negative by construction — the induction never passes the endpoint, because it stops before doing so — so the subtraction cannot overflow either.
- The test is **step-aware, not equality-based**. `loop i in 0..=10:3` visits `0, 3, 6, 9`; an `i == end` test would never fire and would hang. With `step == 1` the comparison degenerates to `i == end`, so the ordinary countdown case is covered by the same rule.
- `continue` still advances: the loop's `__loop_cont_N` label is emitted **before** the terminator and the increment, so `goto __loop_cont_N` performs both. A `continue` that skipped the increment would hang, so the label placement is part of the invariant, not an implementation detail.
- Direction is resolved before the loop (`start > end`); both directions converge on `end`. Literal ranges pick the arm at compile time; dynamic ranges branch on the emitted `__rev_<v>` temporary, so a runtime `start > end` is handled without a separate code path.
- Exclusive ranges (`..`) keep the `<` / `>` test. They terminate at `end - 1` (or `end + 1` descending) and the final increment reaches `end` exactly, which is representable for every `end` that is itself a valid bound.

**Breaking-change surface.** `W1` and `W2` change observable behaviour only where the previous behaviour was wrong:

| Program | Before | After |
|---|---|---|
| `loop i in 0..lim` with `lim: isize = 3000000000` | silently truncated to `int32_t`; wrong iteration count | full `isize` range |
| `loop i in 2147483645..=2147483647` | undefined behaviour; loop may not terminate | 3 iterations, always |
| `loop i in MAX-2..=MAX` for any width `T` | wraps / UB at `MAX` | 3 iterations, always |
| `loop i in 0..10` with `i32` bounds | `int32_t i` | `int32_t i` — unchanged |
| `loop 5` | `int32_t it` | `int32_t it` — unchanged |

Code that relied on wrapping at the inclusive bound was relying on undefined behaviour, so there is no behaviour to preserve. Migration guidance is therefore limited to: do not depend on the old truncation, and use an explicit cast when a narrower induction is genuinely wanted.

##### 9.1 Migration from pre-Phase-68 loop semantics

Two loop behaviours changed. Neither requires an edit for a correct program. Both require an edit for a program that was written against the old wrong result, because that result no longer exists.

**W1 — the induction is now as wide as its bounds.** Previously a range loop whose bound was wider than `int32` could still emit an `int32_t` induction, and the loop then visited wrapped values:

<!-- not-compiled -->
```rust
let lim: isize = 3000000000
loop i in 0..lim { ... }   // before: int32_t induction, visits -1294967296
```

The loop above now iterates the full `isize` range; that is the whole change. Anything that depended on the truncated values must be rewritten to depend on the real ones.

If an `i32` induction is genuinely wanted — for a buffer index, say — say so at the bound, because the bound's type is what selects the width:

```velo
act main() {
    let lim: i64 = 3
    loop i in 0..(lim as i32) {
        io.println("cast bound: {i}")
    }
}
```

Without the cast the same program iterates in the wider type, which is the default:

```velo
act main() {
    let lim: i64 = 3
    loop i in 0..lim {
        io.println("wide bound: {i}")
    }
}
```

A cast that *truncates the value* is not a migration — `let lim: isize = 3000000000; loop i in 0..(lim as i32)` is a range to a negative endpoint, so it descends from 0 through `-1`, `-2`, … That reproduces the old defect on purpose; it is legal, and it is not a supported pattern.

Widening the induction also widens the range of values the body sees, so an accumulator sized for the old iteration count may now overflow. Widen the accumulator rather than casting the induction back down.

**W2 — inclusive ranges terminate without overflow.** Nothing to migrate. A loop such as `loop i in 2147483645..=2147483647` always ran three times; before, the fourth increment was undefined behaviour (signed) or a wrap to zero (unsigned), and whether the loop stopped at all depended on the optimiser. There is no correct program whose behaviour changes here:

```velo
act main() {
    loop i in 2147483645..=2147483647 {
        io.println("at max: {i}")
    }
}
```

`continue` inside an inclusive range is unchanged: it still runs the loop's advance and its exit test. Exclusive ranges are unchanged in both shape and result.

**Unchanged:** count loops (`loop n`) and condition loops (`loop cond`) keep their induction type and their semantics; `loop 5` is still five `int32_t` iterations of `it`. Only the range form is affected, and only in width and terminal condition.

### 7.3 Pattern Matching (`on`)
The `on` statement performs pattern matching over scalar values, tagged unions, and strings:

#### 1. Tagged Union Matching:
<!-- not-compiled -->
```rust
on event {
    .Quit => { io.println("Quit") }
    .KeyDown(key) => { io.println("Key: {key}") }
    .Click(button, x, y) => { io.println("Click at {x}, {y}") }
}
```

#### 2. String Pattern Matching:
<!-- not-compiled -->
```rust
on method {
    "GET" => { handle_get() }
    "POST" => { handle_post() }
    "DELETE" => { handle_delete() }
    _ => { handle_unknown() }
}
```

#### 3. Control Flow & Loop Binding Invariants (`break` and `continue` inside `on`)
Velo strictly defines the interaction between pattern matching branches and surrounding loop control flow:

1. **`on` is Not a Loop**:
   - The `on` statement is a multi-way branch, not an iteration construct.
   - It introduces no loop scope and cannot serve as the target of `break` or `continue`.
2. **Nearest Enclosing Loop Binding**:
   - A `break` statement anywhere inside an `on` arm binds to and terminates the **nearest lexically enclosing `loop`**, never the `on` block.
   - A `continue` statement anywhere inside an `on` arm advances the **nearest lexically enclosing `loop`** to its next iteration, skipping subsequent statements in the loop body.
3. **No Switch-Capture Guarantee**:
   - When scalar or tagged-union `on` statements lower to C99 `switch` statements in the backend, `break` and `continue` are never emitted as unadorned C `break;` statements that could be trapped by the `switch`. The backend emits explicit loop-level jumps (e.g. labeled `goto` or dedicated loop exit flags).
4. **Transparent Nested `on` Invariant**:
   - Arbitrarily deep nesting of `on` statements (`on a { ... on b { ... break } }`) preserves lexical binding to the innermost enclosing `loop`. Inner `on` boundaries are completely transparent to control-flow unwinding.
5. **Exact-Once Cleanup on Break & Continue**:
   - Exiting or advancing a loop via `break` or `continue` inside an `on` arm executes all active loop-scoped `defer` and zone cleanups in strict LIFO order **exactly once**.
   - Cleanups are executed prior to transferring control, preventing duplicate cleanup execution at loop iteration boundaries.
6. **Rejection Outside Loops**:
   - A `break` or `continue` statement that is not contained within a `loop` is rejected at compile time with `break statement not within a loop` / `continue statement not within a loop`.
   - This rule holds in **every** context, not only inside `on`: directly in a function body, in `if`/`else`, in `on` arms, in plain blocks, in `zone` blocks, in `unsafe` blocks, and in a statement following a loop.
   - The rejection is owned by **semantic analysis**, so `velo check` reports it (lane `semantic`, positioned at the offending statement) without running code generation. Code generation additionally asserts the invariant and reports an `internal compiler error` if an unbound `break`/`continue` ever reaches emission, which can only indicate a compiler defect.
   - The loop depth counter resets at every function boundary, so a loop in one function never authorizes a `break` or `continue` in another.

<!-- not-compiled -->
```rust
// 1. Break inside 'on' terminates enclosing loop
loop i in 0..10 {
    on i {
        3 => { break }     // Exits 'loop i in 0..10' immediately at i == 3
        else => { }
    }
}

// 2. Continue inside 'on' skips loop body tail
loop i in 0..5 {
    on i {
        2 => { continue }  // Advances loop to i == 3
        else => { }
    }
    process_item(i)        // Skipped when i == 2
}

// 3. Nested 'on' transparently targets outer loop
loop i in 0..10 {
    on i {
        2 => {
            on status {
                .Halt => { break } // Binds directly to 'loop i in 0..10'
                .Run  => { }
            }
        }
        else => { }
    }
}

// 4. Illegal: break inside 'on' without enclosing loop
act inspect_value(val: i32) {
    on val {
        1 => { break }     // Compile Error: break statement not within a loop
        else => { }
    }
}

// 5. Illegal outside of `on` too: the rule is about loops, not branches
act scan() {
    if true {
        break              // Compile Error: break statement not within a loop
    }
    {
        continue           // Compile Error: continue statement not within a loop
    }
    zone {
        break              // Compile Error: break statement not within a loop
    }
    unsafe {
        continue           // Compile Error: continue statement not within a loop
    }
    loop i in 0..3 {
        break              // OK: the nearest enclosing loop is this one
    }
    break                  // Compile Error: the loop above has already closed
}

// 6. Illegal across functions: depth resets at every function boundary
act count_down() {
    loop i in 0..3 { break }   // OK
}

act scan_again() {
    continue                   // Compile Error: no loop in *this* function
}
```

### 7.4 First-Class Conditional Expressions (`if-else`)
`if-else` blocks can be used directly as expressions producing values:

<!-- not-compiled -->
```rust
let score = 88
let grade = if score >= 90 { "A" } else if score >= 80 { "B" } else { "C" }

let max_val = if a > b { a } else { b }
```

Both branches are type-checked and automatically widened (`widen_if_branch_types`) to ensure type compatibility. Both `if` and `else` branches are mandatory when used as an expression.

---

