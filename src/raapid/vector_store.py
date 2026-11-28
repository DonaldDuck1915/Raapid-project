"""In-memory vector store: a NumPy matrix of normalised vectors plus chunk metadata.

Persisted as `vectors.npy` + `chunks.json`. Brute-force cosine search is exact and takes
microseconds at this corpus size; FAISS or pgvector only pay off at ~10^5+ vectors.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from raapid.chunking import Chunk


class VectorStore:
    def __init__(self, chunks: list[Chunk], vectors: np.ndarray, embedder_name: str):
        if len(chunks) != vectors.shape[0]:
            raise ValueError("chunks and vectors must have the same length")
        self.chunks = chunks
        self.vectors = vectors.astype(np.float32)
        self.embedder_name = embedder_name
        self._by_id = {c.chunk_id: c for c in chunks}

    def get(self, chunk_id: str) -> Chunk | None:
        return self._by_id.get(chunk_id)

    def __len__(self) -> int:
        return len(self.chunks)

    def search(self, query_vec: np.ndarray, mask: np.ndarray | None = None) -> list[tuple[Chunk, float]]:
        """Return every chunk with its cosine score, best first. `mask` drops filtered chunks."""
        scores = self.vectors @ query_vec.astype(np.float32)
        order = np.argsort(-scores)
        return [
            (self.chunks[i], float(scores[i]))
            for i in order
            if mask is None or mask[i]
        ]

    def save(self, index_dir: Path) -> None:
        index_dir.mkdir(parents=True, exist_ok=True)
        np.save(index_dir / "vectors.npy", self.vectors)
        payload = {
            "embedder": self.embedder_name,
            "chunks": [c.model_dump() for c in self.chunks],
        }
        (index_dir / "chunks.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, index_dir: Path) -> "VectorStore":
        vec_path, meta_path = index_dir / "vectors.npy", index_dir / "chunks.json"
        if not vec_path.exists() or not meta_path.exists():
            raise FileNotFoundError(
                f"No index found in {index_dir}. Run `python -m raapid ingest` first."
            )
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
        chunks = [Chunk(**c) for c in payload["chunks"]]
        return cls(chunks, np.load(vec_path), payload["embedder"])
