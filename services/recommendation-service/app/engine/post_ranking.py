from collections.abc import Callable, Sequence
import re

import numpy as np

from app.config import Settings
from app.schemas import MovieSummary

_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an|el|la|los|las)\s+", re.IGNORECASE)
_SUBTITLE_SPLIT_RE = re.compile(
    r"\s*(?::|–|—|\s-\s|\bpart\b|\bvol\.?\b|\bchapter\b|\bepisode\b)",
    re.IGNORECASE,
)
_TRAILING_SEQUEL_RE = re.compile(
    r"\s+(?:[2-9]|1[0-9]|ii|iii|iv|v|vi|vii|viii|ix|x)$",
    re.IGNORECASE,
)
_NON_ALNUM_SPACES_RE = re.compile(r"[^a-z0-9]+")


def normalize_director_key(movie: MovieSummary) -> str:
    """Devuelve una clave normalizada del director principal (o '' si no tiene)."""
    if not movie.directors:
        return ""
    primary = movie.directors[0].strip().lower()
    return _NON_ALNUM_SPACES_RE.sub(" ", primary).strip()


def extract_franchise_key(title: str) -> str:
    """
    Extrae una clave normalizada de franquicia/saga a partir del título para evitar
    saturar un riel con secuelas directas ('Toy Story 2', 'The Godfather: Part II', etc.).
    """
    cleaned = title.strip()
    if not cleaned:
        return ""

    no_article = _LEADING_ARTICLE_RE.sub("", cleaned).strip()
    base_part = _SUBTITLE_SPLIT_RE.split(no_article, maxsplit=1)[0].strip()
    had_subtitle = len(base_part) < len(no_article)

    stripped_sequel = _TRAILING_SEQUEL_RE.sub("", base_part).strip()
    had_sequel_num = len(stripped_sequel) < len(base_part)

    normalized = _NON_ALNUM_SPACES_RE.sub(" ", stripped_sequel.lower()).strip()
    if not normalized:
        return ""

    if (had_subtitle or had_sequel_num) and len(normalized) >= 3:
        return normalized

    words = normalized.split()
    if len(words) >= 3 and len(" ".join(words[:2])) >= 6:
        return " ".join(words[:2])
    return normalized


def build_mmr_diversity_post_ranker(
    movies: Sequence[MovieSummary],
    v_lsa: np.ndarray,
    settings: Settings,
) -> Callable[[np.ndarray, np.ndarray, int], list[int]]:
    """
    Construye una función post-ranking rápida que aplica selección greedy con:
    1. Maximal Marginal Relevance (MMR) liviano sobre vectores LSA.
    2. Topes suaves por director principal (`max_per_director`) y por saga (`max_per_franchise`),
       relajándolos solo si no alcanzan candidatos elegibles para completar `k`.
    """
    director_keys = [normalize_director_key(m) for m in movies]
    franchise_keys = [extract_franchise_key(m.title) for m in movies]

    lam = float(settings.mmr_lambda)
    max_dir = int(settings.max_per_director)
    max_fran = int(settings.max_per_franchise)

    def select_top_k(
        candidate_indices: np.ndarray,
        candidate_scores: np.ndarray,
        k: int,
    ) -> list[int]:
        m_count = int(candidate_indices.size)
        if m_count == 0 or k <= 0:
            return []
        target_k = min(k, m_count)
        if m_count == 1:
            return [int(candidate_indices[0])]

        s_min = float(np.min(candidate_scores))
        s_max = float(np.max(candidate_scores))
        if s_max - s_min > 1e-8:
            rel = ((candidate_scores - s_min) / (s_max - s_min)).astype(np.float32)
        else:
            rel = np.ones(m_count, dtype=np.float32)

        cand_vecs = v_lsa[candidate_indices]
        cand_sim = np.maximum(0.0, cand_vecs @ cand_vecs.T)

        max_sim_to_selected = np.zeros(m_count, dtype=np.float32)
        selected_mask = np.zeros(m_count, dtype=bool)
        dir_counts: dict[str, int] = {}
        fran_counts: dict[str, int] = {}
        chosen: list[int] = []

        cand_dirs = [director_keys[int(idx)] for idx in candidate_indices]
        cand_frans = [franchise_keys[int(idx)] for idx in candidate_indices]

        for _ in range(target_k):
            mmr_scores = lam * rel - (1.0 - lam) * max_sim_to_selected
            mmr_scores[selected_mask] = -np.inf

            cap_eligible = np.ones(m_count, dtype=bool)
            cap_eligible[selected_mask] = False
            for pos in range(m_count):
                if selected_mask[pos]:
                    continue
                d_key = cand_dirs[pos]
                if d_key and dir_counts.get(d_key, 0) >= max_dir:
                    cap_eligible[pos] = False
                    continue
                f_key = cand_frans[pos]
                if f_key and fran_counts.get(f_key, 0) >= max_fran:
                    cap_eligible[pos] = False

            if np.any(cap_eligible):
                masked_scores = np.where(cap_eligible, mmr_scores, -np.inf)
                best_pos = int(np.argmax(masked_scores))
            else:
                best_pos = int(np.argmax(mmr_scores))

            if not np.isfinite(mmr_scores[best_pos]):
                break

            selected_mask[best_pos] = True
            chosen.append(int(candidate_indices[best_pos]))

            d_key = cand_dirs[best_pos]
            if d_key:
                dir_counts[d_key] = dir_counts.get(d_key, 0) + 1
            f_key = cand_frans[best_pos]
            if f_key:
                fran_counts[f_key] = fran_counts.get(f_key, 0) + 1

            np.maximum(max_sim_to_selected, cand_sim[best_pos], out=max_sim_to_selected)

        return chosen

    return select_top_k
