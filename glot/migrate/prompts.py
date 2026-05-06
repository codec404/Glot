from __future__ import annotations

from pathlib import Path

from glot.config import GlotProjectConfig


def build_migration_prompt(
    config: GlotProjectConfig,

    source_path: str,

    source_body: str,

    dependency_summaries: list[tuple[str, str]],

    failure_feedback: str | None = None,

) -> tuple[str, str]:
    system = (
        f"You are an expert software engineer migrating code to {config.target_language}. "
        "Preserve observable behavior and public APIs. Output only the migrated file body, "
        "no markdown fences unless the target language requires it."
    )
    parts = [
        f"SOURCE PATH: {source_path}",
        f"TARGET LANGUAGE: {config.target_language}",
    ]
    if dependency_summaries:
        parts.append("DEPENDENCIES (paths and snippets from repo):")
        for p, snippet in dependency_summaries:
            parts.append(f"--- {p} ---\n{snippet}\n")
    parts.append("SOURCE FILE:\n" + source_body)
    if failure_feedback:
        parts.append("PREVIOUS ATTEMPT FAILED TESTS / DIFF:\n" + failure_feedback)
    user = "\n\n".join(parts)
    return system, user


def read_snippet(path: Path, max_bytes: int = 8000) -> str:
    if not path.is_file():
        return ""
    data = path.read_bytes()[:max_bytes]
    return data.decode("utf-8", errors="replace")
