from __future__ import annotations

"""Orchestration: baselines, layering, migration, rework, stubs."""

import os
from pathlib import Path
from typing import Any

from glot.config import FileManifestEntry, GlotEnv, GlotProjectConfig, load_manifest, load_project_config
from glot.graph.builder import build_adjacency, compute_layers
from glot.migrate.llm import LlmClient, make_llm
from glot.migrate.prompts import build_migration_prompt, read_snippet
from glot.report import MigrationReport, write_reports
from glot.state.session import (
    FileStatus,
    MigrationSession,
    ReworkItem,
    save_session,
    session_from_manifest,
)
from glot.stub.python_stub import clear_shadow, write_python_stub_shadow
from glot.testing.baseline import (
    BaselineRecord,
    BaselineStore,
    CommandCapture,
    SubprocessTestRunner,
    captures_match,
    diff_captures,
)


def resolve_paths(config_path: Path) -> tuple[GlotProjectConfig, Path, Path]:
    cfg = load_project_config(config_path)
    if config_path.parent.name == ".glot":
        root = config_path.parent.parent
    else:
        root = config_path.parent
    manifest_path = root / cfg.manifest_path
    return cfg, root, manifest_path


def target_rel_path(source_rel: str, config: GlotProjectConfig) -> Path:
    p = Path(source_rel)
    if config.target_file_suffix:
        p = p.with_suffix(config.target_file_suffix)
    return Path(config.target_root) / p


def run_source_baselines(
    manifest: list[FileManifestEntry],
    config: GlotProjectConfig,
    root: Path,
    runner: SubprocessTestRunner,
    store: BaselineStore,
) -> None:
    source_root = root / config.source_root
    for entry in manifest:
        rel = entry.path.replace("\\", "/")
        cwd = root / config.source_root
        if entry.cwd:
            cwd = source_root / entry.cwd
        cap = runner.run_command(entry.test_command, cwd, entry.env or {})
        cj: dict[str, Any] | None = None
        if entry.baseline_capture_command:
            cj = runner.run_capture_json(entry.baseline_capture_command, cwd, entry.env or {})
        store.put(
            BaselineRecord(
                file_path=rel,
                test_command=list(entry.test_command),
                capture=cap,
                capture_json=cj,
            )
        )


def providers_for(
    consumer: str,
    adj: dict[str, set[str]],
) -> set[str]:
    return set(adj.get(consumer, ()))


