"""
Track 6 / T6.3: Deterministic Compiler Crash-Resistance & Malformed-Input Fuzz Suite.

Feeds a deterministic corpus of malformed, truncated, deeply nested, BOM-prefixed,
and control-byte `.vl` inputs into `velo check` to guarantee clean termination
with zero hangs, zero OOMs, and zero fatal runtime aborts.
"""

import subprocess
import pytest
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


CORPUS = [
    ("empty.vl", b""),
    ("only_newlines.vl", b"\n\n\n\n"),
    ("utf8_bom.vl", b"\xef\xbb\xbfact main() -> i32 { return 0 }\n"),
    ("unclosed_block_comment.vl", b"/* unclosed\n/* nested\nact main() {}\n"),
    ("unclosed_string.vl", b'act main() -> i32 { let s = "unterminated\nreturn 0 }\n'),
    ("invalid_escape.vl", b'act main() -> i32 { let s = "\\q\\z\\9"; return 0 }\n'),
    ("truncated_act.vl", b"act main("),
    ("truncated_data.vl", b"data Foo[T, const N: usize] { x: "),
    ("truncated_kind.vl", b"kind E { A(x: "),
    ("truncated_pact.vl", b"pact P { act f(self: "),
    ("truncated_on.vl", b"act main() { on 1 { 0 => "),
    ("truncated_zone.vl", b"act main() { zone { let x = "),
    ("deep_parens.vl", b"act main() -> i32 { return " + b"(" * 300 + b"1" + b")" * 300 + b" }\n"),
    ("deep_braces.vl", b"act main() { " + b"{ " * 280 + b"}" * 280 + b" }\n"),
    ("deep_comments.vl", b"/* " * 140 + b"*/ " * 140 + b"act main() {}\n"),
    ("stray_symbols.vl", b"@#$%^&*!~`?;:|\\\n"),
    ("null_byte_middle.vl", b"act main() -> i32 {\x00 return 0 }\n"),
    ("unbalanced_brackets.vl", b"act f[T[[[[](x: [[[[i32) -> ]]] { return [[ }\n"),
    ("broken_generic_const.vl", b"data B[const N: , T: ] { a: [N]T }\n"),
    ("broken_closure.vl", b"act main() { let f = act(x: => x + ; }\n"),
]


@pytest.mark.parametrize("name,payload", CORPUS)
def test_compiler_fuzz_corpus_no_crash_or_oom(tmp_path, name, payload):
    """Every malformed input must terminate cleanly within timeout without fatal crash/OOM."""
    src = tmp_path / name
    src.write_bytes(payload)
    res = subprocess.run(
        [str(VELO_EXE), "check", str(src)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    combined = res.stdout + res.stderr
    assert "Velo Fatal Error" not in combined, f"Fatal error on {name}:\n{combined}"
    assert "Zone Arena" not in combined, f"Zone Arena OOM on {name}:\n{combined}"
    assert res.returncode in (0, 1), f"Unexpected crash exit code {res.returncode} on {name}:\n{combined}"
