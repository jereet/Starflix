"""Publicación de `catalog.cleaned` en el exchange `starflix.events`."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Protocol

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message

from app.config import Settings

logger = logging.getLogger(__name__)

EVENT_CATALOG_CLEANED = "catalog.cleaned"
QUEUE_CATALOG_CLEANED = "catalog.cleaned"
ENVELOPE_VERSION = 1


def build_catalog_cleaned_envelope(
    *,
    data_version: str,
    run_id: str,
    started_at: str | None,
    finished_at: str,
    metrics: dict[str, Any],
    occurred_at: str | None = None,
) -> tuple[str, bytes]:
    """Sobre v1 de `catalog.cleaned` con payload en snake_case (ver contratos.md)."""
    envelope = {
        "version": ENVELOPE_VERSION,
        "type": EVENT_CATALOG_CLEANED,
        "occurredAt": occurred_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "payload": {
            "status": "done",
            "data_version": data_version,
            "run_id": run_id,
            "started_at": started_at,
            "finished_at": finished_at,
            "metrics": metrics,
        },
    }
    message_id = f"{EVENT_CATALOG_CLEANED}:{data_version}"
    body = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return message_id, body


class EventPublisher(Protocol):
    async def publish_catalog_cleaned(self, message_id: str, body: bytes) -> None: ...


class AMQPEventPublisher:
    """Publica con mensajes persistentes y *publisher confirms*, reintentando hasta lograrlo.

    El estado `done` ya está persistido cuando se publica: si RabbitMQ no está disponible,
    se reintenta en segundo plano sin bloquear la API ni revertir la curación.
    """

    def __init__(self, settings: Settings) -> None:
        self._url = settings.rabbitmq_url
        self._exchange = settings.rabbitmq_exchange
        self._retry_s = settings.rabbitmq_reconnect_ms / 1000.0
        self._timeout_s = settings.rabbitmq_publish_timeout_ms / 1000.0

    async def publish_catalog_cleaned(self, message_id: str, body: bytes) -> None:
        attempt = 0
        while True:
            attempt += 1
            try:
                await asyncio.wait_for(self._publish_once(message_id, body), self._timeout_s)
                logger.info("Evento catalog.cleaned publicado (message_id=%s)", message_id)
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "No se pudo publicar catalog.cleaned (intento %d): %s; reintento en %.1f s",
                    attempt,
                    exc,
                    self._retry_s,
                )
                await asyncio.sleep(self._retry_s)

    async def _publish_once(self, message_id: str, body: bytes) -> None:
        connection = await aio_pika.connect(self._url)
        async with connection:
            channel = await connection.channel(publisher_confirms=True)
            exchange = await channel.declare_exchange(
                self._exchange, ExchangeType.TOPIC, durable=True
            )
            # Declaración idempotente de la cola durable del contrato, igual que los consumidores,
            # para que el evento no se pierda si recommendation-service todavía no se conectó.
            queue = await channel.declare_queue(QUEUE_CATALOG_CLEANED, durable=True)
            await queue.bind(exchange, routing_key=EVENT_CATALOG_CLEANED)
            await exchange.publish(
                Message(
                    body=body,
                    delivery_mode=DeliveryMode.PERSISTENT,
                    content_type="application/json",
                    message_id=message_id,
                ),
                routing_key=EVENT_CATALOG_CLEANED,
            )
