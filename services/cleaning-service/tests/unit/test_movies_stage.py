from app.config import Settings
from app.pipeline.movies_stage import MoviesStage
from tests.fakes import FakeRepository, oid


def _movie(n: int, **fields) -> dict:
    base = {
        "_id": {"$oid": oid(n)},
        "title": f"Movie {n}",
        "year": 2000,
        "runtime": 100,
        "genres": ["Drama"],
        "imdb": {"rating": 7.0, "votes": 100, "id": n},
    }
    base.update(fields)
    return base


def _stage(repo: FakeRepository) -> MoviesStage:
    settings = Settings(repository_read_batch_size=2, repository_write_batch_size=2)
    return MoviesStage(repo, settings)


async def test_normaliza_y_audita_todas_las_paginas():
    repo = FakeRepository(
        movies=[
            _movie(1, year="1994"),
            _movie(2),
            _movie(3, genres="Action, Drama", title="  Heat "),
            _movie(4, runtime="2h 4m"),
            _movie(5, imdb={"rating": 84, "votes": "1,208"}),
        ]
    )
    result = await _stage(repo).normalize("run_1")

    assert result.scanned == 5
    assert result.patched == 4
    assert repo.movies[oid(1)]["year"] == 1994
    assert repo.movies[oid(3)]["genres"] == ["Action", "Drama"]
    assert repo.movies[oid(3)]["title"] == "Heat"
    assert repo.movies[oid(4)]["runtime"] == 124
    assert repo.movies[oid(5)]["imdb"]["votes"] == 1208
    assert repo.movies[oid(5)]["imdb"]["rating"] == 84
    assert result.deferred == {oid(5): ["imdb.rating"]}

    year_audit = repo.audits_of("invalid_year")[0]
    assert (year_audit["before"], year_audit["after"], year_audit["status"]) == ("1994", 1994, "fixed")
    assert repo.audits_of("title_whitespace")[0]["documentLabel"] == "Heat"
    assert result.fixes_by_type["invalid_imdb_rating"] == 1


async def test_segunda_corrida_es_idempotente():
    repo = FakeRepository(movies=[_movie(1, year="1994"), _movie(2, runtime="90 min")])
    await _stage(repo).normalize("run_1")
    audits_before = dict(repo.audits)

    second = await _stage(repo).normalize("run_1")
    assert second.patched == 0
    assert repo.audits == audits_before


async def test_deduplica_por_titulo_y_anio_con_cuarentena_auditada():
    repo = FakeRepository(
        movies=[
            _movie(1, title="Heat", year=1995),
            _movie(2, title="heat", year=1995, fullplot="completa", plot="p"),
            _movie(3, title="Heat", year=1986),
            _movie(4, title="Other", year=1995),
        ]
    )
    result = await _stage(repo).deduplicate("run_1")

    assert (result.groups, result.quarantined) == (1, 1)
    assert oid(1) in repo.quarantine and oid(2) in repo.movies
    assert repo.quarantine[oid(1)]["_quarantine"]["canonicalMovieId"] == oid(2)
    audit = repo.audits_of("duplicate_movie")[0]
    assert (audit["documentId"], audit["status"]) == (oid(1), "quarantined")

    again = await _stage(repo).deduplicate("run_1")
    assert again.groups == 0


def test_valores_de_auditoria_viajan_como_texto_extended_json():
    from app.pipeline.audit import audit_entry

    entry = audit_entry(
        run_id="r", anomaly_type="invalid_year", collection="movies", document_id="x",
        field="year", before="1994", after=1994, reason="r", status="fixed",
    )
    assert (entry["before"], entry["after"]) == ('"1994"', "1994")
    date_entry = audit_entry(
        run_id="r", anomaly_type="invalid_date", collection="reviews", document_id="x",
        field="date", before="yesterday", after=None, reason="r", status="removed",
    )
    assert (date_entry["before"], date_entry["after"]) == ('"yesterday"', None)
