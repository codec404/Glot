from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from glot.stub.python_stub import write_python_stub_shadow


def test_python_stub_shadow_import(tmp_path: Path):
    shadow = tmp_path / "shadow"
    write_python_stub_shadow(shadow, "dep.py", {"exports": {"VALUE": 99}})
    env = {**__import__("os").environ, "PYTHONPATH": str(shadow)}
    proc = subprocess.run(
        [sys.executable, "-c", "import dep; assert dep.VALUE == 99"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
