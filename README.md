# Glot

LLM-guided codebase migration with per-file test baselines, a hybrid dependency graph (Python `import` extraction plus manual edges), layer-wise scheduling (migrate dependency leaves first), a rework queue drained between layers, and optional Python stubs when upstream files land in **human review** (uses `baseline_capture_command` JSON when provided).

## Install

```bash
cd /path/to/Glot
pip install -e ".[dev]"
# Or enable tree-sitter parsing only:
# pip install -e ".[tree-sitter]"
```

## Dependency graph extraction

Configure how Glot discovers Python `import` edges under `graph_extraction` in `.glot/config.yaml`:

```yaml
graph_extraction:
  python: ast          # default: stdlib ast
  # python: tree_sitter  # requires pip install glot[tree-sitter]
```

Other languages can get their own keys here in future releases; manual `extra_edges` / `ignore_edges` always apply on top.

- `glot init` — create `.glot/config.yaml` and `.glot/manifest.yaml` stubs.
- `glot doctor --config .glot/config.yaml` — run the first manifest test command.
- `glot graph --config .glot/config.yaml` — print layers; add `--dot` for Graphviz.
- `glot migrate --config .glot/config.yaml` — full pipeline. Exits `2` if any file needs human review (override with `--no-fail-on-human-review`), `3` if blocked files remain.

Environment: set `GLOT_OPENAI_API_KEY` and `llm_provider: openai` in config for real migrations (`pip install -e ".[openai]"`).

## Manifest

Each file entry supports `path`, `test_command` (argv list), optional `cwd`, `env`, and optional `baseline_capture_command` that must print JSON to stdout (used for Python stub exports when an upstream is in human review).

## Hybrid graph

Configure `extra_edges` / `ignore_edges` as `{consumer, provider}` pairs where the consumer file depends on the provider file (repository-relative paths).
