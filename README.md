<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img alt="GlowRAG" src="docs/assets/logo-light.svg" width="460">
  </picture>
</p>

<p align="center">
  <b>Ask for makeup in plain English. Get picks backed by real reviews, quoted word for word.</b><br>
  Hybrid search, verified quotes and honest "I don't know". Runs locally, no API key needed.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-be185d"></a>
  <a href="https://github.com/xxs4lly/GlowRAG/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/xxs4lly/GlowRAG/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776ab">
  <img alt="FastAPI" src="https://img.shields.io/badge/api-FastAPI-009688">
  <img alt="PostgreSQL and pgvector" src="https://img.shields.io/badge/search-PostgreSQL%20%2B%20pgvector-4169e1">
  <img alt="LLM: any OpenAI-compatible server" src="https://img.shields.io/badge/LLM-Ollama%20%7C%20OpenAI--compatible-f59e0b">
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#results">Results</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="docs/evaluation.md">Evaluation</a>
</p>

<p align="center">
  <img alt="GlowRAG tour: a question, picks with quoted reviews, the reviews behind them, and an off-topic question being declined" src="docs/assets/ui-tour.gif" width="100%">
</p>

## Why

Makeup reviews answer the questions product pages avoid: does it crease, does it
survive crying, does it work on oily skin? But nobody reads 21,000 of them, and
a chatbot that read them will happily **make up the rest**.

GlowRAG does not let the model write the justification. The LLM chooses products
and points at passages. Code then checks that each passage really exists in the
review it names. What does not check out never reaches the screen.

## How it works

| Step | What happens | Why |
| --- | --- | --- |
| **1. Constraints** | "foundation under $20" becomes `category` and `max_price` filters | a budget is a rule, not a similarity score |
| **2. Hybrid search** | vector and full-text rankings, merged with reciprocal rank fusion | vectors catch meaning, words catch exact terms |
| **3. Diversity** | at most two reviews per product | one bestseller cannot fill the evidence |
| **4. Abstention** | weak matches stop here, before the LLM | the cheapest wrong answer is the one never generated |
| **5. Selection** | the LLM returns products and quotes as JSON | no free text, nothing to embellish |
| **6. Verification** | quotes must appear in the cited review, and belong to one product | invented evidence is dropped |

Without an LLM, step 5 falls back to picking the closest sentence from positive
reviews, so the whole app also works offline on a laptop.

## Results

Measured on 50 test questions that were written before the system first ran on the real data.

**Retrieval**, on the 39 questions with at least one highly relevant review:

| System | Precision@5 | Recall@5 | Recall@10 | MRR | nDCG@10 |
| --- | --- | --- | --- | --- | --- |
| Full-text only | 0.200 | 0.174 | 0.280 | 0.357 | 0.424 |
| Vectors only | 0.344 | 0.261 | 0.452 | 0.634 | 0.604 |
| Hybrid | 0.385 | 0.338 | 0.561 | **0.694** | 0.614 |
| **Hybrid + filters** | **0.415** | **0.355** | **0.628** | 0.691 | **0.679** |

**Answers**, with `qwen2.5:7b` on an RTX 3060, about 3 seconds each:

| Check | Result |
| --- | --- |
| Answers when it should | 39 of 40 |
| Declines when it should | 9 of 10 |
| Picks whose quotes prove the need in the question | 57 of 71 |

An earlier version let the model explain its picks in its own words. Only **36 of
89** explanations were fully supported by the reviews they cited, and one even
offered a "very fair" foundation for deep skin. Asking more firmly in the prompt
was not the fix. Removing the model's prose was.

Relevance and support were graded by an LLM, not by people. Read
[docs/evaluation.md](docs/evaluation.md) for the method and its limits.

## Screenshots

