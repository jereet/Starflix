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

    def responder(items):
        answers = {
            f"{1:024x}:imdb_rating": 8.4,
            f"{2:024x}:year": 2006,
            f"{3:024x}:imdb_rating": 55,
        }
        return [{"id": i["id"], "value": answers[i["id"]], "justification": "ok"} for i in items]

    stage = SemanticMoviesStage(FakeLLM(responder), Settings(llm_batch_size=2))
    result = await stage.run(session, "run_1")

    assert (result.tasks, result.resolved_by_llm, result.fallback_null) == (3, 2, 1)
    by_movie = {(f["movie_id"], f["field"]): f["new_value"] for f in session.movie_fixes}
    assert by_movie[(f"{1:024x}", "imdb_rating")] == 8.4
    assert by_movie[(f"{2:024x}", "year")] == 2006
    assert by_movie[(f"{3:024x}", "imdb_rating")] is None


async def test_respuesta_invalida_del_llm_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, imdb={"rating": 84})])
    stage = SemanticMoviesStage(FakeLLM(lambda items: LLMResponseError("x")), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 1
    assert session.movie_fixes[0]["new_value"] is None
