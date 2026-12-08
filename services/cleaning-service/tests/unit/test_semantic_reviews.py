from app.config import Settings
from app.pipeline.semantic_reviews import SemanticReviewsStage, parse_decision
from tests.fakes import FakeLLM, FakeMcpSession


def _unrated(n: int, comment: str) -> dict:
    return {"id": f"{n:024x}", "movie_title": "Heat", "comment": comment}


def test_valida_decisiones_del_modelo():
    assert parse_decision({"action": "infer_rating", "rating": 4, "confidence": 0.9, "justification": "x"}).rating == 4
    assert parse_decision({"action": "infer_rating", "rating": 6, "confidence": 0.9, "justification": "x"}) is None
    assert parse_decision({"action": "infer_rating", "rating": 4.5, "confidence": 1, "justification": "x"}) is None
    assert parse_decision({"action": "infer_rating", "rating": True, "confidence": 1, "justification": "x"}) is None
    removal = parse_decision({"action": "remove_review", "rating": None, "confidence": 2, "justification": ""})
    assert removal.action == "remove_review" and removal.confidence is None
    assert parse_decision({"action": "otra"}) is None


async def test_infere_con_cache_por_comentario():
    session = FakeMcpSession(
        unrated=[
            _unrated(1, "Loved it!"),
            _unrated(2, "  loved   IT! "),
            _unrated(3, "asdf"),
            _unrated(4, "Terrible movie"),
        ]
    )

    def responder(items):
        out = []
        for item in items:
            comment = item["comment"].lower()
            if "loved" in comment:
                out.append({"id": item["id"], "action": "infer_rating", "rating": 5, "confidence": 0.9, "justification": "Elogio"})
            elif "terrible" in comment:
                out.append({"id": item["id"], "action": "infer_rating", "rating": 1, "confidence": 0.9, "justification": "Crítica"})
            else:
                out.append({"id": item["id"], "action": "remove_review", "rating": None, "confidence": 0.8, "justification": "Sin opinión"})
        return out

    llm = FakeLLM(responder)
    result = await SemanticReviewsStage(llm, Settings(llm_batch_size=10)).run(session, "run_1")

    assert (result.reviews, result.inferred, result.removed) == (4, 3, 1)
    assert result.cache_hits == 1
    sent_comments = [i["comment"] for prompt in llm.prompts for i in prompt]
    assert sum("loved" in c.lower() for c in sent_comments) == 1
    by_id = {d["review_id"]: d for d in session.review_decisions}
    assert by_id[f"{2:024x}"]["rating"] == 5
    assert by_id[f"{3:024x}"]["action"] == "remove_review"
    assert all(d["anomaly_type"] == "llm_rating_inference" for d in session.review_decisions)


async def test_reintenta_items_invalidos_y_elimina_si_se_agotan():
    session = FakeMcpSession(unrated=[_unrated(1, "Great"), _unrated(2, "Meh?")])
    calls = {"n": 0}

    def responder(items):
        calls["n"] += 1
        out = []
        for item in items:
            if item["comment"] == "Great":
                out.append({"id": item["id"], "action": "infer_rating", "rating": 5, "confidence": 1, "justification": "ok"})
            else:
                out.append({"id": item["id"], "action": "infer_rating", "rating": 9, "confidence": 1, "justification": "mal"})
        return out

    result = await SemanticReviewsStage(FakeLLM(responder), Settings(llm_max_retries=2)).run(session, "run_1")
    assert calls["n"] == 3
    by_id = {d["review_id"]: d for d in session.review_decisions}
    assert by_id[f"{1:024x}"]["rating"] == 5
    assert by_id[f"{2:024x}"]["action"] == "remove_review"
    assert "3 intentos" in by_id[f"{2:024x}"]["justification"]
    assert result.removed == 1
