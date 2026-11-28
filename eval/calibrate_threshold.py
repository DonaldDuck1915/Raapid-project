"""Print best retrieval scores for in-corpus vs off-topic queries, to pick RELEVANCE_THRESHOLD.

Usage: python eval/calibrate_threshold.py
"""

from __future__ import annotations

import json
from pathlib import Path

from raapid.config import get_settings
from raapid.embeddings import SentenceTransformerEmbedder
from raapid.retrieval import Retriever
from raapid.vector_store import VectorStore

OFF_TOPIC = [
    "What is the capital of France?",
    "What's the weather in Mumbai tomorrow?",
    "Write me a poem about the ocean.",
    "Who won the 2022 football world cup?",
    "How do I bake sourdough bread?",
    "What is the best laptop for gaming?",
]


def main() -> None:
    s = get_settings()
    queries = json.loads((Path(__file__).with_name("queries.json")).read_text(encoding="utf-8"))
    store = VectorStore.load(s.resolve(s.index_dir))
    r = Retriever(store, SentenceTransformerEmbedder(s.embedding_model), top_k=5, threshold=0.0)
    print(f"{'kind':<10} {'best':>6}  query")
    for q in queries:
        res = r.retrieve(q["question"])
        print(f"{q['expected_status'][0]:<10} {res.best_score:>6.3f}  {q['question'][:70]}")
    for q in OFF_TOPIC:
        res = r.retrieve(q)
        print(f"{'offtopic':<10} {res.best_score:>6.3f}  {q}")


if __name__ == "__main__":
    main()
