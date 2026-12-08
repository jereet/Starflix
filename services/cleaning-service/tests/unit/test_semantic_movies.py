from app.config import Settings
from app.llm.base import LLMResponseError
from app.pipeline.semantic_movies import SemanticMoviesStage, tasks_from_item
from tests.fakes import FakeLLM, FakeMcpSession


def _item(n: int, **raw) -> dict:
    return {"id": f"{n:024x}", "title": f"Movie {n}", "violations": [], "raw_fields": raw}


def test_detecta_solo_los_casos_delegados():
    assert tasks_from_item(_item(1, year=None, imdb={"rating": None})) == []
    assert tasks_from_item(_item(2, year=1994, imdb={"rating": 7.1})) == []
    tasks = tasks_from_item(_item(3, year="2006è2007", imdb={"rating": 84}))
    assert [(t.field, t.candidates) for t in tasks] == [("year", (2006, 2007)), ("imdb_rating", ())]
    assert tasks_from_item(_item(4, imdb={"rating": "60"}))[0].field == "imdb_rating"


async def test_aplica_decisiones_validadas_via_mcp():
    session = FakeMcpSession(
        movie_items=[
            _item(1, year=1999, imdb={"rating": 84}),
            _item(2, year="2006è2007", imdb={"rating": 7.0}),
            _item(3, year=2000, imdb={"rating": -1}),
            _item(4, year=2000, imdb={"rating": 7.0}),
        ]
    )

    def responder(lines):
        values = []
        for line in lines:
            if "raw=84" in line:
                values.append(8.4)
            elif "field=year" in line:
                values.append(2006)
            else:
                values.append(55)
        return values

    stage = SemanticMoviesStage(FakeLLM(responder), Settings(llm_batch_size=2))
    result = await stage.run(session, "run_1")

    assert (result.tasks, result.resolved_by_llm, result.fallback_null) == (3, 2, 1)
    by_movie = {(f["movie_id"], f["field"]): f for f in session.movie_fixes}
    assert by_movie[(f"{1:024x}", "imdb_rating")]["new_value"] == 8.4
    assert "error de escala" in by_movie[(f"{1:024x}", "imdb_rating")]["justification"]
    assert by_movie[(f"{2:024x}", "year")]["new_value"] == 2006
    rejected = by_movie[(f"{3:024x}", "imdb_rating")]
    assert rejected["new_value"] is None and "fuera del contrato" in rejected["justification"]


async def test_respuesta_invalida_del_llm_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, imdb={"rating": 84})])
    stage = SemanticMoviesStage(FakeLLM(lambda lines: LLMResponseError("x")), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 1
    assert session.movie_fixes[0]["new_value"] is None


async def test_longitud_incorrecta_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, imdb={"rating": 84}), _item(2, imdb={"rating": 60})])
    stage = SemanticMoviesStage(FakeLLM(lambda lines: [8.4]), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 2
