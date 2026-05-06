from __future__ import annotations

from pathlib import Path
import sys

import yaml

from glot.config import GlotEnv
from glot.migrate.engine import run_migration


def _write_min_repo(root: Path) -> None:
    gdir = root / ".glot"
    gdir.mkdir(parents=True)
    (root / "leaf.py").write_text("VALUE = 42\n", encoding="utf-8")
    (root / "parent.py").write_text("import leaf\nassert leaf.VALUE == 42\n", encoding="utf-8")
    cfg = {
        "source_root": ".",
        "target_root": "migrated",
        "target_language": "python",
        "target_file_suffix": ".py",
        "manifest_path": ".glot/manifest.yaml",
        "cache_dir": ".glot/cache",
        "max_rework_attempts": 2,
        "dry_run": False,
        "stub_upstream_human_review": True,
        "stub_ecosystem": "python",
        "llm_provider": "mock",
    }
    (gdir / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    man = {
        "files": [
            {
                "path": "leaf.py",
                "test_command": [sys.executable, "-c", "import leaf; assert leaf.VALUE==42"],
            },
            {
                "path": "parent.py",
                "test_command": [sys.executable, "-c", "import parent"],
                "baseline_capture_command": [
                    sys.executable,
                    "-c",
                    'import json; print(json.dumps({"VALUE": 42}))',
                ],
            },
        ]
    }
    (gdir / "manifest.yaml").write_text(yaml.safe_dump(man), encoding="utf-8")


def test_run_migration_mock_llm_visits_all(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_min_repo(tmp_path)
    report = run_migration(tmp_path / ".glot/config.yaml", GlotEnv(), print, rerun_baseline=True)
    assert set(report.visited) == {"leaf.py", "parent.py"}
    assert not report.human_review