def dependency_context(
    consumer: str,
    adj: dict[str, set[str]],
    source_root: Path,
    root: Path,
    config: GlotProjectConfig,
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for p in sorted(providers_for(consumer, adj)):
        sp = source_root / p
        tp = root / target_rel_path(p, config)
        snippet = read_snippet(sp) or read_snippet(tp)
        out.append((p, snippet[:4000]))
    return out


def needs_stub_upstream(
    consumer: str,

    adj: dict[str, set[str]],

    session: MigrationSession,

) -> list[str]:
    blocked_providers: list[str] = []
    for p in providers_for(consumer, adj):
        st = session.file_states.get(p)
        if st and st.status == FileStatus.HUMAN_REVIEW:
            blocked_providers.append(p)
    return blocked_providers


def prepare_python_stub_env(
    root: Path,
    config: GlotProjectConfig,
    session: MigrationSession,
    adj: dict[str, set[str]],
    consumer: str,
    store: BaselineStore,
    manifest_by_path: dict[str, FileManifestEntry],
) -> dict[str, str]:
    """Return env mutations for PYTHONPATH shadow stubs."""
    if not config.stub_upstream_human_review or config.stub_ecosystem != "python":
        return {}
    human_upstream = needs_stub_upstream(consumer, adj, session)
    if not human_upstream:
        return {}
    shadow = root / config.cache_dir / "stub_shadow"
    clear_shadow(shadow)
    env_extra: dict[str, str] = {}
    for prov in human_upstream:
        ent = manifest_by_path.get(prov)
        if not ent:
            continue
        base = store.get(prov, list(ent.test_command))
        cap = base.capture_json if base else None
        write_python_stub_shadow(shadow, prov, cap or {})
    prev = os.environ.get("PYTHONPATH", "")
    env_extra["PYTHONPATH"] = f"{shadow}{os.pathsep}{prev}" if prev else str(shadow)
    return env_extra


def write_migrated_file(path: Path, body: str, dry_run: bool) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def migrate_one_file(
    entry: FileManifestEntry,
    config: GlotProjectConfig,
    root: Path,
    adj: dict[str, set[str]],
    llm: LlmClient,
    session: MigrationSession,
    failure_feedback: str | None = None,
) -> str:
    source_root = root / config.source_root
    rel = entry.path.replace("\\", "/")
    src_path = source_root / rel
    body = read_snippet(src_path, max_bytes=500_000)
    dep_snippets = dependency_context(rel, adj, source_root, root, config)
    sys_m, user_m = build_migration_prompt(config, rel, body, dep_snippets, failure_feedback)
    return llm.complete(sys_m, user_m)


def verify_file(
    entry: FileManifestEntry,
    config: GlotProjectConfig,
    root: Path,
    runner: SubprocessTestRunner,
    store: BaselineStore,
    stub_env: dict[str, str],
) -> tuple[bool, str, CommandCapture]:
    rel = entry.path.replace("\\", "/")
    source_root = root / config.source_root
    cwd = source_root
    if entry.cwd:
        cwd = source_root / entry.cwd
    merged_env = {**(entry.env or {}), **stub_env}
    cap = runner.run_command(entry.test_command, cwd, merged_env)
    base = store.get(rel, list(entry.test_command))
    if base is None:
        return False, "no baseline", cap
    if captures_match(base.capture, cap):
        return True, "", cap
    return False, diff_captures(base.capture, cap), cap


def drain_rework_queue(
    *,
    session: MigrationSession,
    config: GlotProjectConfig,
    root: Path,
    adj: dict[str, set[str]],
    llm: LlmClient,
    runner: SubprocessTestRunner,
    store: BaselineStore,
    manifest_by_path: dict[str, FileManifestEntry],
    console_print: Any,
) -> None:
    while session.rework_queue:
        item = session.rework_queue.pop(0)
        entry = item.manifest_entry or manifest_by_path.get(item.source_path)
        if not entry:
            continue
        item.attempts += 1
        feedback = item.last_failure_diff or ""
        body = migrate_one_file(entry, config, root, adj, llm, session, failure_feedback=feedback)
        out_path = root / item.target_path
        write_migrated_file(out_path, body, config.dry_run)
        stub_env = prepare_python_stub_env(
            root, config, session, adj, item.source_path, store, manifest_by_path
        )
        ok, diff, cap = verify_file(entry, config, root, runner, store, stub_env)
        if ok:
            st = session.file_states[item.source_path]
            st.status = FileStatus.VISITED
            st.migrated_path = item.target_path
            if item.source_path not in session.visited:
                session.visited.append(item.source_path)
            console_print(f"[rework ok] {item.source_path}")
            continue
        item.last_failure_diff = diff
        item.last_capture = cap
        if item.attempts >= config.max_rework_attempts:
            session.file_states[item.source_path].status = FileStatus.HUMAN_REVIEW
            session.file_states[item.source_path].last_note = diff[:2000]
            session.human_review.append(item.source_path)
            console_print(f"[human_review] {item.source_path}")
        else:
            session.rework_queue.append(item)
            console_print(f"[rework retry] {item.source_path} attempt {item.attempts}")


def run_migration(
    config_path: Path,
    env: GlotEnv | None = None,
    console_print: Any = print,
    rerun_baseline: bool = False,
) -> MigrationReport:
    env = env or GlotEnv()
    cfg, root, manifest_path = resolve_paths(config_path)
    manifest = load_manifest(manifest_path)
    if not manifest:
        raise SystemExit(f"Empty or missing manifest: {manifest_path}")

    manifest_by_path = {e.path.replace("\\", "/"): e for e in manifest}
    cache = root / cfg.cache_dir
    store = BaselineStore(cache_dir=cache)
    runner = SubprocessTestRunner()
    if rerun_baseline:
        for f in cache.glob("baseline_*.json"):
            f.unlink(missing_ok=True)
    if rerun_baseline or not any(cache.glob("baseline_*.json")):
        run_source_baselines(manifest, cfg, root, runner, store)
    else:
        missing = False
        for e in manifest:
            rel = e.path.replace("\\", "/")
            if store.get(rel, list(e.test_command)) is None:
                missing = True
                break
        if missing:
            run_source_baselines(manifest, cfg, root, runner, store)

    adj = build_adjacency(manifest, cfg, root / cfg.source_root)
    layers = compute_layers(adj)
    session = session_from_manifest(manifest)
    llm = make_llm(cfg, env)

    for layer in layers:
        console_print(f"\n--- layer: {layer} ---")
        for rel in layer:
            entry = manifest_by_path.get(rel)
            if not entry:
                continue
            st = session.file_states[rel]
            if st.status != FileStatus.PENDING:
                continue
            console_print(f"[migrate] {rel}")
            body = migrate_one_file(entry, cfg, root, adj, llm, session, failure_feedback=None)
            out_rel = target_rel_path(rel, cfg)
            out_path = root / out_rel
            write_migrated_file(out_path, body, cfg.dry_run)
            st.migrated_path = str(out_rel)

            stub_env = prepare_python_stub_env(root, cfg, session, adj, rel, store, manifest_by_path)
            ok, diff, _cap = verify_file(entry, cfg, root, runner, store, stub_env)
            if ok:
                st.status = FileStatus.VISITED
                session.visited.append(rel)
                console_print(f"[ok] {rel}")
            else:
                st.status = FileStatus.REWORK
                session.rework_queue.append(
                    ReworkItem(
                        source_path=rel,
                        target_path=str(out_rel),
                        test_command=list(entry.test_command),
                        attempts=0,
                        last_failure_diff=diff,
                        manifest_entry=entry,
                    )
                )
                console_print(f"[rework queued] {rel}")

        drain_rework_queue(
            session=session,
            config=cfg,
            root=root,
            adj=adj,
            llm=llm,
            runner=runner,
            store=store,
            manifest_by_path=manifest_by_path,
            console_print=console_print,
        )

    for rel, st in session.file_states.items():
        if st.status == FileStatus.PENDING:
            st.status = FileStatus.BLOCKED
            st.last_note = "never reached in layer schedule"
            session.blocked.append(rel)

    report = MigrationReport(
        visited=list(session.visited),
        human_review=list(dict.fromkeys(session.human_review)),
        blocked=list(dict.fromkeys(session.blocked)),
        layers=layers,
    )
    write_reports(root / cfg.cache_dir, report)
    save_path = root / cfg.cache_dir / "session.json"
    save_session(save_path, session)
    return report
