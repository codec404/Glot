from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from glot.config import FileManifestEntry
from glot.testing.baseline import CommandCapture


class FileStatus(StrEnum):
    PENDING = "pending"
    VISITED = "visited"
    REWORK = "rework"
    HUMAN_REVIEW = "human_review"
    BLOCKED = "blocked"


class ReworkItem(BaseModel):
    source_path: str
    target_path: str
    test_command: list[str]
    attempts: int = 0
    last_failure_diff: str = ""
    last_capture: CommandCapture | None = None
    manifest_entry: FileManifestEntry | None = None


class FileNodeState(BaseModel):
    path: str
    status: FileStatus = FileStatus.PENDING
    migrated_path: str | None = None
    last_note: str = ""


class MigrationSession(BaseModel):
    """Persistent-friendly session snapshot."""

    file_states: dict[str, FileNodeState] = Field(default_factory=dict)
    rework_queue: list[ReworkItem] = Field(default_factory=list)
    human_review: list[str] = Field(default_factory=list)
    blocked: list[str] = Field(default_factory=list)
    visited: list[str] = Field(default_factory=list)


def session_from_manifest(manifest: list[FileManifestEntry]) -> MigrationSession:
    states = {
        e.path.replace("\\", "/"): FileNodeState(path=e.path.replace("\\", "/"))
        for e in manifest
    }
    return MigrationSession(file_states=states)


def save_session(path: Path, session: MigrationSession) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(session.model_dump_json(indent=2), encoding="utf-8")


def load_session(path: Path) -> MigrationSession | None:
    if not path.exists():
        return None
    return MigrationSession.model_validate_json(path.read_text(encoding="utf-8"))
