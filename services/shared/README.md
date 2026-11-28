# services/shared

Librería común importada por todos los microservicios backend. No es un servicio desplegable: no tiene contenedor propio ni puerto.

## Responsabilidad

- Configuración por variables de entorno.
- Conexión y utilidades de MongoDB.
- Conexión a RabbitMQ y declaración idempotente de la topología.
- Logging estructurado.
- Manejo uniforme de errores.
- Utilidades de fecha y utilidades comunes.

## Topología de RabbitMQ

- Exchange: `starflix.events` (topic, durable).
- Colas: `interactions`, `interactions.dlq`, `recommendation.refresh`, `state.changed`.
- Mensajes persistentes (`delivery_mode=2`) con `messageId` para idempotencia.

## Consumidores

Todos los servicios de `services/` excepto el frontend.

## Pruebas

```bash
pytest services/shared
```

## Documentación relacionada

- `openspec/changes/build-starflix-platform/design.md` — decisiones D3, D4 y D10.
