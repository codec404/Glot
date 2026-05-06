from __future__ import annotations

from pathlib import Path

import pytest

from glot.config import (
    FileManifestEntry,
    GlotProjectConfig,
    GraphExtractionConfig,
    PythonImportGraphBackend,
)
from glot.graph.builder import build_adjacency, extract_python_edges
from glot.graph.python_ast import extract_python_edges_ast


def test_ast_and_tree_sitter_extract_same_edges(tmp_path: Path):
    pytest.importorskip("tree_sitter_python")

    (tmp_path / "leaf.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "mid.py").write_text(
        "import leaf\nfrom leaf import X\nimport json\n",
        encoding="utf-8",
    )
    (tmp_path / "root.py").write_text("from mid import X\n", encoding="utf-8")

    ast_edges_mid = extract_python_edges_ast(tmp_path / "mid.py", tmp_path)
    cfg_ts = GlotProjectConfig(
        graph_extraction=GraphExtractionConfig(python=PythonImportGraphBackend.TREE_SITTER)
    )
    ts_edges_mid = extract_python_edges(tmp_path / "mid.py", tmp_path, cfg_ts)
    assert ast_edges_mid == ts_edges_mid
    assert "leaf.py" in ast_edges_mid

    manifest = [
        FileManifestEntry(path="mid.py", test_command=["python", "-c", "1"]),
        FileManifestEntry(path="leaf.py", test_command=["python", "-c", "1"]),
        FileManifestEntry(path="root.py", test_command=["python", "-c", "1"]),
    ]
    cfg_ast = GlotProjectConfig()
    adj_ast = build_adjacency(manifest, cfg_ast, tmp_path)
    adj_ts = build_adjacency(manifest, cfg_ts, tmp_path)
    assert adj_ast == adj_ts
    assert adj_ts["root.py"] == {"mid.py"}
    assert adj_ts["mid.py"] == {"leaf.py"}
