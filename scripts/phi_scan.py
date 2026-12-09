"""Fail if the repo contains anything shaped like real contact details or identifiers.

Flags phone numbers outside +1555010xxxx, emails outside example.com, SSN-shaped values,
and date-of-birth-shaped dates. Exact strings in scripts/phi_allowlist.txt are allowed.
Usage: phi_scan.py [--staged] [paths...]
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "scripts" / "phi_allowlist.txt"
SKIP_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".db", ".zip"}
SKIP_NAMES = {"package-lock.json", "uv.lock"}

PHONE = re.compile(r"(?<![\w.+])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?![\w])")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
SSN = re.compile(r"(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])")
DOB_LABELED = re.compile(
    r"(?i)\b(?:dob|d\.o\.b\.|date of birth|birth ?date|born)\b"
    r"\W{0,3}\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}"
)
DATE_MDY = re.compile(
    r"(?<![\d/])(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/(?:19|20)\d{2}(?![\d/])"
)
FAKE_PHONE = re.compile(r"^1?555010\d{4}$")


def allowlist() -> set[str]:
    if not ALLOWLIST.exists():
        return set()
    lines = ALLOWLIST.read_text().splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def scan_text(text: str, allowed: set[str]) -> list[tuple[int, str, str]]:
    findings = []
    for n, line in enumerate(text.splitlines(), 1):
        for m in PHONE.finditer(line):
            digits = re.sub(r"\D", "", m.group())
            if not FAKE_PHONE.match(digits) and m.group() not in allowed:
                findings.append((n, "phone", m.group()))
        for m in EMAIL.finditer(line):
            domain = m.group(1).lower()
            if domain != "example.com" and not domain.endswith(".example.com"):
                if m.group() not in allowed:
                    findings.append((n, "email", m.group()))
        for kind, pattern in (("ssn", SSN), ("dob", DOB_LABELED), ("dob", DATE_MDY)):
            for m in pattern.finditer(line):
                if m.group() not in allowed:
                    findings.append((n, kind, m.group()))
    return findings


def git_files(staged: bool) -> list[Path]:
    if staged:
        cmd = [["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"]]
    else:
        cmd = [["git", "ls-files"], ["git", "ls-files", "--others", "--exclude-standard"]]
    names: list[str] = []
    for c in cmd:
        names += subprocess.run(
            c, cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.split()
    return [ROOT / n for n in dict.fromkeys(names)]


def scan_paths(paths: list[Path]) -> list[tuple[Path, int, str, str]]:
    allowed = allowlist()
    out = []
    for path in paths:
        if not path.is_file() or path.suffix.lower() in SKIP_SUFFIXES or path.name in SKIP_NAMES:
            continue
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        out += [(path, n, kind, value) for n, kind, value in scan_text(text, allowed)]
    return out


def main(argv: list[str]) -> int:
    staged = "--staged" in argv
    explicit = [Path(a).resolve() for a in argv if not a.startswith("--")]
    paths = explicit or git_files(staged)
    findings = scan_paths(paths)
    for path, n, kind, value in findings:
        rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        print(f"{rel}:{n}: {kind}: {value}")
    if findings:
        print(f"PHI scan failed: {len(findings)} finding(s). Use synthetic values only.")
        return 1
    print(f"PHI scan passed: {len(paths)} files checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
