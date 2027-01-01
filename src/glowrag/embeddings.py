from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

MODEL = "BAAI/bge-small-en-v1.5"


class Embedder:
    """Local CPU embeddings. The schema's vector(384) column is tied to this model."""

    def __init__(self, cache_dir: Path) -> None:
        self._model = TextEmbedding(MODEL, cache_dir=str(cache_dir / "models"))

    def documents(self, texts: Iterable[str]) -> Iterator[np.ndarray]:
        return iter(self._model.embed(texts, batch_size=64))

    def query(self, text: str) -> np.ndarray:
        return next(iter(self._model.query_embed(text)))
