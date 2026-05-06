from __future__ import annotations

from glot.graph.builder import compute_layers


def test_layers_leaf_inward():
    # a -> b -> c  (a depends on b, b on c); c is leaf
    adj = {
        "a": {"b"},
        "b": {"c"},
        "c": set(),
    }
    layers = compute_layers(adj)
    assert layers[0] == ["c"]
    assert layers[1] == ["b"]
    assert layers[2] == ["a"]


def test_layers_parallel_leaves():
    adj = {
        "root": {"l1", "l2"},
        "l1": set(),
        "l2": set(),
    }
    layers = compute_layers(adj)
    assert layers[0] == ["l1", "l2"]
    assert layers[1] == ["root"]
