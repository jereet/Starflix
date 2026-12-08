from datetime import datetime, timezone

from app.config import Settings
from app.pipeline.reviews_stage import ReviewsStage
from tests.fakes import FakeRepository, oid

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
MOVIE = oid(1)


def _movie() -> dict:
    return {"_id": {"$oid": MOVIE}, "title": "Heat", "year": 1995}


def _review(n: int, **fields) -> dict:
    base = {
        "_id": {"$oid": oid(100 + n)},
        "movie_id": {"$oid": MOVIE},
        "user_id": f"usr_{n:04d}",
        "rating": 4,
        "comment": "Great movie",
        "date": {"$date": "2024-01-01T00:00:00Z"},
    }
    base.update(fields)
    return base


def _stage(repo: FakeRepository) -> ReviewsStage:
    return ReviewsStage(repo, Settings(repository_read_batch_size=2, repository_write_batch_size=2))


async def test_sanea_reseñas_y_audita_cada_decision():
    repo = FakeRepository(
        movies=[_movie()],
        reviews=[
            _review(1),
            _review(2, movie_id={"$oid": oid(999)}),
            _review(3, user_id="usr_0000"),
            _review(4, comment="..."),
            _review(5, date="yesterday"),
            _review(6, date="06/04/2024", rating="3"),
            _review(7, rating=999),
        ],
    )
    result = await _stage(repo).sanitize("run_1", NOW)

    assert result.scanned == 7
    assert result.removed == 4
    assert result.patched == 2
    assert set(repo.reviews) == {oid(101), oid(106), oid(107)}
    assert repo.reviews[oid(106)]["rating"] == 3
    assert repo.reviews[oid(106)]["date"] == {"$date": "2024-04-06T00:00:00Z"}
    assert repo.reviews[oid(107)]["rating"] is None

    assert len(repo.audits_of("orphan_review")) == 1
    assert len(repo.audits_of("invalid_date")) == 2
    nullified = [a for a in repo.audits_of("spam_review") if a["field"] == "rating" and a["before"] == 999]
    assert nullified and nullified[0]["after"] is None and nullified[0]["status"] == "fixed"
    assert result.by_type["spam_review"] == 4


async def test_segunda_corrida_no_encuentra_nada():
    repo = FakeRepository(movies=[_movie()], reviews=[_review(1, rating="2"), _review(2, user_id="")])
    await _stage(repo).sanitize("run_1", NOW)
    again = await _stage(repo).sanitize("run_1", NOW)
    assert (again.removed, again.patched) == (0, 0)


async def test_consolida_votos_duplicados_por_usuario_y_pelicula():
    repo = FakeRepository(
        movies=[_movie()],
        reviews=[
            _review(1, rating=None, date={"$date": "2024-05-01T00:00:00Z"}),
            {**_review(1, rating=5), "_id": {"$oid": oid(201)}},
            _review(2),
        ],
    )
    result = await _stage(repo).consolidate_votes("run_1")
    assert (result.groups, result.removed) == (1, 1)
    assert set(repo.reviews) == {oid(201), oid(102)}
    audit = repo.audits_of("duplicate_vote")[0]
    assert audit["documentId"] == oid(101)
    assert audit["after"] == {"keptReviewId": oid(201)}
    assert "2 votos" in audit["reason"]
