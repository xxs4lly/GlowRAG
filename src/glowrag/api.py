import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from importlib.resources import files
from typing import Annotated, get_args

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from psycopg import errors
from pydantic import BaseModel, Field

from glowrag.config import get_settings
from glowrag.db import open_pool
from glowrag.embeddings import Embedder
from glowrag.generate import GenerationError, make_generator
from glowrag.models import Answer, Category, Filters, SkinType
from glowrag.service import GlowRAG

log = logging.getLogger(__name__)

_FOREIGN_MONEY = re.compile(r"R\$|[€£¥]|\b(reais|euros?|pounds)\b", re.IGNORECASE)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    filters: Filters = Filters()


class Options(BaseModel):
    categories: list[str]
    skin_types: list[str]
    products: int
    reviews: int


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    pool = open_pool(settings.database_url)
    app.state.pool = pool
    app.state.rag = GlowRAG(
        pool, Embedder(settings.cache_dir), make_generator(settings), settings.min_similarity
    )
    yield
    pool.close()


app = FastAPI(title="GlowRAG", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    # The interactive API docs load their assets from a CDN.
    if request.url.path != "/docs":
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    return response


@app.exception_handler(errors.UndefinedTable)
def corpus_missing(_request: Request, _error: Exception) -> Response:
    return Response(
        '{"detail":"The corpus is not loaded yet. Run `glowrag ingest`."}',
        status_code=503,
        media_type="application/json",
    )


def get_rag(request: Request) -> GlowRAG:
    return request.app.state.rag


@app.post("/api/ask")
def ask(body: AskRequest, rag: Annotated[GlowRAG, Depends(get_rag)]) -> Answer:
    if _FOREIGN_MONEY.search(body.question):
        raise HTTPException(422, "Prices in this dataset are in US dollars. Use $ for budgets.")
    try:
        return rag.ask(body.question, body.filters)
    except GenerationError as error:
        log.warning("generation failed: %s", error)
        raise HTTPException(502, "The language model is unavailable. Try again shortly.") from error


@app.get("/api/options")
def options(request: Request) -> Options:
    with request.app.state.pool.connection() as conn:
        products = conn.execute("SELECT count(*) FROM products").fetchone()[0]
        reviews = conn.execute("SELECT count(*) FROM reviews").fetchone()[0]
    return Options(
        categories=list(get_args(Category)),
        skin_types=list(get_args(SkinType)),
        products=products,
        reviews=reviews,
    )


@app.get("/api/health")
def health(request: Request) -> dict[str, str]:
    with request.app.state.pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=str(files("glowrag").joinpath("web")), html=True))
