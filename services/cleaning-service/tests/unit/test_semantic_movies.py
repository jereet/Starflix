from app.config import Settings
from app.llm.base import LLMResponseError
from app.pipeline.semantic_movies import SemanticMoviesStage, decide_year, tasks_from_item
from tests.fakes import FakeLLM, FakeMcpSession


def _item(n: int, **raw) -> dict:
    return {"id": f"{n:024x}", "title": f"Movie {n}", "violations": [], "raw_fields": raw}


def test_detecta_solo_anios_con_varios_candidatos():
    assert tasks_from_item(_item(1, year=None, imdb={"rating": None})) == []
    assert tasks_from_item(_item(2, year=1994, imdb={"rating": 84})) == []
    assert tasks_from_item(_item(3, year="1994")) == []
    tasks = tasks_from_item(_item(4, year="2006è2007"))
    assert [(t.field, t.candidates) for t in tasks] == [("year", (2006, 2007))]


def test_decision_de_anio_valida_la_posicion():
    task = tasks_from_item(_item(1, year="2006è2007"))[0]
    assert decide_year(task, 1)[0] == 2007
    assert decide_year(task, 5)[0] is None
    assert decide_year(task, None)[0] is None
    assert decide_year(task, True)[0] is None


async def test_aplica_anios_elegidos_via_mcp():
    session = FakeMcpSession(
        movie_items=[_item(1, year="2006è2007"), _item(2, year="1999/2001"), _item(3, year=2000)]
    )
    stage = SemanticMoviesStage(FakeLLM(lambda lines: [0, None]), Settings(llm_batch_size=5))
    result = await stage.run(session, "run_1")

    assert (result.tasks, result.resolved_by_llm, result.fallback_null) == (2, 1, 1)
    by_movie = {f["movie_id"]: f for f in session.movie_fixes}
    assert by_movie[f"{1:024x}"]["new_value"] == 2006
    assert "candidatos" in by_movie[f"{1:024x}"]["justification"]
    assert by_movie[f"{2:024x}"]["new_value"] is None


async def test_respuesta_invalida_del_llm_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, year="2006è2007")])
    stage = SemanticMoviesStage(FakeLLM(lambda lines: LLMResponseError("x")), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 1
    assert session.movie_fixes[0]["new_value"] is None


async def test_longitud_incorrecta_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, year="2006è2007"), _item(2, year="1998-1999")])
    stage = SemanticMoviesStage(FakeLLM(lambda lines: [0]), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 2
