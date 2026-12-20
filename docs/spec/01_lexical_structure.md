## 1. Lexical Structure

### 1.1 Source Encoding
Velo source files are UTF-8 encoded text files with the `.vl` extension. Files must not begin with a UTF-8 Byte Order Mark (BOM).

### 1.2 Comments
* Single-line comments start with `//` and extend to the end of the line.
```rust
// This is a single-line comment in Velo
```
* Block comments are enclosed in `/* ... */` (nested comments supported).
```rust
/* This is a /* nested */ block comment */
```
* Documentation comments start with `///` and attach to following declarations.

### 1.3 Identifiers
Identifiers name variables, functions, types, and fields.
* Must start with an ASCII letter (`a-z`, `A-Z`) or an underscore `_`.
* May be followed by letters, digits (`0-9`), or underscores.
* Case-sensitive (`foo` and `Foo` are distinct).

### 1.4 Keywords
The following keywords are reserved in Velo:
<!-- not-compiled -->
```
act       data      mut       let       if        else
loop      in        return    zone      extern    defer
use       true      false     null      sizeof    as
break     continue  on        and       or        not
kind      fail      pact      view
```

Contextual keywords recognized in specific declaration or expression contexts include `aka`, `op`, and `unsafe`. Additionally, certain keywords (such as `act`, `data`, `defer`, `loop`, `return`, `break`, `continue`, `on`, `extern`, `zone`, `use`) are recognized contextually as identifiers in struct field definitions, member accesses, parameters, and variable declarations where syntactic ambiguity does not arise. Non-contextual keywords (`mut`, `let`, `if`, `else`, `true`, `false`, `null`, `sizeof`, `view`, `pact`, `as`) are strictly reserved across all identifier positions.

### 1.5 Punctuation & Semicolons
* Code blocks are delimited by curly braces `{` and `}`.
* **Semicolons are optional**: Newlines act as statement terminators. Semicolons `;` may be used to place multiple statements on the same line.

### 1.6 Operator Precedence & Associativity
Operators are evaluated in the following order (from highest precedence to lowest):

| Precedence | Operator | Description | Associativity |
| :---: | :--- | :--- | :---: |
| **1 (Highest)** | `.` `()` `[]` | Member access, function call, array index, tuple member (`t.0`) | Left-to-right |
| **2** | `@` (prefix) | Address-of operator | Right-to-left |
| **2** | `!` `not` `-` (unary) | Logical NOT, bitwise NOT, arithmetic negation | Right-to-left |
| **2** | `as` | Type casting (`x as f32`) | Left-to-right |
| **3** | `*` `/` `%` | Multiplication, division, modulo | Left-to-right |
| **4** | `+` `-` | Addition, subtraction, string concatenation (`+`) | Left-to-right |
| **5** | `..` `..=` | Range creation (`0..10`, `1..=5`) | Non-associative |
| **6** | `<` `<=` `>` `>=` | Relational comparisons | Left-to-right |
| **7** | `==` `!=` | Equality comparisons (scalar, enum, string, pointer) | Left-to-right |
| **8** | `and` `&&` | Logical AND (short-circuiting) | Left-to-right |
| **9** | `or` `\|\|` | Logical OR (short-circuiting) | Left-to-right |
| **10 (Lowest)**| `=` `+=` `-=` `*=` `/=` | Assignment operators, string append (`+=`) | Right-to-left |

> [!NOTE]
> **Precedence Rule for `@` vs `.`**:
> Because `.` (precedence 1) binds tighter than `@` (precedence 2):
> * `@player.pos.x` evaluates as `@((player.pos).x)` — it takes the memory address of the `x` field.
> * To take the address of `player` first, use parentheses: `(@player).pos`.

### 1.7 Expression Evaluation Order & Associativity
* Binary expressions, function call arguments, and struct literal fields evaluate in strict **left-to-right** order.
* Logical `and` (`&&`) and `or` (`||`) short-circuit: the right-hand operand is not evaluated if the left-hand operand determines the result.
* The `or return` outcome unwrapping operator evaluates its operand; if it represents an error outcome, execution immediately returns the error from the enclosing function.

---

