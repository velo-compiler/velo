"""
Track 9 / T9.1: C99 Runtime Header Hardening & Parity Audit.

Verifies:
- Byte-for-byte parity between `runtime/velo_runtime.h` and `velo/runtime/velo_runtime.h`
- Zero banned unsafe C string calls (`strcpy(`, `strcat(`, `sprintf(`, `gets(`) in runtime headers
- Zero-length `NULL`-safe guards on `velo_byte_copy`, `velo_byte_move`, `velo_byte_set`,
  and `velo_freestanding_memcpy`
- Overflow guards (`SIZE_MAX - header_size`) in `velo_heap_alloc` and `velo_heap_realloc`
"""

import hashlib
import re
from pathlib import Path
from conftest import REPO_ROOT


RUNTIME_MAIN = REPO_ROOT / "runtime" / "velo_runtime.h"
RUNTIME_MIRROR = REPO_ROOT / "velo" / "runtime" / "velo_runtime.h"
RUNTIME_FREESTANDING = REPO_ROOT / "runtime" / "velo_freestanding.h"


def test_runtime_headers_byte_identical():
    """`runtime/velo_runtime.h` and `velo/runtime/velo_runtime.h` must never drift."""
    h1 = hashlib.sha256(RUNTIME_MAIN.read_bytes()).hexdigest()
    h2 = hashlib.sha256(RUNTIME_MIRROR.read_bytes()).hexdigest()
    assert h1 == h2, f"Runtime headers drifted: {h1} != {h2}"


def test_runtime_headers_free_of_unsafe_c_string_calls():
    """Runtime headers must not invoke unbounded C string functions."""
    banned = re.compile(r"\b(strcpy|strcat|sprintf|gets)\s*\(")
    for hdr in (RUNTIME_MAIN, RUNTIME_FREESTANDING):
        text = hdr.read_text(encoding="utf-8", errors="replace")
        matches = banned.findall(text)
        assert not matches, f"Unsafe C calls {matches} found in {hdr.name}"


def test_runtime_zero_length_and_overflow_guards_present():
    """Allocator header overflow and zero-length memcpy/memmove/memset UB guards must be present."""
    rt = RUNTIME_MAIN.read_text(encoding="utf-8", errors="replace")
    assert "if (total > SIZE_MAX - header_size)" in rt
    assert "if (new_total > SIZE_MAX - header_size)" in rt
    assert rt.count("if (count == 0) return;") >= 3

    fs = RUNTIME_FREESTANDING.read_text(encoding="utf-8", errors="replace")
    assert "if (n == 0) return dest;" in fs
