# Contributing to GlowRAG

Thanks for helping. You need Docker with Compose v2,
[`uv`](https://github.com/astral-sh/uv) and [`just`](https://github.com/casey/just).

```bash
uv sync
uvx pre-commit install
docker compose up -d --wait db
just check
```

Tests create and drop their own `glowrag_test` database, so an ingested corpus is safe.

## Changing retrieval or prompts

Opinions about ranking are cheap, so bring numbers. Run `just eval` before and after, and put both
results in the pull request. Tune on the `dev` split only. If a change surfaces reviews nobody has
judged, `glowrag eval retrieval` stops with a `KeyError`: judge them first, as described in
[docs/evaluation.md](docs/evaluation.md).

## Commits

Conventional commits under 72 characters: `<type>(<scope>): <description>`.

## Data

Do not commit dataset text or reviewer identifiers. Tests use the fictional corpus in
`src/glowrag/sample/`.
