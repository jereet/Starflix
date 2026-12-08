import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from typing import Protocol
import uuid

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import AbstractIncomingMessage

from app.config import Settings
from app.schemas import RabbitMQConnectionStatus

logger = logging.getLogger(__name__)

SUPPORTED_ENVELOPE_VERSION = 1
EVENT_CATALOG_CLEANED = "catalog.cleaned"
EVENT_RECOMMENDATIONS_READY = "recommendations.ready"
QUEUE_CATALOG_CLEANED = "catalog.cleaned"
QUEUE_RECOMMENDATIONS_READY = "recommendations.ready"


class EnvelopeValidationError(ValueError):
    """Sobre de evento RabbitMQ malformado o con versión/tipo inválido."""


@dataclass(frozen=True)
class CatalogCleanedEvent:
    occurred_at: str
    data_version: str
    status: str = "done"


CatalogCleanedHandler = Callable[[CatalogCleanedEvent], Awaitable[None]]


def parse_catalog_cleaned_envelope(raw_body: bytes) -> CatalogCleanedEvent:
    """Valida el sobre JSON v1 de `catalog.cleaned` según contratos.md y api-gateway."""
    try:
        envelope = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise EnvelopeValidationError(f"JSON de evento inválido: {exc}") from exc

    if not isinstance(envelope, dict):
        raise EnvelopeValidationError("El sobre del evento debe ser un objeto JSON.")

    if envelope.get("version") != SUPPORTED_ENVELOPE_VERSION:
        raise EnvelopeValidationError(
            f"Versión de sobre no soportada: {envelope.get('version')!r}"
        )

    ev_type = str(envelope.get("type") or "").strip()
    if ev_type != EVENT_CATALOG_CLEANED:
        raise EnvelopeValidationError(f"Tipo de evento inesperado: {ev_type!r}")

    occurred_at = str(envelope.get("occurredAt") or "").strip()
    if occurred_at:
        try:
            datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise EnvelopeValidationError(
                f"occurredAt no es ISO-8601 válido ({occurred_at!r})"
            ) from exc
    else:
        occurred_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    payload = envelope.get("payload")
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise EnvelopeValidationError("El campo 'payload' debe ser un objeto JSON.")

    data_version = str(
        payload.get("dataVersion") or payload.get("data_version") or "v1"
    ).strip()
    status = str(payload.get("status") or "done").strip() or "done"

    return CatalogCleanedEvent(
        occurred_at=occurred_at,
        data_version=data_version or "v1",
        status=status,
    )


def build_recommendations_ready_envelope(
    version: str,
    data_version: str,
    occurred_at: str | None = None,
) -> tuple[str, bytes]:
    """
    Construye el sobre JSON v1 de `recommendations.ready` esperado por
    `services/api-gateway/internal/messaging/envelope.go`.
    """
    ts = occurred_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    message_id = f"rec-ready-{uuid.uuid4()}"
    envelope = {
        "version": SUPPORTED_ENVELOPE_VERSION,
        "type": EVENT_RECOMMENDATIONS_READY,
        "occurredAt": ts,
        "payload": {
            "version": version,
            "dataVersion": data_version,
        },
    }
    raw = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return message_id, raw


class MessagingBus(Protocol):
    def status(self) -> RabbitMQConnectionStatus: ...

    async def start(self, on_catalog_cleaned: CatalogCleanedHandler) -> None: ...

    async def publish_recommendations_ready(
        self, version: str, data_version: str
    ) -> None: ...

    async def stop(self) -> None: ...


