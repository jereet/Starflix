from datetime import datetime
import json

import httpx
import pytest

from app.clients.messaging import (
    EVENT_RECOMMENDATIONS_READY,
    SUPPORTED_ENVELOPE_VERSION,
    EnvelopeValidationError,
    build_recommendations_ready_envelope,
    parse_catalog_cleaned_envelope,
)
from app.clients.repository import GraphQLRepositoryClient
from app.config import Settings


def test_parse_catalog_cleaned_envelope_accepts_valid_variants() -> None:
    raw = json.dumps(
        {
            "version": 1,
            "type": "catalog.cleaned",
            "occurredAt": "2026-12-08T12:00:00Z",
            "payload": {"dataVersion": "curated-2026", "status": "done"},
        }
    ).encode("utf-8")
    ev = parse_catalog_cleaned_envelope(raw)
    assert ev.data_version == "curated-2026"
    assert ev.status == "done"
    assert ev.occurred_at == "2026-12-08T12:00:00Z"

    raw_snake = json.dumps(
        {
            "version": 1,
            "type": "catalog.cleaned",
            "occurredAt": "2026-12-08T12:00:00Z",
            "payload": {"data_version": "v2"},
        }
    ).encode("utf-8")
    assert parse_catalog_cleaned_envelope(raw_snake).data_version == "v2"


@pytest.mark.parametrize(
    "bad_body",
    [
        b"no-es-json",
        b'{"version":2,"type":"catalog.cleaned","occurredAt":"2026-12-08T12:00:00Z","payload":{}}',
        b'{"version":1,"type":"interaction.created","occurredAt":"2026-12-08T12:00:00Z","payload":{}}',
        b'{"version":1,"type":"catalog.cleaned","occurredAt":"fecha-invalida","payload":{}}',
        b'{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-08T12:00:00Z","payload":"invalido"}',
    ],
)
def test_parse_catalog_cleaned_envelope_rejects_malformed(bad_body: bytes) -> None:
    with pytest.raises(EnvelopeValidationError):
        parse_catalog_cleaned_envelope(bad_body)


def test_build_recommendations_ready_envelope_matches_gateway_parser() -> None:
    msg_id, raw = build_recommendations_ready_envelope("rec-v1", "curated-v1")
    assert msg_id.startswith("rec-ready-")

    decoded = json.loads(raw.decode("utf-8"))
    assert decoded["version"] == SUPPORTED_ENVELOPE_VERSION
    assert decoded["type"] == EVENT_RECOMMENDATIONS_READY
    assert decoded["occurredAt"].endswith("Z")
    datetime.fromisoformat(decoded["occurredAt"].replace("Z", "+00:00"))
    assert decoded["payload"] == {
        "version": "rec-v1",
        "dataVersion": "curated-v1",
    }


async def test_graphql_repository_client_sweeps_cursors_across_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        query = body["query"]
        variables = body.get("variables") or {}

        if "systemState" in query:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "systemState": {
                            "curation": {"status": "done"},
                            "dataVersion": "v-clean",
                        }
                    }
                },
            )

        if "moviesCursor" in query:
            after = variables.get("afterId")
            if after is None:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "moviesCursor": {
                                "items": [
                                    {
                                        "id": f"{1:024x}",
                                        "title": "Movie One",
                                        "year": 1999,
                                        "runtime": 136,
                                        "genres": ["Sci-Fi"],
                                        "directors": ["Wachowski"],
                                        "cast": ["Keanu Reeves"],
                                        "writers": ["Wachowski"],
                                        "plot": "Virtual reality rebellion.",
                                        "fullplot": "Extended virtual reality plot.",
                                        "poster": "https://example.com/1.jpg",
                                        "imdb": {"rating": 8.7, "votes": 1500000},
                                        "released": "1999-03-31T00:00:00Z",
                                        "rated": "R",
                                    }
                                ],
                                "nextCursor": f"{1:024x}",
                                "hasMore": True,
                            }
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "data": {
                        "moviesCursor": {
                            "items": [
                                {
                                    "id": f"{2:024x}",
                                    "title": "Movie Two",
                                    "year": 2003,
                                    "runtime": 138,
                                    "genres": ["Sci-Fi", "Action"],
                                    "directors": ["Wachowski"],
                                    "cast": ["Keanu Reeves"],
                                    "writers": [],
                                    "plot": "Second chapter.",
                                    "fullplot": None,
                                    "poster": None,
                                    "imdb": None,
                                    "released": None,
                                    "rated": None,
                                }
                            ],
                            "nextCursor": None,
                            "hasMore": False,
                        }
                    }
                },
            )

        if "reviewsCursor" in query:
            after = variables.get("afterId")
            if after is None:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "reviewsCursor": {
                                "items": [
                                    {
                                        "id": f"{10:024x}",
                                        "movieId": f"{1:024x}",
                                        "userId": "usr_0001",
                                        "rating": 5,
                                        "comment": "Masterpiece!",
                                    }
                                ],
                                "nextCursor": f"{10:024x}",
                                "hasMore": True,
                            }
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "data": {
                        "reviewsCursor": {
                            "items": [
                                {
                                    "id": f"{11:024x}",
                                    "movieId": f"{2:024x}",
                                    "userId": "usr_0001",
                                    "rating": 4,
                                    "comment": "",
                                }
                            ],
                            "nextCursor": None,
                            "hasMore": False,
                        }
                    }
                },
            )

        return httpx.Response(400, json={"errors": [{"message": "Unknown query"}]})

    transport = httpx.MockTransport(handler)
    cfg = Settings(
        repository_url="http://repository:8000",
        repository_movies_batch_size=1,
        repository_reviews_batch_size=1,
    )
    async with httpx.AsyncClient(transport=transport) as http_client:
        repo = GraphQLRepositoryClient(cfg, http_client=http_client)
        state = await repo.fetch_system_state()
        assert state.curation_status == "done"
        assert state.data_version == "v-clean"

        movies = await repo.fetch_all_movies()
        assert len(movies) == 2
        assert movies[0].summary.title == "Movie One"
        assert movies[0].writers == ("Wachowski",)

        reviews = await repo.fetch_all_reviews()
        assert len(reviews) == 2
        assert reviews[0].rating == 5
        assert reviews[0].comment == "Masterpiece!"
