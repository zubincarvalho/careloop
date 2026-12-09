"""PHI scan catches real-shaped identifiers and lets the synthetic ranges through.

Bad samples are assembled at runtime so this file never contains them literally.
"""

import importlib.util

from app.config import REPO_ROOT

spec = importlib.util.spec_from_file_location("phi_scan", REPO_ROOT / "scripts" / "phi_scan.py")
phi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phi)


def kinds(text: str) -> list[str]:
    return [k for _, k, _ in phi.scan_text(text, set())]


def test_synthetic_values_pass():
    ok = "Call +1 555-010-0142 or +15550100187, email staff@example.com, BP 152/94, 2026-11-05."
    assert kinds(ok) == []


def test_real_shaped_values_fail():
    phone = "+1 415" + "-555-" + "2671"
    email = "jane.doe" + "@" + "gmail.com"
    ssn = "123" + "-45-" + "6789"
    dob = "DOB: " + "/".join(["04", "12", "1961"])
    assert kinds(phone) == ["phone"]
    assert kinds(email) == ["email"]
    assert kinds(ssn) == ["ssn"]
    assert "dob" in kinds(dob)


def test_allowlist(tmp_path):
    phone = "(650) " + "253-0000"
    assert phi.scan_text(phone, {phone}) == []


def test_scan_paths_reports_file_and_line(tmp_path):
    f = tmp_path / "note.txt"
    f.write_text("fine line\nreach me at " + "212" + "-867-" + "5309\n")
    findings = phi.scan_paths([f])
    assert [(n, k) for _, n, k, _ in findings] == [(2, "phone")]


def test_repo_is_clean():
    assert phi.scan_paths(phi.git_files(staged=False)) == []
