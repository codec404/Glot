from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class CommandCapture(BaseModel):
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0


class BaselineRecord(BaseModel):
    """Stored baseline for a file + test command identity."""

    file_path: str
    test_command: list[str]
    capture: CommandCapture
    capture_json: dict[str, Any] | None = None


class BaselineStore:
    def __init__(self, cache_dir: Path | None = None) -> None:
        self._memory: dict[str, BaselineRecord] = {}
        self.cache_dir = cache_dir

    def _key(self, file_path: str, test_command: list[str]) -> str:
        return json.dumps({"p": file_path, "c": test_command}, sort_keys=True)

    def _file_for_key(self, k: str) -> Path:
        digest = hashlib.sha256(k.encode("utf-8")).hexdigest()[:24]
        assert self.cache_dir is not None
        return self.cache_dir / f"baseline_{digest}.json"

    def put(self, record: BaselineRecord) -> None:
        k = self._key(record.file_path, record.test_command)
        self._memory[k] = record
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path = self._file_for_key(k)
            path.write_text(record.model_dump_json(indent=2), encoding="utf-8")

    def get(self, file_path: str, test_command: list[str]) -> BaselineRecord | None:
        k = self._key(file_path, test_command)
        if k in self._memory:
            return self._memory[k]
        if self.cache_dir is None:
            return None
        path = self._file_for_key(k)
        if path.exists():
            rec = BaselineRecord.model_validate_json(path.read_text(encoding="utf-8"))
            self._memory[k] = rec
            return rec
        return None

    def all_records(self) -> list[BaselineRecord]:
        return list(self._memory.values())


def captures_match(expected: CommandCapture, actual: CommandCapture) -> bool:
    return (
        expected.exit_code == actual.exit_code
        and expected.stdout == actual.stdout
        and expected.stderr == actual.stderr
    )


def diff_captures(expected: CommandCapture, actual: CommandCapture) -> str:
    lines: list[str] = []
    if expected.exit_code != actual.exit_code:
        lines.append(f"exit_code: expected {expected.exit_code}, got {actual.exit_code}")
    if expected.stdout != actual.stdout:
        lines.append("--- stdout expected ---")
        lines.append(expected.stdout)
        lines.append("--- stdout actual ---")
        lines.append(actual.stdout)
    if expected.stderr != actual.stderr:
        lines.append("--- stderr expected ---")
        lines.append(expected.stderr)
        lines.append("--- stderr actual ---")
        lines.append(actual.stderr)
    return "\n".join(lines) if lines else "no diff"


class SubprocessTestRunner:
    def run_command(
        self,
        argv: list[str],
        cwd: Path,
        env: dict[str, str] | None = None,
    ) -> CommandCapture:
        import os
        import subprocess

        merged = {**os.environ, **(env or {})}
        start = time.perf_counter()
        proc = subprocess.run(
            argv,
            cwd=str(cwd),
            env=merged,
            capture_output=True,
            text=True,
            timeout=600,
        )
        duration_ms = int((time.perf_counter() - start) * 1000)
        return CommandCapture(
            exit_code=proc.returncode,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            duration_ms=duration_ms,
        )

    def run_capture_json(
        self,
        argv: list[str],
        cwd: Path,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        cap = self.run_command(argv, cwd, env)
        if cap.exit_code != 0:
            return None
        try:
            return json.loads(cap.stdout)
        except json.JSONDecodeError:
            return None
