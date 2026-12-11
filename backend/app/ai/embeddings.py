"""Local embedding model and small vector files. Runs on the CPU, no API key."""

import hashlib
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np

from app.config import get_settings

_model_lock = Lock()
# The examples are written without end punctuation. A trailing "?" moves the vector a lot:
# "Pune ka mausam kaisa hai?" matched a product question before weather.
_END_PUNCTUATION = re.compile(r"[\s?!.,।]+$")


@lru_cache
def _model():
    from sentence_transformers import SentenceTransformer  # slow import, only when needed

    name = get_settings().embedding_model
    try:
        return SentenceTransformer(name, device="cpu", local_files_only=True)
    except OSError:  # first run: not downloaded yet
        return SentenceTransformer(name, device="cpu")


def encode(texts: list[str]) -> np.ndarray:
    with _model_lock:  # a question during the warm-up waits for it instead of loading the model again
        model = _model()
    return model.encode(texts, normalize_embeddings=True, show_progress_bar=False).astype(np.float32)


def build_index(path: Path, texts: list[str], labels: list[str]) -> None:
    """Write vectors for texts. Vectors of unchanged texts are reused from the old file."""
    model = get_settings().embedding_model
    hashes = [hashlib.sha1(f"{model}|{text}".encode()).hexdigest() for text in texts]
    known: dict[str, np.ndarray] = {}
    if path.exists():
        with np.load(path) as old:
            known = dict(zip(old["hashes"].tolist(), old["vectors"], strict=True))
    missing = [i for i, h in enumerate(hashes) if h not in known]
    if missing:
        fresh = encode([texts[i] for i in missing])
        known.update({hashes[i]: vector for i, vector in zip(missing, fresh, strict=True)})
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp.npz")
    np.savez(
        temporary,
        vectors=np.stack([known[h] for h in hashes]),
        texts=np.array(texts),
        labels=np.array(labels),
        hashes=np.array(hashes),
        model=np.array(model),
    )
    os.replace(temporary, path)  # readers see the old file or the new one, never half of it
    print(f"{path.name}: {len(texts)} examples, {len(missing)} newly encoded")


@dataclass
class Hit:
    text: str
    label: str
    score: float


class VectorIndex:
    """A vector file kept in memory and reloaded when the file changes."""

    def __init__(self, path: Path):
        self.path = path
        self._mtime = 0.0
        self._lock = Lock()

    def _load(self) -> None:
        if not self.path.exists():
            raise RuntimeError(f"{self.path} is missing. Run: make build-vectors")
        mtime = self.path.stat().st_mtime
        with self._lock:
            if mtime == self._mtime:
                return
            with np.load(self.path) as data:
                if str(data["model"]) != get_settings().embedding_model:
                    raise RuntimeError(f"{self.path} was built with {data['model']}. Run: make build-vectors")
                self.vectors = data["vectors"]
                self.texts = data["texts"].tolist()
                self.labels = data["labels"].tolist()
            self._mtime = mtime

    def search(self, query: str) -> list[Hit]:
        """Every entry, best first."""
        self._load()
        scores = self.vectors @ encode([_END_PUNCTUATION.sub("", query) or query])[0]
        return [Hit(self.texts[i], self.labels[i], float(scores[i])) for i in np.argsort(-scores)]
