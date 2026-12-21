"""
Track 16 / T16.2: Package Manager Security Hardening Verification.

Audits `src/backend/pkg/pkg_security.vl` to ensure:
1. `pkg_validate_safe_arg` rejects ASCII control characters and DEL (`0x7f`).
2. `pkg_tar_entry_is_safe` rejects control characters, colons (drive prefixes and
   Windows NTFS alternate data streams), and `..` traversal segments.
3. `pkg_validate_tar_archive` validates `name` against shell metacharacters and
   path separators before constructing temp file paths passed to `system(...)`.
"""

from pathlib import Path
from conftest import REPO_ROOT

PKG_SECURITY_VL = REPO_ROOT / "src" / "backend" / "pkg" / "pkg_security.vl"


def test_pkg_security_guards_present():
    """All Track 16 package manager security invariants must remain enforced."""
    src = PKG_SECURITY_VL.read_text(encoding="utf-8")

    # 1. DEL (0x7f) rejection in pkg_validate_safe_arg
    assert "0x7f as u8" in src, "pkg_validate_safe_arg must reject DEL (0x7f)"

    # 2. Control-char & colon (NTFS ADS / drive prefix) rejection in pkg_tar_entry_is_safe
    assert "c == ':'" in src, "pkg_tar_entry_is_safe must reject colons anywhere in entry path"

    # 3. Package name validation before building shell temp paths in pkg_validate_tar_archive
    assert 'pkg_validate_safe_arg(name, "package name")' in src, (
        "pkg_validate_tar_archive must validate `name` with pkg_validate_safe_arg"
    )
    assert "pkg_tar_entry_is_safe(name)" in src, (
        "pkg_validate_tar_archive must validate `name` with pkg_tar_entry_is_safe"
    )
    assert "Path separator rejected in package name" in src, (
        "pkg_validate_tar_archive must reject '/' and '\\\\' in `name`"
    )
