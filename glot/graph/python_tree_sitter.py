from __future__ import annotations

from pathlib import Path

from glot.graph.python_resolve import resolve_py_module


def _first_identifier_segment(dotted_name_node, source: bytes) -> str | None:
    for child in dotted_name_node.children:
        if child.type == "identifier":
            return source[child.start_byte : child.end_byte].decode("utf-8", errors="replace")
    return None


def _roots_from_import_statement(stmt, source: bytes) -> list[str]:
    names: list[str] = []
    for child in stmt.children:
        if child.type == "dotted_name":
            seg = _first_identifier_segment(child, source)
            if seg:
                names.append(seg)
        elif child.type == "aliased_import":
            for sub in child.children:
                if sub.type == "dotted_name":
                    seg = _first_identifier_segment(sub, source)
                    if seg:
                        names.append(seg)
    return names


def _absolute_module_root_from_import_from(stmt, source: bytes) -> str | None:
    mod = stmt.child_by_field_name("module_name")
    if mod is None or mod.type == "relative_import":
        return None
    if mod.type != "dotted_name":
        return None
    return _first_identifier_segment(mod, source)


def extract_python_edges_tree_sitter(file_path: Path, source_root: Path) -> set[str]:
    """Resolve in-repo imports using tree-sitter-python (requires `pip install glot[tree-sitter]`)."""
    try:
        import tree_sitter_python as tsp
        from tree_sitter import Language, Parser
    except ImportError as e:
        raise ImportError(
            "graph_extraction.python is set to tree_sitter; install parsers with "
            "`pip install glot[tree-sitter]` (or `tree-sitter tree-sitter-python`)."
        ) from e

    deps: set[str] = set()
    try:
        text = file_path.read_bytes()
    except OSError:
        return deps

    language = Language(tsp.language())
    parser = Parser(language)
    tree = parser.parse(text)
    root = tree.root_node

    def walk(node):
        if node.type == "import_statement":
            for seg in _roots_from_import_statement(node, text):
                cand = resolve_py_module(seg, source_root)
                if cand:
                    deps.add(cand)
        elif node.type == "import_from_statement":
            mod = _absolute_module_root_from_import_from(node, text)
            if mod:
                cand = resolve_py_module(mod, source_root)
                if cand:
                    deps.add(cand)
        for c in node.children:
            walk(c)

    walk(root)
    return deps
