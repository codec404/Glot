from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class MigrationReport(BaseModel):
    visited: list[str] = Field(default_factory=list)
    human_review: list[str] = Field(default_factory=list)
    blocked: list[str] = Field(default_factory=list)
    layers: list[list[str]] = Field(default_factory=list)


def write_reports(cache_dir: Path, report: MigrationReport) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    md_lines = [
        "# Glot migration report",
        "",
        "## Visited",
        *[f"- `{v}`" for v in report.visited],
        "",
        "## Human review",
        *[f"- `{v}`" for v in report.human_review],
        "",
        "## Blocked",
        *[f"- `{v}`" for v in report.blocked],
        "",
    ]
    (cache_dir / "report.md").write_text("\n".join(md_lines), encoding="utf-8")
