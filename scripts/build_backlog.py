"""Render BACKLOG.md into LaTeX for the writeups.

Writes docs/writeups/backlog_table.tex and docs/writeups/backlog_summary.tex.
Run: python scripts/build_backlog.py
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKLOG = ROOT / "BACKLOG.md"
OUT = ROOT / "docs" / "writeups"
STATUSES = ("Done", "In Progress", "To Do")
CHIP = {"Done": "done", "In Progress": "prog", "To Do": "todo"}


def parse(text: str) -> dict[str, list[dict]]:
    """Milestone name to its task rows, in file order."""
    milestones: dict[str, list[dict]] = {}
    current = None
    for line in text.splitlines():
        heading = re.match(r"^## (Alpha|Beta|Final)\s*$", line)
        if heading:
            current = milestones.setdefault(heading.group(1), [])
            continue
        if line.startswith("## "):
            current = None
        if current is None or not re.match(r"^\| CL-\d+", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        task_id, title, description, status, priority = cells
        if status not in STATUSES:
            raise ValueError(f"{task_id}: unknown status {status!r}")
        current.append(
            {
                "id": task_id,
                "title": title,
                "description": description,
                "status": status,
                "priority": priority,
            }
        )
    return milestones


def short(text: str) -> str:
    """First sentence of a description, keeping a leading "Stretch." tag with the next one."""
    sentences = re.split(r"(?<=\.)\s+", text)
    n = 2 if sentences[0] == "Stretch." else 1
    return " ".join(sentences[:n])


SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\^{}",
}


def tex(text: str) -> str:
    """Escape LaTeX specials and turn `code` spans into \\texttt."""
    out = []
    for part in re.split(r"(`[^`]+`)", text):
        code = part.startswith("`")
        body = re.sub(
            r"[\\&%$#_{}~^]",
            lambda m: SPECIALS[m.group()],
            part.strip("`") if code else part,
        )
        out.append(rf"\texttt{{{body}}}" if code else body)
    return re.sub(r'"([^"]*)"', r"``\1''", "".join(out))


def table(milestones: dict[str, list[dict]]) -> str:
    lines = [
        r"\begin{xltabular}{\linewidth}"
        r"{@{}l >{\raggedright}p{3.1cm} >{\raggedright\arraybackslash}X l l@{}}",
        r"\toprule",
        (
            r"\textbf{ID} & \textbf{Title} & \textbf{Description} & \textbf{Status} & "
            r"\textbf{Priority} \\"
        ),
        r"\midrule\endhead",
    ]
    for i, (name, rows) in enumerate(milestones.items()):
        if i:
            lines.append(r"\midrule")
        lines.append(rf"\multicolumn{{5}}{{@{{}}l}}{{\textbf{{{name}}}}} \\")
        for r in rows:
            lines.append(
                f"{r['id']} & {tex(r['title'])} & {tex(short(r['description']))} & "
                rf"\stat{{{CHIP[r['status']]}}}{{{r['status']}}} & {r['priority']} \\"
            )
    lines += [r"\bottomrule", r"\end{xltabular}", ""]
    return "\n".join(lines)


def summary(milestones: dict[str, list[dict]]) -> str:
    parts = []
    for name, rows in milestones.items():
        counts = ", ".join(
            f"{sum(r['status'] == s for r in rows)} {s}" for s in STATUSES
        )
        parts.append(f"{name}: {counts}")
    return "; ".join(parts) + ".\n"


def main() -> None:
    milestones = parse(BACKLOG.read_text())
    (OUT / "backlog_table.tex").write_text(table(milestones))
    (OUT / "backlog_summary.tex").write_text(summary(milestones))
    total = sum(len(r) for r in milestones.values())
    print(f"wrote {total} tasks to {OUT / 'backlog_table.tex'}")


if __name__ == "__main__":
    main()
