set shell := ["bash", "-euc"]

default:
    @just --list

# Build and start the database and the app on http://localhost:8000
up:
    docker compose up -d --build --wait

# Stop everything. Data stays in Docker volumes.
down:
    docker compose down

# Load the small fictional corpus (seconds)
sample:
    docker compose exec app glowrag ingest --sample

# Download and index the real reviews (540 MB, then several minutes of CPU)
ingest:
    docker compose exec app glowrag ingest

# Run the app from source, against the Compose database
dev:
    docker compose up -d --wait db
    uv run glowrag serve

# Lint, types and tests: the same gate as CI
check:
    uv run ruff check .
    uv run ruff format --check .
    uv run basedpyright
    uv run pytest -q

# Retrieval and abstention metrics on the real corpus
eval:
    uv run glowrag eval retrieval
    uv run glowrag eval answers
