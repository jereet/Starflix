import json

import pytest

from app.clients.repository_graphql import CurationState
from app.config import Settings
from app.llm.base import LLMUnavailableError
from app.pipeline.coordinator import CurationCoordinator
from tests.fakes import FakeLLM, FakeMcpConnector, FakeMcpSession, FakePublisher, FakeRepository, oid


def _repo() -> FakeRepository:
    movies = [
        {"_id": {"$oid": oid(1)}, "title": " Heat ", "year": "1995", "imdb": {"rating": 8.2, "votes": 1}},
        {"_id": {"$oid": oid(2)}, "title": "Heat", "year": 1995, "imdb": {"rating": 8.2, "votes": 9}, "plot": "p"},
    ]
    reviews = [
        {
            "_id": {"$oid": oid(100)},
            "movie_id": {"$oid": oid(2)},
            "user_id": "usr_0001",
            "rating": "4",
            "comment": "Great",
            "date": {"$date": "2024-01-01T00:00:00Z"},
        },
        {
            "_id": {"$oid": oid(101)},
            "movie_id": {"$oid": oid(1)},
            "user_id": "usr_0002",
            "rating": 3,
            "comment": "Fine",
            "date": {"$date": "2024-01-01T00:00:00Z"},
        },
    ]
    return FakeRepository(movies=movies, reviews=reviews)


def _coordinator(repo, llm=None, session=None, **overrides):
    settings = Settings(degraded_retry_interval_s=5, llm_ready_timeout_s=0, **overrides)
    llm = llm or FakeLLM(lambda items: [])
    publisher = FakePublisher()
    coord = CurationCoordinator(
        settings, repo, FakeMcpConnector(session or FakeMcpSession()), llm, publisher
    )
    return coord, publisher


async def test_arranque_en_frio_cura_indexa_y_publica():
    repo = _repo()
    coord, publisher = _coordinator(repo)
    await coord.run()

    assert repo.state.status == "done"
    assert repo.state.data_version == coord.snapshot.run_id
    assert oid(1) in repo.quarantine
    assert set(repo.reviews) == {oid(100), oid(101)}
    assert repo.reviews[oid(100)]["rating"] == 4
    # La reseña de la copia en cuarentena se reasigna a la canónica (D2).
    assert repo.reviews[oid(101)]["movie_id"] == {"$oid": oid(2)}
    assert repo.index_calls == 1 and repo.materialize_calls == 1

    statuses = [update["status"] for update in repo.state_updates]
    assert statuses[0] == "running" and statuses[-1] == "done"
    assert len(publisher.published) == 1
    message_id, body = publisher.published[0]
    payload = json.loads(body)["payload"]
    assert message_id == f"catalog.cleaned:{coord.snapshot.run_id}"
    assert payload["status"] == "done" and payload["metrics"]["duplicates"]["quarantined"] == 1


async def test_arranque_en_caliente_no_reprocesa_ni_publica():
    repo = _repo()
    repo.state = CurationState("done", "a", "b", {"runId": "run_x"}, "run_x")
    coord, publisher = _coordinator(repo)
    await coord.run()

    assert repo.state_updates == []
    assert publisher.published == []
    assert repo.index_calls == 1
    assert coord.snapshot.status == "done" and coord.snapshot.data_version == "run_x"
    assert repo.movies[oid(1)]["year"] == "1995"


class _FlakyLLM(FakeLLM):
    def __init__(self, failures: int) -> None:
        super().__init__(lambda items: [])
        self.failures = failures

    async def ensure_ready(self, timeout_s):
        self.ready_calls += 1
        if self.failures > 0:
            self.failures -= 1
            raise LLMUnavailableError("modelo no descargado")


async def test_llm_caido_pasa_a_degraded_sin_publicar_y_se_recupera(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr("app.pipeline.coordinator.asyncio.sleep", fake_sleep)
    repo = _repo()
    llm = _FlakyLLM(failures=2)
    coord, publisher = _coordinator(repo, llm=llm)
    await coord.run()

    statuses = [update["status"] for update in repo.state_updates]
    assert "degraded" in statuses
    assert statuses[-1] == "done"
    first_degraded = statuses.index("degraded")
    assert "done" not in statuses[:first_degraded]
    assert len(publisher.published) == 1
    assert sleeps == [5, 5]
    degraded_update = repo.state_updates[first_degraded]
    assert "LLM no disponible" in degraded_update["metrics"]["degradedReason"]
    run_ids = {u["metrics"]["runId"] for u in repo.state_updates if u.get("metrics")}
    assert len(run_ids) == 1


async def test_conflicto_de_indices_reconsolida_una_vez():
    repo = _repo()
    repo.fail_indexes_with_conflict = 1
    coord, publisher = _coordinator(repo)
    await coord.run()
    assert repo.index_calls == 2
    assert repo.state.status == "done"


async def test_conflicto_persistente_degrada_sin_marcar_done(monkeypatch):
    calls = {"n": 0}

    async def fake_sleep(_seconds):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("cortar bucle")

    monkeypatch.setattr("app.pipeline.coordinator.asyncio.sleep", fake_sleep)
    repo = _repo()
    repo.fail_indexes_with_conflict = 10
    coord, publisher = _coordinator(repo)
    with pytest.raises(RuntimeError):
        await coord.run()
    assert all(update["status"] != "done" for update in repo.state_updates)
    assert publisher.published == []
    assert coord.snapshot.status == "degraded"
