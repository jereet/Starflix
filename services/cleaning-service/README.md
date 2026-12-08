# cleaning-service

Microservicio de curación idempotente del dataset de Starflix. Combina reglas determinísticas, inferencia con Gemma 4 (API de Gemini) a través de `Repository MCP` y registro de auditoría consultable en `/audit`.

- **Puerto interno:** `3004` (`backend_net`). Expone `GET /health` (con el estado de la curación) y `GET /internal/audit/summary` y `GET /internal/audit/entries`.
- **Pipeline:**
  - normalización y deduplicación de películas;
  - saneamiento de reseñas y consolidación de votos;
  - años ambiguos de películas y ratings nulos con LLM;
  - índices post-curación y publicación de `catalog.cleaned`.
- **Arranque en caliente:** si `system_state` ya está en `done`, no reprocesa ni republica.

## Ejecución

Se levanta con el resto del sistema mediante `docker compose up --build`. La inferencia usa `gemma-4-26b-a4b-it` de la API de Gemini y necesita `GEMINI_API_KEY` en el `.env` de la raíz del repositorio (se entrega aparte; ver `.env.example`). Sin clave, la curación aplica las fases determinísticas y queda en `degraded`.

```bash
cd services/cleaning-service
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest            # pruebas unitarias
```

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre los componentes internos y los límites de red.
- Ver [docs/decisiones-de-diseno.md](docs/decisiones-de-diseno.md) para detalles sobre las decisiones de diseño (D1–D13).
- Ver [docs/flujo-curacion.md](docs/flujo-curacion.md) para detalles sobre las fases y las reglas por anomalía.
- Ver [docs/integracion-mcp-llm.md](docs/integracion-mcp-llm.md) para detalles sobre el uso de `Repository MCP` y el LLM.
- Ver [docs/ciclo-de-vida.md](docs/ciclo-de-vida.md) para detalles sobre los arranques en frío y en caliente, el modo degradado y los índices.
- Ver [docs/proveedor-llm.md](docs/proveedor-llm.md) para detalles sobre el proveedor de LLM, su configuración y las mediciones.
- Ver [docs/contratos.md](docs/contratos.md) para detalles sobre las rutas HTTP y el evento `catalog.cleaned`.
- Ver [docs/pruebas.md](docs/pruebas.md) para detalles sobre la estrategia y los comandos de prueba.
- Ver [docs/README.md](../../docs/README.md) para detalles sobre la arquitectura general del sistema.
