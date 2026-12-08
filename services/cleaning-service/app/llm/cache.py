"""Caché en memoria de inferencias por comentario normalizado (D6).

En el dataset semilla, ~2.100 reseñas sin rating comparten ~840 textos únicos:
cada texto se le pregunta al modelo una sola vez por corrida.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ReviewDecision:
    action: str  # "infer_rating" | "remove_review"
    rating: int | None
    confidence: float | None
    justification: str


def normalize_comment(comment: str) -> str:
    return re.sub(r"\s+", " ", comment.strip()).lower()


class InferenceCache:
    def __init__(self) -> None:
        self._entries: dict[str, ReviewDecision] = {}

    def get(self, comment: str) -> ReviewDecision | None:
        return self._entries.get(normalize_comment(comment))

    def put(self, comment: str, decision: ReviewDecision) -> None:
        self._entries[normalize_comment(comment)] = decision

    def __len__(self) -> int:
        return len(self._entries)
