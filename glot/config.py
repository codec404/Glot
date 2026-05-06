from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class GraphOverride(BaseModel):
    """Manual dependency edge: consumer depends on provider (consumer -> provider)."""

    consumer: str
    provider: str


class PythonImportGraphBackend(StrEnum):
    AST = "ast"
    TREE_SITTER = "tree_sitter"


class GraphExtractionConfig(BaseModel):
    """Which parser extracts import edges for each language (extensible for future grammars)."""

    python: PythonImportGraphBackend = PythonImportGraphBackend.AST


class FileManifestEntry(BaseModel):
    """Per-source-file test definition."""

    path: str
    test_command: list[str] = Field(
        ...,
        description="argv for subprocess; first element is executable",
    )
    cwd: str | None = Field(None, description="Working directory relative to source_root")
    env: dict[str, str] = Field(default_factory=dict)
    baseline_capture_command: list[str] | None = Field(
        None,
        description="Optional command that prints JSON fixtures to stdout",
    )


class GlotProjectConfig(BaseModel):
    """Project `.glot/config.yaml` (or path via CLI)."""

    source_root: str = "."
    target_root: str = "migrated"
    target_language: str = "typescript"
    target_file_suffix: str | None = None
    manifest_path: str = ".glot/manifest.yaml"
    cache_dir: str = ".glot/cache"
    max_rework_attempts: int = 3
    dry_run: bool = False
    stub_upstream_human_review: bool = True
    stub_ecosystem: str = "python"

    extra_edges: list[GraphOverride] = Field(default_factory=list)
    ignore_edges: list[GraphOverride] = Field(default_factory=list)

    graph_extraction: GraphExtractionConfig = Field(default_factory=GraphExtractionConfig)

    llm_provider: str = "mock"
    llm_model: str = "gpt-4o-mini"

    @field_validator("source_root", "target_root")
    @classmethod
    def strip_slash(cls, v: str) -> str:
        return v.strip() or "."


def load_project_config(path: Path) -> GlotProjectConfig:
    raw: dict[str, Any]
    if not path.exists():
        return GlotProjectConfig()
    data = path.read_text(encoding="utf-8")
    raw = yaml.safe_load(data) or {}
    return GlotProjectConfig.model_validate(raw)


def load_manifest(path: Path) -> list[FileManifestEntry]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    files = raw.get("files") or []
    return [FileManifestEntry.model_validate(f) for f in files]


class GlotEnv(BaseSettings):
    """Runtime env (API keys)."""

    model_config = SettingsConfigDict(
        env_prefix="GLOT_",
        env_file=".env",
        extra="ignore",
    )
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
