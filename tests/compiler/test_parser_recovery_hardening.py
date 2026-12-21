"""
Track 6 / T6.1: Parser Error-Recovery & Infinite-Loop Hardening.

Verifies that malformed declarations (`data`, `kind`, `pact`, `when`),
malformed `on` match blocks, and malformed struct literals always report
clean syntax errors and terminate immediately without hanging or exhausting
the zone arena.
"""

import subprocess
import pytest
from conftest import velo_exe, REPO_ROOT

VELO_EXE = velo_exe()


def _check_malformed(tmp_path, name: str, code: str):
    src = tmp_path / name
    src.write_text(code, encoding="utf-8")
    return subprocess.run(
        [str(VELO_EXE), "check", str(src)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )


MALFORMED_CASES = [
    (
        "when_inside_data.vl",
        """data Bad {
    x: i32
    when target_os == "windows" {
        y: i32
    }
}
act main() -> i32 { return 0 }
""",
    ),
    (
        "garbage_inside_data.vl",
        """data Bad {
    123 = +
    @
}
act main() -> i32 { return 0 }
""",
    ),
    (
        "garbage_inside_kind.vl",
        """kind BadKind {
    123
    when
}
act main() -> i32 { return 0 }
""",
    ),
    (
        "garbage_inside_pact.vl",
        """pact BadPact {
    data NotAMethod {}
    123
}
act main() -> i32 { return 0 }
""",
    ),
    (
        "garbage_inside_on.vl",
        """act main() -> i32 {
    let x = 1
    on x {
        =>
        { }
    }
    return 0
}
""",
    ),
    (
        "garbage_inside_struct_lit.vl",
        """data Pt { x: i32, y: i32 }
act main() -> i32 {
    let p = Pt { 123 = 456, }
    return 0
}
""",
    ),
    (
        "garbage_inside_when_decl.vl",
        """when true {
    123 = 456
}
act main() -> i32 { return 0 }
""",
    ),
]


@pytest.mark.parametrize("name,code", MALFORMED_CASES)
def test_parser_recovers_without_hang_or_arena_oom(tmp_path, name, code):
    """Malformed declarations/blocks must fail cleanly without hanging or OOMing."""
    res = _check_malformed(tmp_path, name, code)
    combined = res.stdout + res.stderr
    assert res.returncode != 0, f"Expected syntax error for {name}"
    assert "Velo Fatal Error" not in combined, f"Fatal arena OOM on {name}:\n{combined}"
    assert "Zone Arena" not in combined, f"Zone arena exhaustion on {name}:\n{combined}"