class AMQPMessagingBus:
    """
    Consumidor de `catalog.cleaned` y publicador de `recommendations.ready` sobre RabbitMQ
    con reconexión automática, deduplicación por `message_id` y reenvío diferido seguro
    si `publish_recommendations_ready` se invoca antes de completarse la conexión inicial.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._status: RabbitMQConnectionStatus = "reconnecting"
        self._handler: CatalogCleanedHandler | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._exchange: aio_pika.abc.AbstractExchange | None = None
        self._pub_lock = asyncio.Lock()
        self._pending_ready: tuple[str, str] | None = None
        self._seen_ids: deque[str] = deque(maxlen=512)

    def status(self) -> RabbitMQConnectionStatus:
        return self._status

    async def start(self, on_catalog_cleaned: CatalogCleanedHandler) -> None:
        self._handler = on_catalog_cleaned
        self._stop_event.clear()
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run_loop(), name="amqp-recommendation-bus")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def publish_recommendations_ready(
        self, version: str, data_version: str
    ) -> None:
        async with self._pub_lock:
            self._pending_ready = (version, data_version)
            await self._flush_pending_ready_locked()

    async def _flush_pending_ready_locked(self) -> None:
        if self._pending_ready is None or self._exchange is None:
            return
        version, data_version = self._pending_ready
        msg_id, raw_body = build_recommendations_ready_envelope(version, data_version)
        msg = Message(
            body=raw_body,
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
            message_id=msg_id,
        )
        try:
            await self._exchange.publish(msg, routing_key=EVENT_RECOMMENDATIONS_READY)
            self._pending_ready = None
            logger.info(
                "Evento recommendations.ready publicado",
                extra={"version": version, "data_version": data_version, "message_id": msg_id},
            )
        except Exception as exc:
            logger.warning("No se pudo publicar recommendations.ready aún (%s); se reintentará.", exc)

    async def _run_loop(self) -> None:
        delay_sec = max(0.1, self._settings.rabbitmq_reconnect_ms / 1000.0)
        while not self._stop_event.is_set():
            try:
                await self._consume_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._status = "reconnecting"
                self._exchange = None
                logger.warning(
                    "Conexión RabbitMQ interrumpida (%s), reintentando en %.1fs",
                    exc,
                    delay_sec,
                )
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=delay_sec)
                except asyncio.TimeoutError:
                    pass

    async def _consume_once(self) -> None:
        connection = await aio_pika.connect(self._settings.rabbitmq_url)
        async with connection:
            channel = await connection.channel(publisher_confirms=True)
            await channel.set_qos(prefetch_count=1)

            exchange = await channel.declare_exchange(
                self._settings.rabbitmq_exchange,
                ExchangeType.TOPIC,
                durable=True,
            )

            cleaned_queue = await channel.declare_queue(QUEUE_CATALOG_CLEANED, durable=True)
            await cleaned_queue.bind(exchange, routing_key=EVENT_CATALOG_CLEANED)

            ready_queue = await channel.declare_queue(QUEUE_RECOMMENDATIONS_READY, durable=True)
            await ready_queue.bind(exchange, routing_key=EVENT_RECOMMENDATIONS_READY)

            async with self._pub_lock:
                self._exchange = exchange
                self._status = "connected"
                await self._flush_pending_ready_locked()

            logger.info(
                "Conectado a RabbitMQ y escuchando cola durable catalog.cleaned",
                extra={"exchange": self._settings.rabbitmq_exchange},
            )

            async with cleaned_queue.iterator() as queue_iter:
                async for incoming in queue_iter:
                    if self._stop_event.is_set():
                        break
                    await self._handle_delivery(incoming)

    async def _handle_delivery(self, incoming: AbstractIncomingMessage) -> None:
        msg_id = (incoming.message_id or "").strip()
        if msg_id and msg_id in self._seen_ids:
            await incoming.ack()
            return

        try:
            event = parse_catalog_cleaned_envelope(incoming.body)
        except EnvelopeValidationError as exc:
            logger.warning("Descartando mensaje catalog.cleaned inválido: %s", exc)
            await incoming.reject(requeue=False)
            return

        if self._handler is None:
            await incoming.nack(requeue=True)
            return

        try:
            await self._handler(event)
        except Exception as exc:
            logger.error("Fallo transitorio procesando catalog.cleaned (%s); reencolando.", exc)
            await asyncio.sleep(1.0)
            await incoming.nack(requeue=True)
            return

        if msg_id:
            self._seen_ids.append(msg_id)
        await incoming.ack()


class MockMessagingBus:
    """Bus AMQP simulado en memoria para tests unitarios y de contrato."""

    def __init__(self) -> None:
        self._handler: CatalogCleanedHandler | None = None
        self.published_ready: list[tuple[str, bytes]] = []
        self._seen_ids: set[str] = set()

    def status(self) -> RabbitMQConnectionStatus:
        return "mock"

    async def start(self, on_catalog_cleaned: CatalogCleanedHandler) -> None:
        self._handler = on_catalog_cleaned

    async def stop(self) -> None:
        self._handler = None

    async def publish_recommendations_ready(
        self, version: str, data_version: str
    ) -> None:
        msg_id, raw = build_recommendations_ready_envelope(version, data_version)
        self.published_ready.append((msg_id, raw))

    async def emit_raw_catalog_cleaned(
        self, raw_body: bytes, message_id: str | None = None
    ) -> bool:
        if message_id and message_id in self._seen_ids:
            return False
        event = parse_catalog_cleaned_envelope(raw_body)
        if self._handler is not None:
            await self._handler(event)
        if message_id:
            self._seen_ids.add(message_id)
        return True
