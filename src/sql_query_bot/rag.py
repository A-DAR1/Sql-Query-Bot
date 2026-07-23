from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from .config import AppConfig


TOKEN_RE = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class ContextChunk:
    source: str
    text: str
    vector: tuple[float, ...]


def _vectorize(text: str, dimensions: int = 256) -> tuple[float, ...]:
    vector = [0.0] * dimensions
    for token in TOKEN_RE.findall(text.lower()):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[bucket] += sign
    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return tuple(value / length for value in vector)


def _split_text(text: str, max_words: int = 220) -> list[str]:
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n", text) if item.strip()]
    chunks: list[str] = []
    current: list[str] = []
    count = 0
    for paragraph in paragraphs:
        words = paragraph.split()
        if current and count + len(words) > max_words:
            chunks.append("\n\n".join(current))
            current, count = [], 0
        current.append(paragraph)
        count += len(words)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


class LocalRagRetriever:
    def __init__(self, chunks: list[ContextChunk], enabled: bool = True):
        self.chunks = chunks
        self.enabled = enabled

    @classmethod
    def from_config(cls, config: AppConfig) -> "LocalRagRetriever":
        if not config.rag_enabled:
            return cls([], enabled=False)

        chunks: list[ContextChunk] = []
        for path in config.rag_context_paths:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            if path.suffix.lower() == ".json":
                try:
                    text = json.dumps(json.loads(text), indent=2, sort_keys=True)
                except json.JSONDecodeError:
                    pass
            for part in _split_text(text):
                chunks.append(ContextChunk(str(path), part, _vectorize(part)))
        return cls(chunks)

    def retrieve(self, question: str, top_k: int = 4) -> list[dict[str, str | float]]:
        if not self.enabled or not self.chunks:
            return []
        query = _vectorize(question)
        ranked = sorted(
            (
                (sum(left * right for left, right in zip(query, chunk.vector)), chunk)
                for chunk in self.chunks
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        return [
            {"source": item.source, "text": item.text, "score": round(score, 4)}
            for score, item in ranked[: max(1, top_k)]
        ]
