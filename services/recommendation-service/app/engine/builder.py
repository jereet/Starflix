from collections.abc import Callable, Sequence
from datetime import datetime, timezone
import re

import numpy as np
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from app.config import Settings
from app.engine.index import CatalogMovieInput, RecommendationIndex, ReviewInput
from app.schemas import MovieSummary

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_VALID_USER_RE = re.compile(r"^usr_(?:000[1-9]|00[1-9]\d|0[1-9]\d{2}|1\d{3}|2000)$")

PostRankFn = Callable[[np.ndarray, np.ndarray, int], list[int]]


def _slug_token(prefix: str, raw: str) -> str:
    slug = _NON_ALNUM_RE.sub("_", raw.strip().lower()).strip("_")
    return f"{prefix}_{slug}" if slug else ""


def build_metadata_soup(item: CatalogMovieInput) -> str:
    """Construye el documento ponderado (Metadata Soup) de una película."""
    m = item.summary
    tokens: list[str] = []

    for genre in m.genres:
        tok = _slug_token("genre", genre)
        if tok:
            tokens.extend([tok] * 3)

    for director in m.directors[:3]:
        tok = _slug_token("dir", director)
        if tok:
            tokens.extend([tok] * 3)

    for actor in m.cast[:5]:
        tok = _slug_token("cast", actor)
        if tok:
            tokens.extend([tok] * 2)

    for writer in item.writers[:3]:
        tok = _slug_token("writer", writer)
        if tok:
            tokens.append(tok)

    if m.year is not None and 1880 <= m.year <= 2035:
        decade = (m.year // 10) * 10
        tokens.extend([f"decade_{decade}s"] * 2)

    text_parts: list[str] = [" ".join(tokens), m.title]
    if m.plot:
        text_parts.append(m.plot)
    if m.fullplot and m.fullplot != m.plot:
        text_parts.append(m.fullplot)

    return " ".join(part for part in text_parts if part).strip()


def _minmax_normalize(values: np.ndarray) -> np.ndarray:
    if values.size == 0:
        return values.astype(np.float32)
    vmin = float(np.min(values))
    vmax = float(np.max(values))
    if vmax - vmin <= 1e-8:
        return np.full(values.shape, 0.5, dtype=np.float32)
    return ((values - vmin) / (vmax - vmin)).astype(np.float32)


def compute_bayesian_baseline(
    movies: Sequence[MovieSummary],
    internal_counts: np.ndarray,
    internal_sums: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Calcula el Rating Ponderado Bayesiano (escala 1..5) combinando reseñas internas
    de Starflix y ratings externos curados de IMDb, más su versión normalizada [0, 1].
    """
    n_movies = len(movies)
    if n_movies == 0:
        empty = np.zeros(0, dtype=np.float32)
        return empty, empty

    v_int = internal_counts.astype(np.float64)
    total_int_votes = float(np.sum(v_int))
    c_int = float(np.sum(internal_sums) / total_int_votes) if total_int_votes > 0 else 3.5

    pos_int = v_int[v_int > 0]
    m_int = max(5.0, float(np.percentile(pos_int, 75))) if pos_int.size > 0 else 5.0

    r_int = np.where(v_int > 0, internal_sums / np.maximum(v_int, 1.0), c_int)
    wr_int = (v_int / (v_int + m_int)) * r_int + (m_int / (v_int + m_int)) * c_int

    has_imdb = np.zeros(n_movies, dtype=bool)
    r_imdb = np.zeros(n_movies, dtype=np.float64)
    v_imdb = np.zeros(n_movies, dtype=np.float64)

    for idx, movie in enumerate(movies):
        if movie.imdb and movie.imdb.rating is not None and 0.0 < movie.imdb.rating <= 10.0:
            has_imdb[idx] = True
            clipped_imdb = min(10.0, max(1.0, float(movie.imdb.rating)))
            r_imdb[idx] = 1.0 + 4.0 * ((clipped_imdb - 1.0) / 9.0)
            v_imdb[idx] = float(max(0, movie.imdb.votes or 0))

    if np.any(has_imdb):
        c_imdb = float(np.mean(r_imdb[has_imdb]))
        pos_imdb_votes = v_imdb[has_imdb & (v_imdb > 0)]
        m_imdb = (
            max(500.0, float(np.percentile(pos_imdb_votes, 75)))
            if pos_imdb_votes.size > 0
            else 500.0
        )
        effective_r_imdb = np.where(has_imdb, r_imdb, c_imdb)
        effective_v_imdb = np.where(has_imdb, v_imdb, 0.0)
        wr_imdb = (
            (effective_v_imdb / (effective_v_imdb + m_imdb)) * effective_r_imdb
            + (m_imdb / (effective_v_imdb + m_imdb)) * c_imdb
        )
        wr = 0.55 * wr_int + 0.45 * wr_imdb
    else:
        wr = wr_int

    wr_f32 = wr.astype(np.float32)
    return wr_f32, _minmax_normalize(wr_f32)


def build_content_lsa_matrix(
    catalog: Sequence[CatalogMovieInput],
    max_features: int,
    lsa_components: int,
) -> tuple[np.ndarray, TfidfVectorizer | None, TruncatedSVD | None]:
    """Construye la matriz densa normalizada L2 de contenido (N, D_lsa)."""
    n_movies = len(catalog)
    if n_movies == 0:
        return np.zeros((0, 1), dtype=np.float32), None, None

    docs = [build_metadata_soup(item) for item in catalog]
    if not any(docs):
        return np.zeros((n_movies, 1), dtype=np.float32), None, None

    vectorizer = TfidfVectorizer(
        max_features=max_features,
        ngram_range=(1, 2),
        sublinear_tf=True,
        stop_words="english",
        token_pattern=r"(?u)\b[a-zA-Z0-9_]{2,}\b",
        dtype=np.float32,
    )
    try:
        tfidf_matrix = vectorizer.fit_transform(docs)
    except ValueError:
        return np.zeros((n_movies, 1), dtype=np.float32), None, None

    max_rank = min(tfidf_matrix.shape[0] - 1, tfidf_matrix.shape[1] - 1)
    n_comp = min(lsa_components, max_rank)

    if n_comp >= 2:
        svd = TruncatedSVD(n_components=n_comp, random_state=42)
        reduced = svd.fit_transform(tfidf_matrix).astype(np.float32, copy=False)
        normed = normalize(reduced, norm="l2", axis=1, copy=False)
        return np.asarray(normed, dtype=np.float32), vectorizer, svd

    dense = tfidf_matrix.toarray().astype(np.float32, copy=False)
    normed = normalize(dense, norm="l2", axis=1, copy=False)
    return np.asarray(normed, dtype=np.float32), vectorizer, None


def _default_top_k_selector(
    candidate_indices: np.ndarray, candidate_scores: np.ndarray, k: int
) -> list[int]:
    order = np.argsort(-candidate_scores, kind="stable")
    return [int(candidate_indices[i]) for i in order[:k]]


def _top_candidates(scores: np.ndarray, pool_size: int) -> tuple[np.ndarray, np.ndarray]:
    valid_mask = np.isfinite(scores)
    valid_indices = np.flatnonzero(valid_mask)
    if valid_indices.size == 0:
        return np.empty(0, dtype=np.int32), np.empty(0, dtype=np.float32)

    valid_scores = scores[valid_indices]
    take = min(pool_size, valid_indices.size)
    if valid_indices.size > take:
        part = np.argpartition(-valid_scores, take - 1)[:take]
        sub_idx = valid_indices[part]
        sub_scores = valid_scores[part]
    else:
        sub_idx = valid_indices
        sub_scores = valid_scores

    order = np.argsort(-sub_scores, kind="stable")
    return sub_idx[order].astype(np.int32), sub_scores[order].astype(np.float32)


def build_recommendation_index(
    catalog_inputs: Sequence[CatalogMovieInput],
    review_inputs: Sequence[ReviewInput],
    settings: Settings | None = None,
    *,
    version: str | None = None,
    data_version: str = "v1",
    indexed_at: str | None = None,
    post_ranker_factory: Callable[[Sequence[MovieSummary], np.ndarray, Settings], PostRankFn]
    | None = None,
) -> RecommendationIndex:
    """
    Entrena y precalcula en CPU todas las estructuras del motor híbrido:
    - Baseline Bayesiano (Starflix + IMDb)
    - Contenido TF-IDF sobre Metadata Soup + LSA (enriquecido con comments positivos del usuario)
    - Filtrado Colaborativo Biased SVD sobre matriz dispersa de residuos
    - Item-Item Shrunk Cosine KNN para co-calificación directa en películas similares
    """
    cfg = settings or Settings()
    now_iso = indexed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    idx_version = version or f"rec-{data_version}-{int(datetime.now(timezone.utc).timestamp())}"

    # 1. Deduplicar catálogo preservando orden
    dedup_catalog: list[CatalogMovieInput] = []
    movie_id_to_idx: dict[str, int] = {}
    for entry in catalog_inputs:
        mid = entry.summary.id.strip().lower()
        if not mid or mid in movie_id_to_idx:
            continue
        normalized_summary = (
            entry.summary
            if entry.summary.id == mid
            else entry.summary.model_copy(update={"id": mid})
        )
        movie_id_to_idx[mid] = len(dedup_catalog)
        dedup_catalog.append(CatalogMovieInput(summary=normalized_summary, writers=entry.writers))

    movies_tuple = tuple(item.summary for item in dedup_catalog)
    n_movies = len(movies_tuple)

    if n_movies == 0:
        return RecommendationIndex(
            version=idx_version,
            data_version=data_version,
            indexed_at=now_iso,
            movies=(),
            movie_id_to_idx={},
            user_ids=(),
            user_id_to_idx={},
            user_review_counts=np.zeros(0, dtype=np.int32),
            user_rated_indices=(),
            popular_indices=np.zeros(0, dtype=np.int32),
            user_top_indices=np.zeros((0, 0), dtype=np.int32),
            similar_top_indices=np.zeros((0, 0), dtype=np.int32),
            min_user_reviews_for_personalized=cfg.min_user_reviews_for_personalized,
        )

    # 2. Consolidar reseñas válidas por par (user_id, movie_idx)
    consolidated_reviews: dict[tuple[str, int], tuple[int, str]] = {}
    for rev in review_inputs:
        uid = rev.user_id.strip()
        mid = rev.movie_id.strip().lower()
        if not _VALID_USER_RE.match(uid):
            continue
        m_idx = movie_id_to_idx.get(mid)
        if m_idx is None:
            continue
        if not isinstance(rev.rating, int) or rev.rating < 1 or rev.rating > 5:
            continue
        consolidated_reviews[(uid, m_idx)] = (rev.rating, rev.comment.strip())

    sorted_uids = sorted({uid for (uid, _) in consolidated_reviews})
    user_id_to_idx = {uid: idx for idx, uid in enumerate(sorted_uids)}
    n_users = len(sorted_uids)

    row_users = np.empty(len(consolidated_reviews), dtype=np.int32)
    col_movies = np.empty(len(consolidated_reviews), dtype=np.int32)
    val_ratings = np.empty(len(consolidated_reviews), dtype=np.float32)

    movie_vote_counts = np.zeros(n_movies, dtype=np.int32)
    movie_vote_sums = np.zeros(n_movies, dtype=np.float64)
    user_vote_counts = np.zeros(n_users, dtype=np.int32)
    user_vote_sums = np.zeros(n_users, dtype=np.float64)
    user_rated_sets: list[set[int]] = [set() for _ in range(n_users)]
    user_pos_comments: list[list[str]] = [[] for _ in range(n_users)]

    for k, ((uid, m_idx), (rating, comment)) in enumerate(consolidated_reviews.items()):
        u_idx = user_id_to_idx[uid]
        row_users[k] = u_idx
        col_movies[k] = m_idx
        val_ratings[k] = float(rating)

        movie_vote_counts[m_idx] += 1
        movie_vote_sums[m_idx] += rating
        user_vote_counts[u_idx] += 1
        user_vote_sums[u_idx] += rating
        user_rated_sets[u_idx].add(m_idx)

        if rating >= 4 and len(comment) >= 12:
            user_pos_comments[u_idx].append(comment)

    # 3. Capa A: Baseline Bayesiano (Starflix + IMDb)
    wr_raw, wr_norm = compute_bayesian_baseline(
        movies_tuple, movie_vote_counts, movie_vote_sums
    )

    # 4. Capa B: Contenido TF-IDF + LSA (128d) + comentarios positivos del usuario
    v_lsa, vectorizer, svd_content = build_content_lsa_matrix(
        dedup_catalog,
        max_features=cfg.tfidf_max_features,
        lsa_components=cfg.lsa_components,
    )

    post_ranker: PostRankFn = (
        post_ranker_factory(movies_tuple, v_lsa, cfg)
        if post_ranker_factory is not None
        else _default_top_k_selector
    )

    popular_pool_k = min(n_movies, max(150, cfg.max_limit * 3))
    pop_cand_idx, pop_cand_scores = _top_candidates(wr_raw, popular_pool_k)
    popular_ranked = post_ranker(pop_cand_idx, pop_cand_scores, min(n_movies, popular_pool_k))
    popular_indices = np.asarray(popular_ranked, dtype=np.int32)

    # Perfiles de contenido de usuarios
    d_lsa = v_lsa.shape[1]
    user_content_profiles = np.zeros((n_users, d_lsa), dtype=np.float32)
    if n_users > 0 and val_ratings.size > 0:
        user_means = (user_vote_sums / np.maximum(user_vote_counts, 1)).astype(np.float32)
        pref_weights = (val_ratings - 3.0) + 0.5 * (val_ratings - user_means[row_users])
        pref_matrix = sparse.csr_matrix(
            (pref_weights.astype(np.float32), (row_users, col_movies)),
            shape=(n_users, n_movies),
            dtype=np.float32,
        )
        raw_profiles = pref_matrix @ v_lsa
        user_content_profiles = np.asarray(
            normalize(raw_profiles, norm="l2", axis=1, copy=False), dtype=np.float32
        )

        if vectorizer is not None and any(user_pos_comments):
            users_with_text = [u for u, texts in enumerate(user_pos_comments) if texts]
            joined_texts = [" ".join(user_pos_comments[u]) for u in users_with_text]
            comment_tfidf = vectorizer.transform(joined_texts)
            if svd_content is not None:
                comment_vecs = svd_content.transform(comment_tfidf).astype(np.float32)
            else:
                comment_vecs = comment_tfidf.toarray().astype(np.float32)
            comment_vecs = np.asarray(
                normalize(comment_vecs, norm="l2", axis=1, copy=False), dtype=np.float32
            )
            user_content_profiles[users_with_text] += 0.15 * comment_vecs
            user_content_profiles = np.asarray(
                normalize(user_content_profiles, norm="l2", axis=1, copy=False),
                dtype=np.float32,
            )

    # 5. Capa C: Filtrado Colaborativo (Biased SVD + Item-Item Shrunk Cosine KNN)
    global_mean = float(np.mean(val_ratings)) if val_ratings.size > 0 else 3.5
    lambda_item = 10.0
    lambda_user = 5.0

    b_item = np.zeros(n_movies, dtype=np.float32)
    b_user = np.zeros(n_users, dtype=np.float32)

    if val_ratings.size > 0:
        b_item = (
            (movie_vote_sums - movie_vote_counts * global_mean)
            / (movie_vote_counts + lambda_item)
        ).astype(np.float32)

        user_res_sums = np.zeros(n_users, dtype=np.float64)
        np.add.at(
            user_res_sums,
            row_users,
            val_ratings - global_mean - b_item[col_movies],
        )
        b_user = (user_res_sums / (user_vote_counts + lambda_user)).astype(np.float32)

        residuals = val_ratings - (
            global_mean + b_user[row_users] + b_item[col_movies]
        )
        residual_matrix = sparse.csr_matrix(
            (residuals.astype(np.float32), (row_users, col_movies)),
            shape=(n_users, n_movies),
            dtype=np.float32,
        )
    else:
        residual_matrix = sparse.csr_matrix((n_users, n_movies), dtype=np.float32)

    max_svd_rank = min(n_users - 1, n_movies - 1, max(0, residual_matrix.nnz - 1))
    k_svd = min(cfg.svd_components, max_svd_rank)

    if k_svd >= 2:
        svd_collab = TruncatedSVD(n_components=k_svd, random_state=42)
        p_users = svd_collab.fit_transform(residual_matrix).astype(np.float32, copy=False)
        q_items = svd_collab.components_.T.astype(np.float32, copy=False)
        q_items_norm = np.asarray(
            normalize(q_items, norm="l2", axis=1, copy=False), dtype=np.float32
        )
        q_items_norm[movie_vote_counts == 0] = 0.0
    else:
        p_users = np.zeros((n_users, 1), dtype=np.float32)
        q_items = np.zeros((n_movies, 1), dtype=np.float32)
        q_items_norm = np.zeros((n_movies, 1), dtype=np.float32)

    # Item-Item Shrunk Cosine KNN disperso para co-calificación directa
    if val_ratings.size > 0 and n_users > 0:
        user_means_f32 = (user_vote_sums / np.maximum(user_vote_counts, 1)).astype(np.float32)
        centered_vals = (val_ratings - 3.0) + 0.5 * (val_ratings - user_means_f32[row_users])
        r_centered = sparse.csc_matrix(
            (centered_vals.astype(np.float32), (row_users, col_movies)),
            shape=(n_users, n_movies),
            dtype=np.float32,
        )
        r_col_norm = normalize(r_centered, norm="l2", axis=0, copy=False)
        raw_cos = (r_col_norm.T @ r_col_norm).tocsr()

        bin_matrix = sparse.csc_matrix(
            (np.ones_like(val_ratings, dtype=np.float32), (row_users, col_movies)),
            shape=(n_users, n_movies),
            dtype=np.float32,
        )
        co_counts = (bin_matrix.T @ bin_matrix).tocsr()
        raw_cos.setdiag(0.0)
        raw_cos.eliminate_zeros()

        if raw_cos.nnz > 0:
            support = np.asarray(co_counts[raw_cos.nonzero()]).ravel()
            shrink = (support / (support + 5.0)).astype(np.float32)
            knn_sim = raw_cos.copy()
            knn_sim.data = np.maximum(0.0, knn_sim.data * shrink)
            knn_sim.eliminate_zeros()
        else:
            knn_sim = sparse.csr_matrix((n_movies, n_movies), dtype=np.float32)
    else:
        knn_sim = sparse.csr_matrix((n_movies, n_movies), dtype=np.float32)

    # 6. Precalcular Top-K personalizadas por usuario en bloques (U, K_user)
    k_user_out = min(cfg.precomputed_user_top_k, max(1, n_movies))
    user_top_indices = np.full((n_users, k_user_out), -1, dtype=np.int32)
    alpha_item = (0.65 * (movie_vote_counts / (movie_vote_counts + 5.0))).astype(np.float32)
    user_cand_pool = min(n_movies, max(60, k_user_out * 3))

    user_block = 256
    for u_start in range(0, n_users, user_block):
        u_end = min(n_users, u_start + user_block)
        r_hat_block = (
            global_mean
            + b_user[u_start:u_end, None]
            + b_item[None, :]
            + (p_users[u_start:u_end] @ q_items.T)
        )
        s_collab = (np.clip(r_hat_block, 1.0, 5.0) - 1.0) * 0.25

        cos_content = user_content_profiles[u_start:u_end] @ v_lsa.T
        s_content = 0.5 * (np.clip(cos_content, -1.0, 1.0) + 1.0)

        scores_block = (
            alpha_item[None, :] * s_collab
            + (1.0 - alpha_item[None, :]) * s_content
            + 0.15 * wr_norm[None, :]
        ).astype(np.float32, copy=False)

        for local_u, u_idx in enumerate(range(u_start, u_end)):
            row_scores = scores_block[local_u]
            if user_rated_sets[u_idx]:
                row_scores[list(user_rated_sets[u_idx])] = -np.inf
            cand_idx, cand_scores = _top_candidates(row_scores, user_cand_pool)
            if cand_idx.size == 0:
                continue
            selected = post_ranker(cand_idx, cand_scores, k_user_out)
            user_top_indices[u_idx, : len(selected)] = selected

    # 7. Precalcular Top-K películas similares en bloques (N, K_sim)
    k_sim_out = min(cfg.precomputed_similar_top_k, max(1, n_movies - 1)) if n_movies > 1 else 0
    similar_top_indices = np.full((n_movies, k_sim_out), -1, dtype=np.int32)

    if n_movies > 1 and k_sim_out > 0:
        sim_cand_pool = min(n_movies - 1, max(40, k_sim_out * 3))
        votes_f32 = movie_vote_counts.astype(np.float32)
        movie_genre_sets = [
            frozenset(g.strip().lower() for g in m.genres if g.strip()) for m in movies_tuple
        ]

        sim_block = 512
        for i_start in range(0, n_movies, sim_block):
            i_end = min(n_movies, i_start + sim_block)
            cont_block = np.maximum(0.0, v_lsa[i_start:i_end] @ v_lsa.T)
            svd_sim_block = np.maximum(0.0, q_items_norm[i_start:i_end] @ q_items_norm.T)
            knn_block = knn_sim[i_start:i_end].toarray()

            min_votes = np.minimum(votes_f32[i_start:i_end, None], votes_f32[None, :])
            svd_support = min_votes / (min_votes + 5.0)
            collab_block = 0.6 * knn_block + 0.4 * (svd_sim_block * svd_support)

            beta = 0.45 * (min_votes / (min_votes + 3.0))
            sim_scores = (
                (1.0 - beta) * cont_block
                + beta * collab_block
                + 0.08 * wr_norm[None, :]
            ).astype(np.float32, copy=False)

            for local_i, src_idx in enumerate(range(i_start, i_end)):
                row_sim = sim_scores[local_i]
                row_sim[src_idx] = -np.inf

                # Respaldo explícito por género si la película carecía de texto y votos
                if float(np.max(cont_block[local_i])) <= 1e-6 and votes_f32[src_idx] == 0:
                    src_genres = movie_genre_sets[src_idx]
                    if src_genres:
                        overlap = np.fromiter(
                            (
                                len(src_genres & gset) / max(1, len(src_genres | gset))
                                for gset in movie_genre_sets
                            ),
                            dtype=np.float32,
                            count=n_movies,
                        )
                        row_sim = overlap + 0.08 * wr_norm
                        row_sim[src_idx] = -np.inf

                cand_idx, cand_scores = _top_candidates(row_sim, sim_cand_pool)
                if cand_idx.size == 0:
                    continue
                selected = post_ranker(cand_idx, cand_scores, k_sim_out)
                similar_top_indices[src_idx, : len(selected)] = selected

    return RecommendationIndex(
        version=idx_version,
        data_version=data_version,
        indexed_at=now_iso,
        movies=movies_tuple,
        movie_id_to_idx=movie_id_to_idx,
        user_ids=tuple(sorted_uids),
        user_id_to_idx=user_id_to_idx,
        user_review_counts=user_vote_counts,
        user_rated_indices=tuple(frozenset(s) for s in user_rated_sets),
        popular_indices=popular_indices,
        user_top_indices=user_top_indices,
        similar_top_indices=similar_top_indices,
        min_user_reviews_for_personalized=cfg.min_user_reviews_for_personalized,
    )
