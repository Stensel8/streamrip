"""The same function written twice is a bug waiting to drift apart.

Two bodies count as the same when their shape is the same after blanking what a
copy-paste changes: local names, attribute names and constants. What is left is
the structure -- the loops, the calls, the branches -- so a body that only looks
similar (two services' quality maps, two different parsers) stays different here.

Small functions are left alone: a three-line guard repeated in two places is
often clearer than a helper for it. The threshold is `LEAST_LINES`.

When a pair really is the right shape for both places, extract the shared part,
or name it in `ALLOWED` with the reason. That list is meant to stay nearly empty.
"""

import ast
import pathlib

LEAST_LINES = 8
ROOT = pathlib.Path(__file__).resolve().parent.parent / "streamrip"

# (path, function) pairs whose sameness is known and deliberate.
ALLOWED: set[tuple[str, str]] = set()


class _Blank(ast.NodeTransformer):
    """Everything a copy-paste renames, turned into the same thing."""

    def visit_Name(self, node):
        node.id = "_"
        return node

    def visit_Attribute(self, node):
        self.generic_visit(node)
        node.attr = "_"
        return node

    def visit_Constant(self, node):
        node.value = 0
        return node

    def visit_arg(self, node):
        node.arg = "_"
        node.annotation = None
        return node

    def visit_keyword(self, node):
        self.generic_visit(node)
        node.arg = None
        return node


def _shape(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    clone = _Blank().visit(ast.Module(body=node.body, type_ignores=[]))
    return ast.dump(clone, annotate_fields=False, include_attributes=False)


def _functions(root: pathlib.Path):
    """(path, line, name, shape) for every function long enough to compare."""
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.name.startswith("__") and node.name.endswith("__"):
                continue
            if (node.end_lineno or 0) - node.lineno < LEAST_LINES:
                continue
            yield str(path.relative_to(root)), node.lineno, node.name, _shape(node)


def _duplicates(root: pathlib.Path) -> list[list[tuple[str, int, str]]]:
    """Every group of two or more functions in `root` with the same shape."""
    groups: dict[str, list[tuple[str, int, str]]] = {}
    for path, line, name, shape in _functions(root):
        groups.setdefault(shape, []).append((path, line, name))
    found = []
    for members in groups.values():
        if len(members) < 2:
            continue
        names = {(path, name) for path, _, name in members}
        if len(names) < 2 or names <= ALLOWED:
            continue
        found.append(members)
    return found


def test_no_function_is_written_twice():
    found = _duplicates(ROOT)
    lines = [
        "These functions are the same body twice; share the part they have in common:"
    ]
    lines += [
        "  " + ", ".join(f"{path}:{line} {name}()" for path, line, name in members)
        for members in found
    ]
    assert not found, "\n".join(lines)


def test_the_guard_notices_a_copy_paste(tmp_path):
    """The check above is only worth something if it can fail."""
    body = "\n".join(
        [
            "async def work(self, item):",
            "    total = 0",
            "    for one in item:",
            "        total += one",
            "        if total > 100:",
            "            break",
            "    await self.save(item, total)",
            "    print(total)",
            "    return total",
            "",
        ]
    )
    (tmp_path / "one.py").write_text(body, encoding="utf-8")
    (tmp_path / "two.py").write_text(body.replace("work", "again"), encoding="utf-8")

    found = _duplicates(tmp_path)

    assert len(found) == 1
    assert {name for _, _, name in found[0]} == {"work", "again"}
