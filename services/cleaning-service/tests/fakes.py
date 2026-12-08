"""Dobles de prueba en memoria que imitan la semántica de repository."""

import copy
import json
from typing import Any

from app.clients.repository_graphql import CurationState, RawBatch, RepositoryError


def oid(n: int) -> str:
    return f"{n:024x}"


class FakeRepository:
    def __init__(
        self,
        movies: list[dict[str, Any]] | None = None,
        reviews: list[dict[str, Any]] | None = None,
    ) -> None:
        self.movies: dict[str, dict[str, Any]] = {
            m["_id"]["$oid"]: copy.deepcopy(m) for m in movies or []
        }
        self.reviews: dict[str, dict[str, Any]] = {
            r["_id"]["$oid"]: copy.deepcopy(r) for r in reviews or []
        }
        self.quarantine: dict[str, dict[str, Any]] = {}
        self.audits: dict[str, dict[str, Any]] = {}
        self.state = CurationState("pending", None, None, None, None)
        self.state_updates: list[dict[str, Any]] = []
        self.index_calls = 0
        self.materialize_calls = 0
        self.fail_indexes_with_conflict = 0

    async def close(self) -> None:
        return None

    # --- estado ---

    async def get_system_state(self) -> CurationState:
        return self.state

    async def update_curation_state(self, **fields: Any) -> CurationState:
        self.state_updates.append(fields)
        self.state = CurationState(
            status=fields["status"],
            started_at=fields.get("startedAt", self.state.started_at),
            finished_at=fields.get("finishedAt", self.state.finished_at),
            metrics=fields.get("metrics", self.state.metrics),
            data_version=fields.get("dataVersion", self.state.data_version),
        )
        return self.state

    # --- lecturas crudas ---

    @staticmethod
    def _page(store: dict[str, dict[str, Any]], after_id: str | None, limit: int) -> RawBatch:
        keys = sorted(k for k in store if after_id is None or k > after_id)
        page = keys[:limit]
        return RawBatch(
            items=[copy.deepcopy(store[k]) for k in page],
            next_cursor=page[-1] if page else None,
            has_more=len(keys) > limit,
        )

    async def raw_movies_batch(self, after_id, limit, filter=None) -> RawBatch:
        return self._page(self.movies, after_id, limit)

    async def raw_reviews_batch(self, after_id, limit, filter=None) -> RawBatch:
        return self._page(self.reviews, after_id, limit)

    async def quarantined_movies(self, page: int, limit: int) -> dict[str, Any]:
        keys = sorted(self.quarantine)
        chunk = keys[(page - 1) * limit : page * limit]
        return {
            "items": [{"id": k, "raw": copy.deepcopy(self.quarantine[k])} for k in chunk],
            "page": page,
            "totalPages": (len(keys) + limit - 1) // limit,
            "hasNextPage": page * limit < len(keys),
        }

    # --- escrituras ---

    async def bulk_curate_movies(self, patches: list[dict[str, Any]]) -> dict[str, int]:
        for patch in patches:
            doc = self.movies[patch["id"]]
            for key, value in patch.items():
                if key == "id":
                    continue
                if key == "imdb":
                    doc.setdefault("imdb", {}).update(value)
                else:
                    doc[key] = value
        return {"matchedCount": len(patches), "modifiedCount": len(patches)}

    async def quarantine_movies(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        missing = []
        for item in items:
            doc = self.movies.pop(item["id"], None)
            if doc is None:
                if item["id"] not in self.quarantine:
                    missing.append(item["id"])
                continue
            self.quarantine[item["id"]] = {**doc, "_quarantine": item}
        return {"quarantinedCount": len(items) - len(missing), "missingIds": missing}

    async def bulk_curate_reviews(self, patches=None, delete_ids=None) -> dict[str, int]:
        for patch in patches or []:
            doc = self.reviews[patch["id"]]
            for key, value in patch.items():
                if key == "id":
                    continue
                if key == "dateIso":
                    doc["date"] = {"$date": value}
                elif key == "movieId":
                    if value not in self.movies:
                        raise RepositoryError("NOT_FOUND", f"No existe la película {value}")
                    doc["movie_id"] = {"$oid": value}
                else:
                    doc[key] = value
        for review_id in delete_ids or []:
            self.reviews.pop(review_id, None)
        return {"deletedCount": len(delete_ids or [])}

    async def insert_audit_logs(self, entries: list[dict[str, Any]]) -> dict[str, int]:
        for entry in entries:
            key = "|".join(
                [entry["runId"], entry["collection"], entry["documentId"], entry["anomalyType"], entry["field"]]
            )
            stored = copy.deepcopy(entry)
            for field_name in ("before", "after"):
                if isinstance(stored.get(field_name), str):
                    stored[field_name] = json.loads(stored[field_name])
            self.audits[key] = stored
        return {"upsertedCount": len(entries)}

    async def ensure_post_curation_indexes(self) -> list[str]:
        self.index_calls += 1
        if self.fail_indexes_with_conflict > 0:
            self.fail_indexes_with_conflict -= 1
            raise RepositoryError("CONFLICT", "pares duplicados")
        return ["reviews.user_id_1_movie_id_1"]

    async def materialize_users(self) -> int:
        self.materialize_calls += 1
        return 2000

    # --- utilidades de aserción ---

    def audits_of(self, anomaly_type: str) -> list[dict[str, Any]]:
        return [a for a in self.audits.values() if a["anomalyType"] == anomaly_type]


class FakeLLM:
    """LLM determinístico: `responder(items)` recibe los ítems del prompt y devuelve el JSON."""

    def __init__(self, responder, model: str = "fake-llm") -> None:
        self._responder = responder
        self._model = model
        self.prompts: list[list[dict[str, Any]]] = []
        self.ready_calls = 0

    @property
    def model(self) -> str:
        return self._model

    async def ensure_ready(self, timeout_s: float) -> None:
        self.ready_calls += 1

    async def generate_json(self, prompt: str):
        items = json.loads(prompt.split("Items:\n", 1)[1])
        self.prompts.append(items)
        result = self._responder(items)
        if isinstance(result, Exception):
            raise result
        return result

    async def close(self) -> None:
        return None


class FakeMcpSession:
    def __init__(self, movie_items=None, unrated=None, page_size: int = 2) -> None:
        self.movie_items = list(movie_items or [])
        self.unrated = list(unrated or [])
        self.page_size = page_size
        self.movie_fixes: list[dict[str, Any]] = []
        self.review_decisions: list[dict[str, Any]] = []
        self.snapshots = 0

    @staticmethod
    def _page(items, after_id, size, key):
        rest = [i for i in items if after_id is None or i["id"] > after_id]
        page = rest[:size]
        has_more = len(rest) > size
        return {key: page, "next_cursor": page[-1]["id"] if has_more else None, "has_more": has_more}

    async def get_curation_snapshot(self):
        self.snapshots += 1
        return {"curation_status": "running", "movies": {}, "reviews": {}}

    async def get_anomalous_movies_batch(self, after_id, limit):
        return self._page(self.movie_items, after_id, self.page_size, "items")

    async def apply_movie_curation_decisions(self, run_id, model, fixes):
        self.movie_fixes.extend(fixes)
        return {"applied_fixes": len(fixes), "rejected": []}

    async def get_unrated_reviews_batch(self, after_id, limit):
        return self._page(self.unrated, after_id, self.page_size, "items")

    async def apply_review_inferences(self, run_id, model, decisions):
        self.review_decisions.extend(decisions)
        handled = {d["review_id"] for d in decisions}
        self.unrated = [r for r in self.unrated if r["id"] not in handled]
        return {"inferred_count": len(decisions), "rejected": []}


class FakeMcpConnector:
    def __init__(self, session: "FakeMcpSession") -> None:
        self.session = session

    def connect(self):
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _ctx():
            yield self.session

        return _ctx()


class FakePublisher:
    def __init__(self) -> None:
        self.published: list[tuple[str, bytes]] = []

    async def publish_catalog_cleaned(self, message_id: str, body: bytes) -> None:
        self.published.append((message_id, body))
