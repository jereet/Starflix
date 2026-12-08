import numpy as np

from app.config import Settings
from app.engine.post_ranking import (
    build_mmr_diversity_post_ranker,
    extract_franchise_key,
    normalize_director_key,
)
from app.schemas import MovieSummary


def test_extract_franchise_key_groups_sequels_and_subtitles() -> None:
    assert extract_franchise_key("The Godfather") == "godfather"
    assert extract_franchise_key("The Godfather: Part II") == "godfather"
    assert extract_franchise_key("Toy Story 3") == "toy story"
    assert extract_franchise_key("Star Wars: Episode V - The Empire Strikes Back") == "star wars"
    assert extract_franchise_key("Rocky IV") == "rocky"


def test_post_ranker_enforces_director_and_franchise_caps_with_relaxation_fallback() -> None:
    movies = [
        MovieSummary(id=f"{1:024x}", title="Star Saga", directors=["Director A"]),
        MovieSummary(id=f"{2:024x}", title="Star Saga 2", directors=["Director A"]),
        MovieSummary(id=f"{3:024x}", title="Star Saga 3", directors=["Director B"]),
        MovieSummary(id=f"{4:024x}", title="Another Film", directors=["Director A"]),
        MovieSummary(id=f"{5:024x}", title="Fresh Story", directors=["Director C"]),
        MovieSummary(id=f"{6:024x}", title="Indie Gem", directors=["Director D"]),
    ]
    assert normalize_director_key(movies[0]) == "director a"

    # Orthogonal vectors so only caps dictate filtering here
    v_lsa = np.eye(len(movies), dtype=np.float32)
    cfg = Settings(mmr_lambda=0.9, max_per_director=2, max_per_franchise=2)
    ranker = build_mmr_diversity_post_ranker(movies, v_lsa, cfg)

    candidates = np.array([0, 1, 2, 3, 4, 5], dtype=np.int32)
    scores = np.array([1.00, 0.95, 0.92, 0.90, 0.70, 0.65], dtype=np.float32)

    top4 = ranker(candidates, scores, k=4)
    # 0 and 1 selected (2 from "star saga" and 2 from "director a");
    # 2 blocked by franchise cap ("star saga"==2) and 3 blocked by director cap ("director a"==2)
    assert top4 == [0, 1, 4, 5]

    # When k=6 exceeds cap-eligible items, fallback relaxation still fills all 6 slots
    top6 = ranker(candidates, scores, k=6)
    assert len(top6) == 6
    assert set(top6) == {0, 1, 2, 3, 4, 5}


def test_post_ranker_mmr_penalizes_near_identical_vectors() -> None:
    movies = [
        MovieSummary(id=f"{1:024x}", title="Alpha Origin", directors=["Dir 1"]),
        MovieSummary(id=f"{2:024x}", title="Beta Clone", directors=["Dir 2"]),
        MovieSummary(id=f"{3:024x}", title="Gamma Distinct", directors=["Dir 3"]),
    ]
    # Movie 0 and Movie 1 have identical LSA vector [1, 0]; Movie 2 is orthogonal [0, 1]
    v_lsa = np.array(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [0.0, 1.0],
        ],
        dtype=np.float32,
    )
    cfg = Settings(mmr_lambda=0.70, max_per_director=3, max_per_franchise=3)
    ranker = build_mmr_diversity_post_ranker(movies, v_lsa, cfg)

    candidates = np.array([0, 1, 2], dtype=np.int32)
    # Movie 1 has slightly higher raw relevance than Movie 2 (0.85 vs 0.80),
    # but since Movie 1 is 100% redundant with Movie 0, MMR promotes Movie 2 to 2nd place
    scores = np.array([1.00, 0.85, 0.80], dtype=np.float32)
    top2 = ranker(candidates, scores, k=2)
    assert top2 == [0, 2]
