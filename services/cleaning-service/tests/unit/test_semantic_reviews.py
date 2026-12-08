from app.config import Settings
from app.llm.prompts import render_reviews, reviews_schema
from app.pipeline.semantic_reviews import SemanticReviewsStage, label_to_decision
from tests.fakes import FakeLLM, FakeMcpSession


def _unrated(n: int, comment: str) -> dict:
    return {"id": f"{n:024x}", "movie_title": "Heat", "comment": comment}


def _labeler(lines):
    out = []
    for line in lines:
        text = line.lower()
        if "loved" in text:
            out.append("muy positiva")
        elif "terrible" in text:
            out.append("muy negativa")
        elif "fine" in text:
            out.append("mixta")
        else:
            out.append("sin opinión")
    return out


def test_etiquetas_se_mapean_a_calificaciones():
    assert label_to_decision("muy positiva").rating == 5
    assert label_to_decision("positiva").rating == 4
    assert label_to_decision("mixta").rating == 3
    assert label_to_decision("negativa").rating == 2
    assert label_to_decision("muy negativa").rating == 1
    removal = label_to_decision("sin opinión")
    assert removal.action == "remove_review" and removal.rating is None
    assert "«positiva»" in label_to_decision("positiva").justification
    assert label_to_decision("excelente") is None
    assert label_to_decision(4) is None


def test_schema_fuerza_longitud_exacta_y_prompt_compacto():
    schema = reviews_schema(3)
    labels = schema["properties"]["labels"]
    assert (labels["minItems"], labels["maxItems"]) == (3, 3)
    assert "sin opinión" in labels["items"]["enum"]
    prompt = render_reviews([{"movie_title": "Heat", "comment": "  Great\n movie " + "x" * 500}])
    assert prompt.startswith("Reviews:\n1. [Heat] Great movie")
    assert len(prompt.splitlines()[1]) < 430


async def test_infere_con_cache_por_comentario():
    session = FakeMcpSession(
        unrated=[
            _unrated(1, "Loved it!"),
            _unrated(2, "  loved   IT! "),
            _unrated(3, "asdf"),
            _unrated(4, "Terrible movie"),
        ]
    )
    llm = FakeLLM(_labeler)
    result = await SemanticReviewsStage(llm, Settings(llm_batch_size=10)).run(session, "run_1")

    assert (result.reviews, result.inferred, result.removed) == (4, 3, 1)
    assert result.cache_hits == 1
    sent = [line for prompt in llm.prompts for line in prompt]
    assert sum("loved" in line.lower() for line in sent) == 1
    by_id = {d["review_id"]: d for d in session.review_decisions}
    assert by_id[f"{2:024x}"]["rating"] == 5
    assert by_id[f"{4:024x}"]["rating"] == 1
    assert by_id[f"{3:024x}"]["action"] == "remove_review"
    assert all(d["anomaly_type"] == "llm_rating_inference" for d in session.review_decisions)


async def test_reintenta_lotes_invalidos_y_elimina_si_se_agotan():
    session = FakeMcpSession(unrated=[_unrated(1, "Loved it"), _unrated(2, "Meh?")])
    calls = {"n": 0}

    def responder(lines):
        calls["n"] += 1
        return ["muy positiva" if "Loved" in line else "excelente" for line in lines]

    result = await SemanticReviewsStage(FakeLLM(responder), Settings(llm_max_retries=2)).run(session, "run_1")
    assert calls["n"] == 3
    by_id = {d["review_id"]: d for d in session.review_decisions}
    assert by_id[f"{1:024x}"]["rating"] == 5
    assert by_id[f"{2:024x}"]["action"] == "remove_review"
    assert "3 intentos" in by_id[f"{2:024x}"]["justification"]
    assert result.removed == 1


async def test_respuesta_con_longitud_incorrecta_se_reintenta():
    session = FakeMcpSession(unrated=[_unrated(1, "Loved it"), _unrated(2, "Terrible")])
    answers = iter([["muy positiva"], ["muy positiva", "muy negativa"]])
    result = await SemanticReviewsStage(FakeLLM(lambda lines: next(answers)), Settings()).run(session, "run_1")
    assert (result.inferred, result.llm_calls) == (2, 2)


async def test_lotes_concurrentes_respetan_el_limite():
    import asyncio

    in_flight = {"now": 0, "max": 0}

    class _SlowLLM(FakeLLM):
        async def generate_json(self, system, user, schema):
            in_flight["now"] += 1
            in_flight["max"] = max(in_flight["max"], in_flight["now"])
            await asyncio.sleep(0.01)
            in_flight["now"] -= 1
            return await super().generate_json(system, user, schema)

    session = FakeMcpSession(unrated=[_unrated(n, f"Loved it {n}") for n in range(1, 41)], page_size=100)
    settings = Settings(llm_batch_size=5, llm_concurrency=3)
    result = await SemanticReviewsStage(_SlowLLM(_labeler), settings).run(session, "run_1")
    assert result.inferred == 40 and result.llm_calls == 8
    assert in_flight["max"] == 3
