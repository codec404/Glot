from __future__ import annotations

import ast
from pathlib import Path

from glot.graph.python_resolve import resolve_py_module


def extract_python_edges_ast(file_path: Path, source_root: Path) -> set[str]:
    """Return provider paths (posix rel to source_root) this file imports (stdlib `ast`)."""
    deps: set[str] = set()
    try:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    except (OSError, SyntaxError):
        return deps

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name.split(".")[0]
                cand = resolve_py_module(mod, source_root)
                if cand:
                    deps.add(cand)
        elif isinstance(node, ast.ImportFrom):
            if node.module is None:
                continue
            mod = node.module.split(".")[0]
            cand = resolve_py_module(mod, source_root)
            if cand:
                deps.add(cand)
    return deps
