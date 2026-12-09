import json
import logging
from dataclasses import dataclass
from hashlib import sha256
from math import hypot
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import perf_counter

from .data import help_content


logger = logging.getLogger("uvicorn.error")
CACHE_VERSION = 1
EMBEDDING_BATCH_SIZE = 128


@dataclass(frozen=True)
class Chunk:
    source_id: str
    title: str
    category: str
    text: str


def make_chunks(records, size=160, overlap=32):
    for record in records:
        words = record["content"].split()
        for start in range(0, len(words), size - overlap):
            yield Chunk(record["id"], record["title"], record["category"],
                        " ".join(words[start:start + size]))
            if start + size >= len(words):
                break


class VectorStoreService:
    def __init__(self, client, model, cache_path: Path | None = None):
        self.client = client
        self.model = model
        self.cache_path = cache_path
        self.index = None
        self.lock = Lock()

    def embed(self, texts):
        result = self.client.embeddings.create(model=self.model, input=texts)
        vectors = []
        for item in sorted(result.data, key=lambda item: item.index):
            magnitude = hypot(*item.embedding)
            vectors.append([value / magnitude for value in item.embedding])
        return vectors

    def _read_cache(self):
        if self.cache_path is None:
            return {}
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            logger.warning("Could not read the prebuilt help index")
            return {}
        if (
            isinstance(payload, dict)
            and payload.get("version") == CACHE_VERSION
            and payload.get("model") == self.model
            and isinstance(payload.get("vectors"), dict)
        ):
            return payload["vectors"]
        return {}

    def _build_index(self, cache):
        chunks = list(make_chunks(help_content))
        texts = [f"{chunk.title} ({chunk.category})\n{chunk.text}" for chunk in chunks]
        keys = [sha256(text.encode("utf-8")).hexdigest() for text in texts]
        missing = {
            key: text for key, text in zip(keys, texts, strict=True) if key not in cache
        }
        entries = list(missing.items())
        for start in range(0, len(entries), EMBEDDING_BATCH_SIZE):
            batch = entries[start:start + EMBEDDING_BATCH_SIZE]
            vectors = self.embed([text for _, text in batch])
            for (key, _), vector in zip(batch, vectors, strict=True):
                cache[key] = vector
        current_vectors = {key: cache[key] for key in keys if key in cache}
        index = [
            (chunk, current_vectors[key])
            for chunk, key in zip(chunks, keys, strict=True)
            if key in current_vectors
        ]
        return index, current_vectors, len(missing)

    def build_disk_index(self):
        if self.cache_path is None:
            raise ValueError("Set a cache path before building a disk index.")
        with self.lock:
            index, vectors, embedded = self._build_index(self._read_cache())
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.cache_path.parent, delete=False
            ) as output:
                temporary = Path(output.name)
            try:
                temporary.write_text(
                    json.dumps({"version": CACHE_VERSION, "model": self.model, "vectors": vectors}),
                    encoding="utf-8",
                )
                temporary.replace(self.cache_path)
            finally:
                temporary.unlink(missing_ok=True)
            self.index = index
            return len(index), embedded

    def load_help_content(self):
        with self.lock:
            if self.index is None:
                start = perf_counter()
                self.index, _, embedded = self._build_index(self._read_cache())
                logger.info(
                    "Help index ready: %d chunks, %d embedded in %.1f ms",
                    len(self.index), embedded, (perf_counter() - start) * 1000,
                )

    def search(self, query, top_k=3):
        self.load_help_content()
        if not self.index:
            return []
        start = perf_counter()
        vector = self.embed([query])[0]
        embedded_at = perf_counter()
        ranked = sorted(
            ((sum(a * b for a, b in zip(vector, embedding, strict=True)), chunk)
             for chunk, embedding in self.index),
            key=lambda match: match[0],
            reverse=True,
        )
        logger.info(
            "Help search: question embedding %.1f ms, ranking %.1f ms",
            (embedded_at - start) * 1000, (perf_counter() - embedded_at) * 1000,
        )
        return [(score, chunk) for score, chunk in ranked[:top_k] if score >= 0.25]
