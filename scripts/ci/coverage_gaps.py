"""Turn Coverage.py JSON into a module/function gap inventory for the tested commit."""

import argparse
import ast
import json
from pathlib import Path


def inventory(data, root):
    rows = []
    for filename, detail in sorted(data["files"].items()):
        path = root / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=filename)
        missing = set(detail["missing_lines"])
        executable = missing | set(detail["executed_lines"])
        functions = []

        def visit(node, prefix=""):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + child.name
                    if not isinstance(child, ast.ClassDef):
                        # Definition lines run on import; use the body to identify untested functions.
                        first = child.body[0].lineno
                        body = executable.intersection(range(first, child.end_lineno + 1))
                        gaps = body & missing
                        if gaps:
                            state = "untested" if gaps == body else "partial"
                            functions.append((name, state, sorted(gaps)))
                    visit(child, name + ".")
                else:
                    visit(child, prefix)

        visit(tree)
        rows.append((filename, detail["summary"], functions, sorted(missing)))
    return rows


def render(data, root, revision):
    lines = [
        "# Backend test gaps",
        "",
        f"Commit: `{revision}`",
        "",
        f"Combined line coverage: **{data['totals']['percent_covered']:.2f}%**; required: **70%**.",
        "",
        "Generated from the same run's coverage.json. Partial functions have unexecuted branches/lines;",
        "untested functions have no executed executable body lines. This is not model accuracy.",
        "",
        "| Module | Covered / executable lines | Coverage | Missing lines |",
        "| --- | ---: | ---: | --- |",
    ]
    rows = inventory(data, root)
    for filename, summary, _, missing in rows:
        lines.append(
            f"| `{filename}` | {summary['covered_lines']} / {summary['num_statements']} | "
            f"{summary['percent_covered']:.2f}% | {', '.join(map(str, missing)) or 'none'} |"
        )
    lines.extend(
        [
            "",
            "## Functions with gaps",
            "",
            "| Module | Function | Status | Missing body lines |",
            "| --- | --- | --- | --- |",
        ]
    )
    for filename, _, functions, _ in rows:
        for name, state, missing in functions:
            lines.append(f"| `{filename}` | `{name}` | {state} | {', '.join(map(str, missing))} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(data, args.root, args.revision), encoding="utf-8")


if __name__ == "__main__":
    main()
