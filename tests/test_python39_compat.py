"""The plugin supports Python 3.9: `X | None` in an annotation is a runtime TypeError there unless the module has `from __future__ import annotations`."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _annotations(tree):
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for a in n.args.args + n.args.kwonlyargs + n.args.posonlyargs:
                if a.annotation:
                    yield a.annotation
            if n.returns:
                yield n.returns


def test_modules_with_union_annotations_postpone_their_evaluation():
    offenders = []
    for path in sorted((ROOT / "scripts").glob("*.py")):
        tree = ast.parse(path.read_text())
        unions = any(isinstance(x, ast.BinOp) and isinstance(x.op, ast.BitOr) for ann in _annotations(tree) for x in ast.walk(ann))
        future = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names) for n in tree.body)
        if unions and not future:
            offenders.append(path.name)
    assert not offenders, f"{offenders}: add `from __future__ import annotations` (Python 3.9 cannot evaluate `X | None`)"