<table>
  <tr>
    <td width="50%"><img alt="Answer with three picks" src="docs/assets/screenshots/answer.png"><p align="center"><sub><b>Answer</b>: picks, prices and quoted reviews</sub></p></td>
    <td width="50%"><img alt="Reviews consulted" src="docs/assets/screenshots/evidence.png"><p align="center"><sub><b>Evidence</b>: every review consulted, good or bad</sub></p></td>
  </tr>
  <tr>
    <td><img alt="Dark theme with a budget" src="docs/assets/screenshots/dark.png"><p align="center"><sub><b>Constraints</b>: budget and category read from the question</sub></p></td>
    <td><img alt="Declined question" src="docs/assets/screenshots/no-evidence.png"><p align="center"><sub><b>Abstention</b>: no evidence, no answer</sub></p></td>
  </tr>
</table>

## Quickstart

Requirements: Docker with Compose v2 and [`just`](https://github.com/casey/just).

```bash
git clone https://github.com/xxs4lly/GlowRAG.git && cd GlowRAG
just up        # postgres and the app
just sample    # a tiny fictional corpus, ready in seconds
```

Open http://localhost:8000. For the real reviews, run `just ingest`: it downloads
540 MB, then takes around 8 minutes to index on a 12-thread CPU.

### Add a local LLM

Install [Ollama](https://ollama.com) and [`uv`](https://github.com/astral-sh/uv), then
run the app from source:

```bash
ollama pull qwen2.5:7b
cp .env.example .env     # set GLOWRAG_LLM_BASE_URL=http://localhost:11434/v1
docker compose stop app
just dev
```

Any OpenAI-compatible server that supports JSON schema output works too. With a
hosted one, your question and the retrieved reviews are sent to that provider.

### Command line and API

```bash
uv run glowrag ask "Waterproof mascara that survives crying"

curl localhost:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"question": "Matte foundation", "filters": {"max_price": 20, "skin_type": "oily"}}'
```

Interactive API docs live at http://localhost:8000/docs.

## Architecture

```
  Amazon Reviews 2023            question
          |                         |
   +------+-------+          +------+-------+      +------------------+
   | ingest       |          | FastAPI      | ---> | LLM (optional)   |
   | clean, embed |          | filter, fuse | <--- | picks and quotes |
   +------+-------+          | verify       |      +------------------+
          |                  +------+-------+
          |    +------------+       |
          +--> | PostgreSQL | <-----+
               | + pgvector |
               +------------+
```

| Path | What |
| --- | --- |
| `src/glowrag/ingest.py` | download with pinned hashes, clean, embed, load |
| `src/glowrag/catalog.py` | category, skin type and budget rules |
| `src/glowrag/search.py` | hybrid retrieval in SQL |
| `src/glowrag/generate.py` | LLM contract and quote verification |
| `src/glowrag/evaluation.py` | metrics and evaluation runs |
| `src/glowrag/web/` | the UI: plain HTML, CSS and JavaScript, no build step |
| `evals/` | questions, relevance judgments and results |

Vector search is an exact scan on purpose. At this size it takes tens of
milliseconds and misses nothing; an approximate index would only add error.

## Limitations

- **English and US dollars only.** Other currencies are rejected, not converted.
- **Prices are a 2023 snapshot**, and most products have none. Those are left out
  whenever you set a budget.
- **Categories come from product titles**, so the odd brush still slips in.
- **A real quote can still be a weak reason.** About one pick in five does not
  prove the exact need. That is why every review is one click away.
- **Reviews are opinions**, not medical or allergy advice.

## Data

Reviews come from [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/)
(McAuley Lab, UC San Diego), the *All Beauty* subset: 21,467 reviews of 2,174
makeup products after cleaning. The dataset does not state a license, so it is
downloaded at setup and not redistributed here. Reviewer ids are never stored.

> Hou et al., *Bridging Language and Items for Retrieval and Recommendation*, 2024.
> [arXiv:2403.03952](https://arxiv.org/abs/2403.03952)

## Development

```bash
uv sync
docker compose up -d --wait db
just check     # ruff, basedpyright and pytest, the same gate as CI
just eval      # metrics on the real corpus
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[CHANGELOG.md](CHANGELOG.md).

## License

Apache License 2.0. See [LICENSE](LICENSE). It covers the code, not the reviews.
