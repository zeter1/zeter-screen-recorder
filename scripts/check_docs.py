"""Read-only local documentation link and navigation-route checks."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from inspect_project import ROUTES

ROOT = Path(__file__).resolve().parents[1]


def check(root: Path) -> list[str]:
    errors = []
    docs = [root/"AGENTS.md", root/"README.md", root/"README_EN.md"]
    docs += sorted((root/"Docs").rglob("*.md"))
    docs += sorted((root/"agents").rglob("*.md"))
    docs += sorted((root/"screen_recorder").rglob("AGENTS.md"))
    pattern = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
    for file in docs:
        if not file.is_file():
            errors.append(f"missing documentation: {file.relative_to(root)}")
            continue
        fenced = False
        for line_num, line in enumerate(file.read_text(encoding="utf-8-sig").splitlines(), 1):
            if line.lstrip().startswith((chr(96)*3, "~~~")):
                fenced = not fenced
                continue
            if fenced:
                continue
            for match in pattern.finditer(line):
                link = match.group(1).strip()
                if link.startswith("<") and link.endswith(">"):
                    link = link[1:-1]
                parsed = urlsplit(link)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = (file.parent / unquote(parsed.path)).resolve()
                if not target.is_relative_to(root.resolve()) or not target.exists():
                    errors.append(f"{file.relative_to(root)}:{line_num}: {link}")
    for name, (_, docs, tests) in ROUTES.items():
        for doc in docs.split():
            if not (root/"Docs"/doc).is_file():
                errors.append(f"route {name}: missing Docs/{doc}")
        for test in tests.split():
            if not (root/test).is_file():
                errors.append(f"route {name}: missing {test}")
    return errors


def main():
    errors = check(ROOT)
    for error in errors:
        print("BROKEN:", error)
    print("DOC_CHECK:", "PASS" if not errors else "FAIL", f"({len(errors)} issues)")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
