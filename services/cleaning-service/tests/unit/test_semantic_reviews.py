import asyncio

from app.config import Settings
from app.llm.prompts import build_reviews_prompt
from app.pipeline.semantic_reviews import SemanticReviewsStage, parse_decision
from tests.fakes import FakeLLM, FakeMcpSession


def _unrated(n: int, comment: str) -> dict:
    return {"id": f"{n:024x}", "movie_title": "Heat", "comment": comment}


def _rate(items):
    out = []
    for item in items:
        text = item["comment"].lower()
        if "loved" in text:
            out.append({"id": item["id"], "action": "infer_rating", "rating": 5, "justification": "Elogio claro."})
        elif "terrible" in text:
            out.append({"id": item["id"], "action": "infer_rating", "rating": 1, "justification": "Rechazo fuerte."})
        else:
            out.append({"id": item["id"], "action": "remove_review", "rating": None, "justification": "Sin opinión."})
    return out


def test_valida_decisiones_del_modelo():
    assert parse_decision({"action": "infer_rating", "rating": 4, "justification": "x"}).rating == 4
    assert parse_decision({"action": "infer_rating", "rating": 6, "justification": "x"}) is None
    assert parse_decision({"action": "infer_rating", "rating": 4.5, "justification": "x"}) is None
    assert parse_decision({"action": "infer_rating", "rating": True, "justification": "x"}) is None
    assert parse_decision({"action": "remove_review", "rating": None, "justification": ""}).action == "remove_review"
    assert parse_decision({"action": "otra"}) is None
    assert parse_decision(None) is None


def test_prompt_usa_ids_locales_y_recorta_comentarios():
    prompt = build_reviews_prompt([("1", "Heat", "  Great\n movie " + "x" * 900)])
    items = prompt.split("Items:\n", 1)[1]
    assert '"id": "1"' in items and "Great movie" in items
    assert len(items) < 700


async def test_infere_con_cache_y_justificacion_del_modelo():
    session = FakeMcpSession(
        unrated=[_unrated(1, "Loved it!"), _unrated(2, "  loved   IT! "), _unrated(3, "asdf"), _unrated(4, "Terrible movie")]
    )
    llm = FakeLLM(_rate)
    result = await SemanticReviewsStage(llm, Settings(llm_batch_size=10)).run(session, "run_1")

    assert (result.reviews, result.inferred, result.removed, result.cache_hits) == (4, 3, 1, 1)
    sent = [item["comment"] for prompt in llm.prompts for item in prompt]
    assert sum("loved" in c.lower() for c in sent) == 1
    assert all(item["id"].isdigit() for prompt in llm.prompts for item in prompt)
    by_id = {d["review_id"]: d for d in session.review_decisions}
    assert by_id[f"{2:024x}"]["rating"] == 5
    assert by_id[f"{2:024x}"]["justification"] == "Elogio claro."
    assert by_id[f"{3:024x}"]["action"] == "remove_review"


async def test_comentarios_sin_opinion_o_vacios_no_van_al_llm():
    session = FakeMcpSession(
        unrated=[_unrated(1, "Loved it"), _unrated(2, " N/A "), _unrated(3, "ok"), _unrated(4, "")]
    )
    llm = FakeLLM(_rate)
    result = await SemanticReviewsStage(llm, Settings()).run(session, "run_1")

    sent = [item["comment"] for prompt in llm.prompts for item in prompt]
    assert sent == ["Loved it"]
    assert (result.reviews, result.inferred, result.removed) == (4, 1, 3)
    by_id = {d["review_id"]: d for d in session.review_decisions}
    for n in (2, 3, 4):
        assert by_id[f"{n:024x}"]["action"] == "remove_review"
        assert by_id[f"{n:024x}"]["anomaly_type"] == "spam_review"


async def test_acepta_respuesta_envuelta_en_objeto():
    session = FakeMcpSession(unrated=[_unrated(1, "Loved it")])
    llm = FakeLLM(lambda items: {"decisions": _rate(items)})
    result = await SemanticReviewsStage(llm, Settings()).run(session, "run_1")
    assert result.inferred == 1


async def test_reintenta_items_invalidos_y_elimina_si_se_agotan():
    session = FakeMcpSession(unrated=[_unrated(1, "Loved it"), _unrated(2, "Meh?")])
    calls = {"n": 0}

    def responder(items):
        calls["n"] += 1
        return [
            {"id": i["id"], "action": "infer_rating", "rating": 5 if "Loved" in i["comment"] else 9, "justification": "x"}
            for i in items
        ]

    result = await SemanticReviewsStage(FakeLLM(responder), Settings(llm_max_retries=2)).run(session, "run_1")
    assert calls["n"] == 3
    by_id = {d["review_id"]: d for d in session.review_decisions}
    assert by_id[f"{1:024x}"]["rating"] == 5
    assert by_id[f"{2:024x}"]["action"] == "remove_review"
    assert "3 intentos" in by_id[f"{2:024x}"]["justification"]
    assert result.removed == 1


async def test_lotes_concurrentes_respetan_el_limite():
    in_flight = {"now": 0, "max": 0}

    class _SlowLLM(FakeLLM):
        async def generate_json(self, prompt):
            in_flight["now"] += 1
            in_flight["max"] = max(in_flight["max"], in_flight["now"])
            await asyncio.sleep(0.01)
            in_flight["now"] -= 1
            return await super().generate_json(prompt)

    session = FakeMcpSession(unrated=[_unrated(n, f"Loved it {n}") for n in range(1, 41)], page_size=100)
    settings = Settings(llm_batch_size=5, llm_concurrency=3)
    result = await SemanticReviewsStage(_SlowLLM(_rate), settings).run(session, "run_1")
    assert result.inferred == 40 and result.llm_calls == 8
    assert in_flight["max"] == 3


async def test_ventana_agrupa_paginas_y_escribe_por_pagina_mcp():
    import app.pipeline.semantic_reviews as module

    session = FakeMcpSession(unrated=[_unrated(n, f"Loved it {n}") for n in range(1, 13)], page_size=3)
    applied_sizes: list[int] = []
    original = session.apply_review_inferences

    async def spy(run_id, model, decisions):
        applied_sizes.append(len(decisions))
        return await original(run_id, model, decisions)

    session.apply_review_inferences = spy
    old_window = module.REVIEW_WINDOW
    module.REVIEW_WINDOW = 6
    try:
        llm = FakeLLM(_rate)
        result = await SemanticReviewsStage(llm, Settings(llm_batch_size=25, mcp_batch_size=4)).run(session, "run_1")
    finally:
        module.REVIEW_WINDOW = old_window
    assert result.inferred == 12
    assert [len(prompt) for prompt in llm.prompts] == [6, 6]
    assert all(size <= 4 for size in applied_sizes) and sum(applied_sizes) == 12
