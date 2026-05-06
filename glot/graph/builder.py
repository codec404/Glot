from __future__ import annotations

from pathlib import Path
from typing import Iterable

from glot.config import FileManifestEntry, GlotProjectConfig, PythonImportGraphBackend
from glot.graph.python_ast import extract_python_edges_ast
from glot.graph.python_tree_sitter import extract_python_edges_tree_sitter


def extract_python_edges(file_path: Path, source_root: Path, config: GlotProjectConfig) -> set[str]:
    if config.graph_extraction.python == PythonImportGraphBackend.TREE_SITTER:
        return extract_python_edges_tree_sitter(file_path, source_root)
    return extract_python_edges_ast(file_path, source_root)


def build_adjacency(
    manifest_files: list[FileManifestEntry],
    config: GlotProjectConfig,
    source_root: Path,
    enable_python: bool = True,
) -> dict[str, set[str]]:
    """
    adjacency[consumer] = set of provider paths (relative posix) consumer depends on.
    """
    consumers = {f.path.replace("\\", "/") for f in manifest_files}
    adj: dict[str, set[str]] = {c: set() for c in consumers}

    for entry in manifest_files:
        consumer = entry.path.replace("\\", "/")
        fp = source_root / consumer
        if enable_python and fp.suffix == ".py" and fp.is_file():
            for prov in extract_python_edges(fp, source_root, config):
                if prov in consumers:
                    adj[consumer].add(prov)

    for edge in config.extra_edges:
        c, p = edge.consumer.replace("\\", "/"), edge.provider.replace("\\", "/")
        if c in adj and p in consumers:
            adj[c].add(p)

    for edge in config.ignore_edges:
        c, p = edge.consumer.replace("\\", "/"), edge.provider.replace("\\", "/")
        adj[c].discard(p)

    return adj


def compute_layers(adj: dict[str, set[str]]) -> list[list[str]]:
    """
    Layers from leaves inward: each layer is nodes with no remaining dependencies
    (outdegree 0 in adj where adj[u] = deps of u).
    """
    adj_work = {k: set(v) for k, v in adj.items()}
    remaining = set(adj_work.keys())
    layers: list[list[str]] = []

    while remaining:
        layer = sorted([u for u in remaining if len(adj_work[u]) == 0])
        if not layer:
            cycle_nodes = sorted(remaining)
            layers.append(cycle_nodes)
            break
        layers.append(layer)
        for u in layer:
            remaining.discard(u)
        for u in list(remaining):
            adj_work[u] -= set(layer)

    return layers


def edges_for_dot(adj: dict[str, set[str]]) -> Iterable[tuple[str, str]]:
    for consumer, provs in sorted(adj.items()):
        for p in sorted(provs):
            yield consumer, p
