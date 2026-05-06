from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from glot.config import GlotEnv, load_manifest, load_project_config
from glot.graph.builder import build_adjacency, compute_layers, edges_for_dot
from glot.migrate.engine import resolve_paths, run_migration
from glot.testing.baseline import SubprocessTestRunner

app = typer.Typer(no_args_is_help=True, help="Glot — LLM-guided migration with test baselines.")
console = Console()


@app.command("init")
def init_cmd(target: Path = typer.Argument(Path("."), exists=True, file_okay=False, resolve_path=True)):
    """Scaffold `.glot/manifest.yaml` and `.glot/config.yaml` if missing."""
    gdir = target / ".glot"
    gdir.mkdir(parents=True, exist_ok=True)
    cfg = gdir / "config.yaml"
    man = gdir / "manifest.yaml"
    if not cfg.exists():
        cfg.write_text(
            "source_root: .\n"
            "target_root: migrated\n"
            "target_language: typescript\n"
            "target_file_suffix: .ts\n"
            "manifest_path: .glot/manifest.yaml\n"
            "cache_dir: .glot/cache\n"
            "max_rework_attempts: 3\n"
            "dry_run: false\n"
            "stub_upstream_human_review: true\n"
            "stub_ecosystem: python\n"
            "llm_provider: mock\n"
            "llm_model: gpt-4o-mini\n"
            "extra_edges: []\n"
            "ignore_edges: []\n"
            "graph_extraction:\n"
            "  python: ast\n",
            encoding="utf-8",
        )
        console.print(f"Wrote [green]{cfg}[/green]")
    else:
        console.print(f"Exists: {cfg}")

    if not man.exists():
        man.write_text(
            "files:\n"
            "  - path: example.py\n"
            "    test_command: [python, -c, \"print('ok')\"]\n",
            encoding="utf-8",
        )
        console.print(f"Wrote [green]{man}[/green]")
    else:
        console.print(f"Exists: {man}")


@app.command("doctor")
def doctor(config: Path = typer.Option(Path(".glot/config.yaml"), "--config", "-c", exists=True)):
    """Run first manifest test command to verify environment."""
    cfg, root, mp = resolve_paths(config)
    m = load_manifest(mp)
    if not m:
        raise typer.BadParameter(f"No manifest entries: {mp}")
    e0 = m[0]
    cwd = root / cfg.source_root
    if e0.cwd:
        cwd = (root / cfg.source_root) / e0.cwd
    runner = SubprocessTestRunner()
    c = runner.run_command(e0.test_command, cwd, e0.env or {})
    console.print(f"exit={c.exit_code} duration_ms={c.duration_ms}")
    console.print(c.stdout)
    if c.stderr:
        console.print(c.stderr, style="yellow")


@app.command("graph")
def graph_cmd(
    config: Path = typer.Option(Path(".glot/config.yaml"), "--config", "-c", exists=True),
    dot: bool = typer.Option(False, "--dot", help="Emit Graphviz DOT to stdout"),
    warnings: bool = typer.Option(False, "--warnings", help="Show extractor caveats"),
):
    """Print dependency layers for the manifest file set."""
    cfg, root, mp = resolve_paths(config)
    manifest = load_manifest(mp)
    if not manifest:
        raise typer.BadParameter("manifest empty")
    adj = build_adjacency(manifest, cfg, root / cfg.source_root)
    layers = compute_layers(adj)
    console.print(f"Python import graph: [bold]{cfg.graph_extraction.python.value}[/bold]")
    if dot:
        console.print("digraph deps {")
        for a, b in edges_for_dot(adj):
            console.print(f'  "{a}" -> "{b}";')
        console.print("}")
        raise typer.Exit()

    table = Table("Layer", "Files")
    for i, layer in enumerate(layers):
        table.add_row(str(i), ", ".join(layer))
    console.print(table)

    if warnings:
        console.print(
            "[yellow]Dynamic imports and non-Python edges may need manual `extra_edges` "
            "or `ignore_edges`.[/yellow]"
        )


@app.command("migrate")
def migrate_cmd(
    config: Path = typer.Option(Path(".glot/config.yaml"), "--config", "-c", exists=True),
    rerun_baseline: bool = typer.Option(False, "--rerun-baseline", help="Refresh source baselines"),
    fail_on_human_review: bool = typer.Option(
        True,
        "--fail-on-human-review/--no-fail-on-human-review",
        help="Exit 2 if any file needs human review",
    ),
):
    """Run full migration pipeline."""
    report = run_migration(config, GlotEnv(), console.print, rerun_baseline=rerun_baseline)
    console.print(report.model_dump_json(indent=2))
    if fail_on_human_review and report.human_review:
        raise typer.Exit(code=2)
    if report.blocked:
        raise typer.Exit(code=3)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
