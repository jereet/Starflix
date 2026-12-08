import hashlib
import json
import logging
import os
from pathlib import Path

import numpy as np

from app.engine.index import RecommendationIndex
from app.schemas import MovieSummary

logger = logging.getLogger(__name__)

STORAGE_SCHEMA_VERSION = 1
MANIFEST_FILENAME = "manifest.json"
CATALOG_FILENAME = "catalog.json"
MATRICES_FILENAME = "matrices.npz"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _encode_rated_sets(
    rated_sets: tuple[frozenset[int], ...],
) -> tuple[np.ndarray, np.ndarray]:
    offsets = np.zeros(len(rated_sets) + 1, dtype=np.int32)
    flat_items: list[int] = []
    cursor = 0
    for u_idx, rset in enumerate(rated_sets):
        ordered = sorted(rset)
        flat_items.extend(ordered)
        cursor += len(ordered)
        offsets[u_idx + 1] = cursor
    return offsets, np.asarray(flat_items, dtype=np.int32)


def _decode_rated_sets(
    offsets: np.ndarray, flat: np.ndarray
) -> tuple[frozenset[int], ...]:
    n_users = max(0, int(offsets.size) - 1)
    result: list[frozenset[int]] = []
    for u_idx in range(n_users):
        start = int(offsets[u_idx])
        end = int(offsets[u_idx + 1])
        result.append(frozenset(int(x) for x in flat[start:end]))
    return tuple(result)


def save_index_atomic(index: RecommendationIndex, data_dir: Path) -> None:
    """
    Persiste RecommendationIndex de forma atómica y sin pickle en `data_dir`:
    escribe archivos temporales (.tmp), verifica hashes SHA-256 y confirma
    `manifest.json` en último lugar mediante `os.replace`.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    pid_suffix = f".{os.getpid()}.tmp"

    tmp_matrices = data_dir / f"{MATRICES_FILENAME}{pid_suffix}"
    tmp_catalog = data_dir / f"{CATALOG_FILENAME}{pid_suffix}"
    tmp_manifest = data_dir / f"{MANIFEST_FILENAME}{pid_suffix}"

    final_matrices = data_dir / MATRICES_FILENAME
    final_catalog = data_dir / CATALOG_FILENAME
    final_manifest = data_dir / MANIFEST_FILENAME

    rated_offsets, rated_flat = _encode_rated_sets(index.user_rated_indices)

    try:
        with tmp_matrices.open("wb") as m_fh:
            np.savez_compressed(
                m_fh,
                user_review_counts=index.user_review_counts.astype(np.int32),
                popular_indices=index.popular_indices.astype(np.int32),
                user_top_indices=index.user_top_indices.astype(np.int32),
                similar_top_indices=index.similar_top_indices.astype(np.int32),
                rated_offsets=rated_offsets,
                rated_flat=rated_flat,
            )

        catalog_payload = {
            "movies": [m.model_dump() for m in index.movies],
            "userIds": list(index.user_ids),
        }
        tmp_catalog.write_text(
            json.dumps(catalog_payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

        matrices_sha = _sha256_file(tmp_matrices)
        catalog_sha = _sha256_file(tmp_catalog)

        os.replace(tmp_matrices, final_matrices)
        os.replace(tmp_catalog, final_catalog)

        manifest_payload = {
            "schemaVersion": STORAGE_SCHEMA_VERSION,
            "version": index.version,
            "dataVersion": index.data_version,
            "indexedAt": index.indexed_at,
            "movieCount": index.movie_count,
            "userCount": index.user_count,
            "minUserReviewsForPersonalized": index.min_user_reviews_for_personalized,
            "matricesSha256": matrices_sha,
            "catalogSha256": catalog_sha,
        }
        tmp_manifest.write_text(
            json.dumps(manifest_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_manifest, final_manifest)
    finally:
        for leftover in (tmp_matrices, tmp_catalog, tmp_manifest):
            if leftover.exists():
                leftover.unlink(missing_ok=True)


def load_index_if_valid(data_dir: Path) -> RecommendationIndex | None:
    """
    Intenta cargar un RecommendationIndex válido desde `data_dir` para warm start.
    Devuelve `None` si el volumen está vacío o si algún artefacto está incompleto/corrupto.
    """
    manifest_path = data_dir / MANIFEST_FILENAME
    catalog_path = data_dir / CATALOG_FILENAME
    matrices_path = data_dir / MATRICES_FILENAME

    if not (manifest_path.is_file() and catalog_path.is_file() and matrices_path.is_file()):
        return None

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schemaVersion") != STORAGE_SCHEMA_VERSION:
            logger.warning("Versión de schema de artefactos incompatible; se reindexará.")
            return None

        if _sha256_file(matrices_path) != manifest.get("matricesSha256"):
            logger.warning("Checksum SHA-256 inválido en matrices.npz; se reindexará.")
            return None

        if _sha256_file(catalog_path) != manifest.get("catalogSha256"):
            logger.warning("Checksum SHA-256 inválido en catalog.json; se reindexará.")
            return None

        catalog_data = json.loads(catalog_path.read_text(encoding="utf-8"))
        movies = tuple(MovieSummary.model_validate(raw) for raw in catalog_data["movies"])
        user_ids = tuple(str(uid) for uid in catalog_data["userIds"])

        if len(movies) != int(manifest["movieCount"]) or len(user_ids) != int(
            manifest["userCount"]
        ):
            logger.warning("Conteo de películas/usuarios inconsistente en artefactos.")
            return None

        with np.load(matrices_path, allow_pickle=False) as npz:
            user_review_counts = np.asarray(npz["user_review_counts"], dtype=np.int32)
            popular_indices = np.asarray(npz["popular_indices"], dtype=np.int32)
            user_top_indices = np.asarray(npz["user_top_indices"], dtype=np.int32)
            similar_top_indices = np.asarray(npz["similar_top_indices"], dtype=np.int32)
            rated_offsets = np.asarray(npz["rated_offsets"], dtype=np.int32)
            rated_flat = np.asarray(npz["rated_flat"], dtype=np.int32)

        if user_review_counts.shape[0] != len(user_ids):
            return None
        if user_top_indices.shape[0] != len(user_ids):
            return None
        if similar_top_indices.shape[0] != len(movies):
            return None

        user_rated_indices = _decode_rated_sets(rated_offsets, rated_flat)
        movie_id_to_idx = {m.id: idx for idx, m in enumerate(movies)}
        user_id_to_idx = {uid: idx for idx, uid in enumerate(user_ids)}

        return RecommendationIndex(
            version=str(manifest["version"]),
            data_version=str(manifest["dataVersion"]),
            indexed_at=str(manifest["indexedAt"]),
            movies=movies,
            movie_id_to_idx=movie_id_to_idx,
            user_ids=user_ids,
            user_id_to_idx=user_id_to_idx,
            user_review_counts=user_review_counts,
            user_rated_indices=user_rated_indices,
            popular_indices=popular_indices,
            user_top_indices=user_top_indices,
            similar_top_indices=similar_top_indices,
            min_user_reviews_for_personalized=int(
                manifest.get("minUserReviewsForPersonalized", 3)
            ),
        )
    except Exception as exc:
        logger.warning("Error cargando artefactos de recomendación (%s); se reindexará.", exc)
        return None
