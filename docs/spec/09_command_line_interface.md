## 9. Command-Line Interface

The Velo compiler (`velo.exe` / `velo`) exposes the unified CLI toolchain:

| Command | Description |
| :--- | :--- |
| `velo run <file> [args...]` | Compile and immediately execute the program (`--debug\|--release`, `--unsafe-heap`) |
| `velo build <file> [-o <out>]` | Compile to a standalone native executable (`--cc gcc\|cl`, `--debug\|--release`, `--unsafe-heap`) |
| `velo emit-c <file> [-o <out>]` | Print or export the generated C99 translation unit (`--unsafe-heap`) |
| `velo check <file> [--json]` | Validate only: lex, parse, semantic analysis, monomorphization (no codegen) |
| `velo doc <file> [-o <out.md>]` | Extract Markdown API documentation from `///` doc comments |
| `velo test [path] [--filter <k>]` | Run native test suites with optional test name filter |
| `velo pkg <cmd>` | Package manager (`init`, `add`, `install`, `build`, `run`, `test`, `tree`) |
| `velo lsp` | Launch the Language Server Protocol (LSP 3.17) server over stdio |
| `velo version` / `velo help` | Print version banner or command-line help manual |

---

