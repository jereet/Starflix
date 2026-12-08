from app.config import Settings
from app.llm.base import LLMResponseError
from app.pipeline.semantic_movies import SemanticMoviesStage, decide_imdb, decide_year, tasks_from_item
from tests.fakes import FakeLLM, FakeMcpSession


def _item(n: int, **raw) -> dict:
    return {"id": f"{n:024x}", "title": f"Movie {n}", "violations": [], "raw_fields": raw}


def test_detecta_solo_los_casos_delegados():
    assert tasks_from_item(_item(1, year=None, imdb={"rating": None})) == []
    assert tasks_from_item(_item(2, year=1994, imdb={"rating": 7.1})) == []
    tasks = tasks_from_item(_item(3, year="2006è2007", imdb={"rating": 84}))
    assert [(t.field, t.candidates) for t in tasks] == [("year", (2006, 2007)), ("imdb_rating", ())]
    assert tasks_from_item(_item(4, imdb={"rating": "60"}))[0].field == "imdb_rating"


async def test_el_llm_clasifica_y_el_codigo_reescala():
    session = FakeMcpSession(
        movie_items=[
            _item(1, year=1999, imdb={"rating": 84}),
            _item(2, year="2006è2007", imdb={"rating": 7.0}),
            _item(3, year=2000, imdb={"rating": -1}),
            _item(4, year=2000, imdb={"rating": 7.0}),
            _item(5, year=2000, imdb={"rating": 450}),
        ]
    )

    def responder(lines):
        if lines[0].startswith("title=") and "candidates" in lines[0]:
            return [0 for _ in lines]
        return ["irrecuperable" if "rating=-1" in line else "escala 0-100" for line in lines]

    stage = SemanticMoviesStage(FakeLLM(responder), Settings(llm_batch_size=5))
    result = await stage.run(session, "run_1")

    assert (result.tasks, result.resolved_by_llm, result.fallback_null) == (4, 2, 2)
    by_movie = {(f["movie_id"], f["field"]): f for f in session.movie_fixes}
    fixed = by_movie[(f"{1:024x}", "imdb_rating")]
    assert fixed["new_value"] == 8.4 and "escala 0-100" in fixed["justification"]
    assert by_movie[(f"{2:024x}", "year")]["new_value"] == 2006
    assert by_movie[(f"{3:024x}", "imdb_rating")]["new_value"] is None
    out_of_scale = by_movie[(f"{5:024x}", "imdb_rating")]
    assert out_of_scale["new_value"] is None and "no entra en 0-10" in out_of_scale["justification"]


def test_decisiones_puras_de_anio_y_rating():
    year_task = tasks_from_item(_item(1, year="2006è2007"))[0]
    assert decide_year(year_task, 1)[0] == 2007
    assert decide_year(year_task, 5)[0] is None
    assert decide_year(year_task, None)[0] is None
    imdb_task = tasks_from_item(_item(2, imdb={"rating": "60"}))[0]
    assert decide_imdb(imdb_task, "escala 0-100")[0] == 6.0
    assert decide_imdb(imdb_task, "irrecuperable")[0] is None
    assert decide_imdb(imdb_task, "otra") is None


async def test_respuesta_invalida_del_llm_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, imdb={"rating": 84})])
    stage = SemanticMoviesStage(FakeLLM(lambda lines: LLMResponseError("x")), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 1
    assert session.movie_fixes[0]["new_value"] is None


async def test_longitud_incorrecta_marca_no_disponible():
    session = FakeMcpSession(movie_items=[_item(1, imdb={"rating": 84}), _item(2, imdb={"rating": 60})])
    stage = SemanticMoviesStage(FakeLLM(lambda lines: ["escala 0-100"]), Settings())
    result = await stage.run(session, "run_1")
    assert result.fallback_null == 2
