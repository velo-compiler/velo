"""6.3 S1: source-snippet blocks under positioned diagnostics on both stages.

The one-liner wire rows keep their exact bytes (the blocks are purely
additive). Each block is:
    {file}:{line}:{col}: {severity}: {message}
    {line} | {line_text}
    " "*(w+1) + "| " + " "*(col-1) + "^"      (w = decimal digits of line)
with line_text = the row's source line, each tab flattened to one space, a
trailing \\r stripped; past-EOF lines render an empty snippet.

The --json lanes stay block-free: Stage 2's capture noise rule (check.vl,
6.3 S1) skips snippet lines; Stage 1's json branch never prints rows.
Stream asymmetry (pre-existing per-lane shapes): Stage 1 check rows print
to stderr, Stage 2 check/run rows+blocks print to stdout — native tests
therefore assert on stdout + stderr combined.
Full-byte BLOCK-HEADER parity across stages is limited by the pre-existing
6.7 wording divergence (Stage 1 embellishes rows with "(got ...)"), so
cross-stage parity pins position + gutter + caret shape; wording pins stay
per-stage (same policy as test_check_cli.py).
"""
import json
import os
import subprocess
import sys

import pytest
from conftest import velo_exe


PARSE_BROKEN = """use sys.io

pickle = definitely_not_a_decl

act main() -> i32 {
    return 0
}
"""

EOF_BRACE = """use sys.io

act main() -> i32 {
    let x = 5
"""

TABBED = """use sys.io

\t\ttabbed_junk

act main() -> i32 {
    return 0
}
"""

DUP_ALIAS = """use sys.io

aka A = u64
aka A = u32

act main() -> i32 {
    return 0
}
"""

SEMANTIC_UNDECLARED = """use sys.io

act main() -> i32 {
    let x = foo + 10
    return 0
}
"""

SEMANTIC_MULTI_ERROR = """use sys.io

act main() -> i32 {
    let x = foo + 10
    return "mismatch"
}
"""

MULTI_FILE_MAIN = """use sys.io
use "sub.vl"

act main() -> i32 {
    let x = foo + 10
    return helper()
}
"""

MULTI_FILE_SUB = """view act helper() -> i32 {
    return 42
}
"""


def _write(tmp_path, name, content):
    p = tmp_path / name
    with open(p, "w", newline="\n", encoding="utf-8") as fh:
        fh.write(content)
    return str(p).replace("\\", "/")


def _run_stage1(args):
    return subprocess.run(
        [sys.executable, "velo.py"] + args,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace"
    )


def _run_native(args):
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")
    return subprocess.run(
        [str(velo_exe())] + args,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace"
    )


# ---------------- Stage 1 (python) ----------------

