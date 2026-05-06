from __future__ import annotations

from pathlib import Path


def to_posix_under_root(p: Path, root: Path) -> str:
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def resolve_py_module(top_level: str, source_root: Path) -> str | None:
    """Map import top-level name to a project file if it exists."""
    direct = source_root / f"{top_level}.py"
    pkg_init = source_root / top_level / "__init__.py"
    if direct.is_file():
        return to_posix_under_root(direct, source_root)
    if pkg_init.is_file():
        return to_posix_under_root(pkg_init, source_root)
    return None