def test_row_plus_block_stage1(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    result = _run_stage1(["check", path])
    assert result.returncode == 1
    err = result.stderr
    # The wire row keeps its exact bytes.
    assert f"[Velo Error] {path}:3:1 - Unexpected top-level token 'pickle'" in err
    # The additive block: header, gutter, caret — in that order.
    header_pos = err.index(f"{path}:3:1: error: Unexpected top-level token 'pickle'")
    gutter_pos = err.index("3 | pickle = definitely_not_a_decl")
    caret_pos = err.index("  | ^^^^^^")
    row_pos = err.index("[Velo Error]")
    assert row_pos < header_pos < gutter_pos < caret_pos


def test_json_lane_block_free_stage1(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    result = _run_stage1(["check", path, "--json"])
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["ok"] is False
    assert len(report["diagnostics"]) == 1
    assert (report["diagnostics"][0]["line"], report["diagnostics"][0]["col"]) == (3, 1)
    # The JSON lane never grows a snippet payload or extra diagnostics.
    assert "^" not in result.stdout
    assert "pickle = definitely_not_a_decl" not in result.stdout


def test_eof_row_empty_snippet_stage1(tmp_path):
    path = _write(tmp_path, "eof.vl", EOF_BRACE)
    result = _run_stage1(["check", path])
    assert result.returncode == 1
    err = result.stderr
    assert "[Velo Error]" in err
    assert "Expected '}' at end of block (got EOF '')" in err
    # Row 5 is the empty trailing line: empty snippet, caret at col 1.
    assert "5 | " in err
    assert "  | ^" in err


def test_tab_flatten_stage1(tmp_path):
    path = _write(tmp_path, "tab.vl", TABBED)
    result = _run_stage1(["check", path])
    assert result.returncode == 1
    err = result.stderr
    # Tabs never reach the block gutter: flattened to one space each.
    assert "\t" not in err
    assert "  tabbed_junk" in err
    # The caret line still exists for the tabbed row (col from token scan).
    carets = [ln for ln in err.splitlines() if ln.startswith("  | ") and "^" in ln]
    assert len(carets) >= 1


def test_run_lane_block_stage1(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    result = _run_stage1(["run", path])
    assert result.returncode == 1
    err = result.stderr
    assert "Parser Error at line 3, col 1: Unexpected top-level token 'pickle'" in err
    assert f"{path}:3:1: error: Unexpected top-level token 'pickle'" in err
    assert "3 | pickle = definitely_not_a_decl" in err


# ---------------- Stage 2 (native) ----------------

def test_row_plus_block_native(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    result = _run_native(["check", path])
    assert result.returncode == 1
    err = result.stdout + result.stderr
    # Recovered parse errors each keep their row; blocks ride every row.
    assert err.count(":3:1: error: Unexpected top-level token") == 1
    assert ":3:8: error: Unexpected top-level token" in err
    assert ":3:10: error: Unexpected top-level token" in err
    gutters = [ln for ln in err.splitlines() if ln == "3 | pickle = definitely_not_a_decl"]
    assert len(gutters) == 3
    assert "  | ^^^^^^" in err  # col 1: pickle (len 6)
    assert "  |        ^" in err  # col 8: = (len 1)
    assert "  |          ^^^^^^^^^^^^^^^^^^^^^" in err  # col 10: definitely_not_a_decl (len 21)


def test_json_lane_block_free_native(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    result = _run_native(["check", path, "--json"])
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["ok"] is False
    # Each recovered row is a real diagnostic; snippet lines never become
    # sham unpositioned entries (the 6.3 S1 noise rule in check.vl).
    seen = {(d["line"], d["col"]) for d in report["diagnostics"]}
    assert seen == {(3, 1), (3, 8), (3, 10)}
    assert all(d["line"] > 0 for d in report["diagnostics"])
    # No snippet bytes leak into the JSON lane.
    assert "pickle = definitely" not in result.stdout
    assert "error: Unexpected" not in result.stdout


def test_eof_row_empty_snippet_native(tmp_path):
    path = _write(tmp_path, "eof.vl", EOF_BRACE)
    result = _run_native(["check", path])
    assert result.returncode == 1
    err = result.stdout + result.stderr
    assert "Expected '}' at end of block" in err
    assert "5 | " in err
    assert "  | ^" in err


def test_tab_flatten_native(tmp_path):
    path = _write(tmp_path, "tab.vl", TABBED)
    result = _run_native(["check", path])
    assert result.returncode == 1
    err = result.stdout + result.stderr
    assert "\t" not in err
    assert "  tabbed_junk" in err
    carets = [ln for ln in err.splitlines() if ln.startswith("  | ") and "^" in ln]
    assert len(carets) >= 1


def test_run_lane_block_native(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    result = _run_native(["run", path])
    err = result.stdout + result.stderr
    assert ":3:1: error: Unexpected top-level token" in err
    assert "3 | pickle = definitely_not_a_decl" in err


def test_warning_rows_get_no_block_native(tmp_path):
    """Warnings are row-only in S1: no snippet header, rc stays 0."""
    path = _write(tmp_path, "dup.vl", DUP_ALIAS)
    result = _run_native(["check", path])
    assert result.returncode == 0
    err = result.stderr + result.stdout
    assert "Duplicate type alias" in err
    assert "[Velo Warning]" in err
    # No block ever rides a warning row.
    assert "error: Duplicate type alias" not in err
    assert "warning: Duplicate type alias" not in err


# ---------------- 6.3 S2: Semantic-row blocks (Stage 2) ----------------

def test_semantic_row_plus_block_native(tmp_path):
    path = _write(tmp_path, "sem_undec.vl", SEMANTIC_UNDECLARED)
    result = _run_native(["check", path])
    assert result.returncode == 1
    err = result.stdout + result.stderr
    assert f"[Velo Error] semantic:4:13 - [VELO-E0001] Undeclared identifier" in err
    header_pos = err.index(f"{path}:4:13: error: [VELO-E0001] Undeclared identifier")
    gutter_pos = err.index("4 |     let x = foo + 10")
    caret_pos = err.index("  |             ^")
    row_pos = err.index("[Velo Error] semantic:4:13 - [VELO-E0001] Undeclared identifier")
    assert row_pos < header_pos < gutter_pos < caret_pos
    assert "[Velo Error] Semantic analysis failed with 1 errors." in err
    assert "error: Semantic analysis failed" not in err


def test_semantic_multi_row_blocks_native(tmp_path):
    path = _write(tmp_path, "sem_multi.vl", SEMANTIC_MULTI_ERROR)
    result = _run_native(["check", path])
    assert result.returncode == 1
    err = result.stdout + result.stderr
    assert "[Velo Error] semantic:4:13 - [VELO-E0001] Undeclared identifier" in err
    assert f"{path}:4:13: error: [VELO-E0001] Undeclared identifier" in err
    assert "4 |     let x = foo + 10" in err
    assert "  |             ^" in err
    assert "[Velo Error] semantic:5:5 - Return type mismatch" in err
    assert f"{path}:5:5: error: Return type mismatch" in err
    assert "5 |     return \"mismatch\"" in err
    assert "  |     ^" in err
    assert "[Velo Error] Semantic analysis failed with 2 errors." in err


def test_semantic_multi_file_snippets_and_json_native(tmp_path):
    """88.5: Multi-file semantic diagnostics emit snippets for the actual file
    (both imported modules and root files) and keep JSON file attribution accurate."""
    sub_broken = """view act helper() -> i32 {
    let bad = sub_missing + 1
    return 42
}
"""
    sub_path = _write(tmp_path, "sub.vl", sub_broken)
    path = _write(tmp_path, "main.vl", MULTI_FILE_MAIN)
    result = _run_native(["check", path])
    assert result.returncode == 1
    err = result.stdout + result.stderr
    assert "[Velo Error] semantic:2:15 - [VELO-E0001] Undeclared identifier" in err
    assert f"{sub_path}:2:15: error: [VELO-E0001] Undeclared identifier" in err
    assert "2 |     let bad = sub_missing + 1" in err
    assert "[Velo Error] semantic:5:13 - [VELO-E0001] Undeclared identifier" in err
    assert f"{path}:5:13: error: [VELO-E0001] Undeclared identifier" in err
    assert "5 |     let x = foo + 10" in err
    assert "[Velo Error] Semantic analysis failed with 2 errors." in err

    jres = _run_native(["check", path, "--json"])
    assert jres.returncode == 1
    report = json.loads(jres.stdout)
    assert report["ok"] is False
    assert "^" not in jres.stdout
    files_by_line = {d["line"]: d["file"] for d in report["diagnostics"]}
    assert files_by_line[2].replace("\\", "/") == sub_path
    assert files_by_line[5].replace("\\", "/") == path


def test_semantic_build_run_and_notes_native(tmp_path):
    """88.5: build/run/test emit semantic snippets and call/struct note: locations."""
    defs = _write(tmp_path, "defs.vl", """view data Pair {
    a: i32
    b: i32
}

view act add_nums(x: i32, y: i32) -> i32 {
    return x + y
}
""")
    main = _write(tmp_path, "main.vl", """use "defs.vl"

act main() -> i32 {
    let p = Pair { a: 1 }
    return add_nums(1)
}
""")
    for subcmd in ["build", "run", "test"]:
        res = _run_native([subcmd, main])
        assert res.returncode == 1
        out = res.stdout + res.stderr
        assert f"{main}:4:13: error: [VELO-E0009]" in out
        assert "4 |     let p = Pair { a: 1 }" in out
        assert f"{defs}:1:" in out
        assert ": note: data 'Pair' defined here" in out
        assert f"{main}:5:" in out
        assert "error: [VELO-E0002]" in out
        assert "5 |     return add_nums(1)" in out
        assert f"{defs}:6:" in out
        assert ": note: function 'add_nums' defined here" in out


def test_semantic_json_lane_block_free_native(tmp_path):
    path = _write(tmp_path, "sem_multi.vl", SEMANTIC_MULTI_ERROR)
    result = _run_native(["check", path, "--json"])
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["ok"] is False
    assert len(report["diagnostics"]) == 2
    assert report["diagnostics"][0]["file"] == path
    assert (report["diagnostics"][0]["line"], report["diagnostics"][0]["col"]) == (4, 13)
    assert (report["diagnostics"][1]["line"], report["diagnostics"][1]["col"]) == (5, 5)
    assert "^" not in result.stdout
    assert "let x = foo" not in result.stdout


SEM_STAGE1 = """use sys.io

data Vec4 {
    x: f32 = 0.0
    z: f32
}

act main() -> i32 {
    let v = Vec4{ x: 1.0 }
    return 0
}
"""


def test_semantic_row_stage1_block_free(tmp_path):
    path = _write(tmp_path, "sem_st1.vl", SEM_STAGE1)
    result = _run_stage1(["check", path])
    assert result.returncode == 1
    err = result.stderr
    assert "[Velo Error] Struct literal 'Vec4' is missing field 'z'" in err
    # Unpositioned semantic rows in Stage 1 stay block-less.
    assert "^" not in err
    assert "8 | " not in err


# ---------------- Cross-stage parity (shape, not wording) ----------------

def test_block_shape_parity_gutter_and_caret(tmp_path):
    """6.7 divergence means row WORDINGS differ; the block under the FIRST
    row pins the same gutter line and the same col-1 caret bytes."""
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    s1 = _run_stage1(["check", path])
    s2 = _run_native(["check", path])
    g1 = [ln for ln in s1.stderr.splitlines() if ln == "3 | pickle = definitely_not_a_decl"]
    g2 = [ln for ln in (s2.stdout + s2.stderr).splitlines() if ln == "3 | pickle = definitely_not_a_decl"]
    assert g1 and g2
    assert "  | ^^^^^^" in s1.stderr and "  | ^^^^^^" in (s2.stdout + s2.stderr)


def test_block_position_parity_first_row(tmp_path):
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")
    path = _write(tmp_path, "eof.vl", EOF_BRACE)
    py_report = json.loads(_run_stage1(["check", path, "--json"]).stdout)
    native_report = json.loads(_run_native(["check", path, "--json"]).stdout)
    py_first = py_report["diagnostics"][0]
    native_first = native_report["diagnostics"][0]
    assert (py_first["line"], py_first["col"]) == (native_first["line"], native_first["col"]) == (5, 1)


# ---------------- 6.3 S3: Span carets and lexer warnings ----------------

def test_lexer_warning_blocks_native(tmp_path):
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")
    # Unclosed block comment: error row + error block with span carets (^^) (Phase 94.10)
    p1 = _write(tmp_path, "warn_comment.vl", "/* unclosed comment\nact main() -> i32 { return 0; }\n")
    res1 = _run_native(["check", p1])
    err1 = res1.stdout + res1.stderr
    assert "[Velo Error] lexer:1:1 - [VELO-E0022]" in err1
    assert "Unclosed block comment" in err1
    assert f"{p1}:1:1: error: Unclosed block comment" in err1
    assert "1 | /* unclosed comment" in err1
    assert "  | ^^" in err1

    # Unknown character: error row + error block with point caret (^) (Phase 94.10)
    p2 = _write(tmp_path, "warn_char.vl", "act main() -> i32 { let $ = 0; return 0; }\n")
    res2 = _run_native(["check", p2])
    err2 = res2.stdout + res2.stderr
    assert "[Velo Error] lexer:1:25 - [VELO-E0024]" in err2
    assert "Unknown character encountered" in err2
    assert f"{p2}:1:25: error: Unknown character encountered" in err2
    assert "1 | act main() -> i32 { let $ = 0; return 0; }" in err2
    assert "  |                         ^" in err2


def test_run_lane_span_caret_stage1(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)
    res = _run_stage1(["run", path])
    assert res.returncode == 1
    assert "  | ^^^^^^" in res.stderr


# ---------------- 6.3 S4: Colors & --color auto|always|never ----------------

def test_color_modes_stage1(tmp_path):
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)

    # auto (default) resolves to never on Stage 1
    res_default = _run_stage1(["check", path])
    assert "\x1b[" not in res_default.stderr
    assert "\x1b[" not in res_default.stdout

    # explicit never matches default
    res_never = _run_stage1(["check", path, "--color=never"])
    assert res_never.stderr == res_default.stderr

    # explicit always renders colors
    res_always = _run_stage1(["check", path, "--color=always"])
    err = res_always.stderr
    assert "\x1b[31merror\x1b[0m" in err
    assert "\x1b[1m^^^^^^\x1b[0m" in err
    # Sacred wire row is never colored
    assert "[Velo Error] " in err
    assert "\x1b[31m[Velo Error]" not in err

    # --json with --color=always stays strictly color-free
    res_json = _run_stage1(["check", path, "--json", "--color=always"])
    assert "\x1b[" not in res_json.stdout
    assert "\x1b[" not in res_json.stderr
    data = json.loads(res_json.stdout)
    assert data["ok"] is False


def test_color_modes_native(tmp_path):
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")
    path = _write(tmp_path, "broken.vl", PARSE_BROKEN)

    # auto (default) resolves to never on Stage 2
    res_default = _run_native(["check", path])
    out_default = res_default.stdout + res_default.stderr
    assert "\x1b[" not in out_default

    # explicit never matches default
    res_never = _run_native(["check", path, "--color=never"])
    out_never = res_never.stdout + res_never.stderr
    assert out_never == out_default

    # explicit always renders colors: error (red 31) and carets (bold 1)
    res_always = _run_native(["check", path, "--color=always"])
    out_always = res_always.stdout + res_always.stderr
    assert "\x1b[31merror\x1b[0m" in out_always
    assert "\x1b[1m^^^^^^\x1b[0m" in out_always
    # Sacred wire row is never colored
    assert "[Velo Error] " in out_always
    assert "\x1b[31m[Velo Error]" not in out_always

    # Lexer error severity (red 31) and span carets (bold 1) (Phase 94.10)
    p_warn = _write(tmp_path, "warn.vl", "/* unclosed\nact main() -> i32 { return 0; }\n")
    res_warn = _run_native(["check", p_warn, "--color=always"])
    out_warn = res_warn.stdout + res_warn.stderr
    assert "\x1b[31merror\x1b[0m" in out_warn
    assert "\x1b[1m^^\x1b[0m" in out_warn
    assert "[Velo Error] " in out_warn
    assert "\x1b[31m[Velo Error]" not in out_warn

    # Semantic error summary line in bold 1
    p_sem = _write(tmp_path, "sem.vl", SEMANTIC_MULTI_ERROR)
    res_sem = _run_native(["check", p_sem, "--color=always"])
    out_sem = res_sem.stdout + res_sem.stderr
    assert "\x1b[1m[Velo Error] Semantic analysis failed with 2 errors.\x1b[0m" in out_sem

    # --json with --color=always stays strictly color-free
    res_json = _run_native(["check", path, "--json", "--color=always"])
    out_json = res_json.stdout + res_json.stderr
    assert "\x1b[" not in out_json
    data = json.loads(res_json.stdout)
    assert data["ok"] is False


# ---------------- Track 5 / T5.2: 10-pattern diagnostic clarity snapshots ----------------

def _assert_diag_snapshot(out: str, path: str, line: int, col: int, snippet: str, msg_part: str):
    assert f"{path}:{line}:{col}: error:" in out, out
    assert msg_part in out, out
    assert f"{line} | {snippet}" in out, out
    caret_lines = [ln for ln in out.splitlines() if "| " in ln and "^" in ln]
    assert len(caret_lines) >= 1, out


def test_t52_diagnostic_clarity_10_common_patterns_native(tmp_path):
    """T5.2: Snapshot checks for the 10 most common type/escape/privacy/pact/closure/const errors."""
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")

    # 1. Return type mismatch
    p1 = _write(tmp_path, "01_type_mismatch.vl", 'act main() -> i32 {\n    return "wrong"\n}\n')
    r1 = _run_native(["check", p1])
    assert r1.returncode == 1
    _assert_diag_snapshot(r1.stdout + r1.stderr, p1, 2, 5, '    return "wrong"', "Return type mismatch")

    # 2. Zone escape
    p2 = _write(
        tmp_path,
        "02_zone_escape.vl",
        "use sys.mem\nact leak() -> @i32 {\n    zone {\n        let p: @i32 = mem.alloc(@i32, 1)\n        return p\n    }\n}\nact main() -> i32 { return 0 }\n",
    )
    r2 = _run_native(["check", p2])
    assert r2.returncode == 1
    _assert_diag_snapshot(
        r2.stdout + r2.stderr,
        p2,
        5,
        9,
        "        return p",
        "cannot return pointer allocated inside lexical zone",
    )

    # 3. Private symbol access across modules
    _write(tmp_path, "03_priv_helper.vl", "act secret() -> i32 {\n    return 99\n}\n")
    p3 = _write(
        tmp_path,
        "03_private_symbol.vl",
        'use "03_priv_helper.vl"\nact main() -> i32 {\n    return secret()\n}\n',
    )
    r3 = _run_native(["check", p3])
    assert r3.returncode == 1
    _assert_diag_snapshot(
        r3.stdout + r3.stderr,
        p3,
        3,
        19,
        "    return secret()",
        "[VELO-E0040] 'secret' is private",
    )

    # 4. Missing pact method on concrete type
    p4 = _write(
        tmp_path,
        "04_missing_pact_method.vl",
        "pact Greeter {\n    act greet(self: @Self) -> i32\n}\ndata Bot { id: i32 }\nact run(g: dyn Greeter) -> i32 { return g.greet() }\nact main() -> i32 {\n    let b = Bot { id: 1 }\n    return run(@b)\n}\n",
    )
    r4 = _run_native(["check", p4])
    assert r4.returncode == 1
    out4 = r4.stdout + r4.stderr
    _assert_diag_snapshot(
        out4,
        p4,
        8,
        16,
        "    return run(@b)",
        "Type 'Bot' does not satisfy pact 'Greeter': missing method 'greet'",
    )
    assert ": note: function 'run' defined here" in out4

    # 5. Undefined symbol with 'did you mean' hint
    p5 = _write(
        tmp_path,
        "05_undefined_symbol.vl",
        "act main() -> i32 {\n    let counter: i32 = 10\n    return countr + 1\n}\n",
    )
    r5 = _run_native(["check", p5])
    assert r5.returncode == 1
    _assert_diag_snapshot(
        r5.stdout + r5.stderr,
        p5,
        3,
        12,
        "    return countr + 1",
        "[VELO-E0001] Undeclared identifier: did you mean 'counter'?",
    )

    # 6. Undefined function with 'did you mean' hint
    p6 = _write(
        tmp_path,
        "06_undefined_function.vl",
        "act compute_sum(a: i32, b: i32) -> i32 { return a + b }\nact main() -> i32 {\n    return comput_sum(1, 2)\n}\n",
    )
    r6 = _run_native(["check", p6])
    assert r6.returncode == 1
    _assert_diag_snapshot(
        r6.stdout + r6.stderr,
        p6,
        3,
        23,
        "    return comput_sum(1, 2)",
        "[VELO-E0030] Call to undefined function: did you mean 'compute_sum'?",
    )

    # 7. Mismatched argument count with definition note
    p7 = _write(
        tmp_path,
        "07_arg_count_mismatch.vl",
        "act add_two(a: i32, b: i32) -> i32 { return a + b }\nact main() -> i32 {\n    return add_two(1)\n}\n",
    )
    r7 = _run_native(["check", p7])
    assert r7.returncode == 1
    out7 = r7.stdout + r7.stderr
    _assert_diag_snapshot(
        out7,
        p7,
        3,
        20,
        "    return add_two(1)",
        "[VELO-E0002] Mismatched argument count in function call",
    )
    assert ": note: function 'add_two' defined here" in out7

    # 8. Mutating an immutable `let` binding with actionable `= help:`
    p8 = _write(
        tmp_path,
        "08_immutable_assign.vl",
        "act main() -> i32 {\n    let x: i32 = 5\n    x = 10\n    return x\n}\n",
    )
    r8 = _run_native(["check", p8])
    assert r8.returncode == 1
    out8 = r8.stdout + r8.stderr
    _assert_diag_snapshot(out8, p8, 3, 5, "    x = 10", "[VELO-E0026]")
    assert "= help: declare the binding with 'mut' to allow reassignment" in out8

    # 9. Escaping capturing stack closure
    p9 = _write(
        tmp_path,
        "09_closure_escape.vl",
        "act make_bad() -> dyn act(i32) -> i32 {\n    let k = 5\n    return act(x: i32) => x + k\n}\nact main() -> i32 { return 0 }\n",
    )
    r9 = _run_native(["check", p9])
    assert r9.returncode == 1
    _assert_diag_snapshot(
        r9.stdout + r9.stderr,
        p9,
        3,
        5,
        "    return act(x: i32) => x + k",
        "[VELO-E0045] Non-escaping stack closure cannot be returned from a function",
    )

    # 10. Invalid const generic argument
    p10 = _write(
        tmp_path,
        "10_invalid_const_generic.vl",
        "data Buf[T, const N: usize] {\n    items: [N]T\n}\nact main() -> i32 {\n    let b = Buf[i32, string] { items: [1, 2] }\n    return 0\n}\n",
    )
    r10 = _run_native(["check", p10])
    assert r10.returncode == 1
    _assert_diag_snapshot(
        r10.stdout + r10.stderr,
        p10,
        1,
        1,
        "data Buf[T, const N: usize] {",
        "Const generic argument 'string' must be a non-negative integer literal",
    )


def test_t62_lexer_diagnostics_no_semantic_summary_collision_native(tmp_path):
    """T6.2: Lexer errors (E0022/E0023/E0024) must not prepend unrelated semantic summaries."""
    if not os.path.exists(str(velo_exe())):
        pytest.skip("bin/velo.exe not built; skipping native test")

    p_bom = tmp_path / "bom.vl"
    p_bom.write_bytes(b"\xef\xbb\xbfact main() -> i32 { return 0 }\n")
    res_bom = _run_native(["check", str(p_bom).replace("\\", "/")])
    out_bom = res_bom.stdout + res_bom.stderr
    assert res_bom.returncode == 1
    assert "[VELO-E0023]" in out_bom
    assert "UTF-8 BOM is not supported" in out_bom
    assert "Unused outcome value" not in out_bom

    p_comment = _write(tmp_path, "unclosed.vl", "/* unclosed\nact main() -> i32 { return 0 }\n")
    res_c = _run_native(["check", p_comment])
    out_c = res_c.stdout + res_c.stderr
    assert res_c.returncode == 1
    assert "[VELO-E0022]" in out_c
    assert "Unclosed block comment" in out_c
    assert "Resource limit exceeded" not in out_c

    p_char = _write(tmp_path, "badchar.vl", "act main() -> i32 { let $ = 0; return 0 }\n")
    res_ch = _run_native(["check", p_char])
    out_ch = res_ch.stdout + res_ch.stderr
    assert res_ch.returncode == 1
    assert "[VELO-E0024]" in out_ch
    assert "Unknown character encountered" in out_ch
    assert "Type mismatch in variable declaration" not in out_ch




