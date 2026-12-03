<<<<<<< HEAD
# cleaning-service

Pipeline de curación del dataset: normaliza, deduplica, infiere ratings con LLM y registra cada corrección para auditoría.

## Stack

Python 3.12 + FastAPI, sobre `services/shared`. `pandas` para el procesamiento y `LLMProvider` para la inferencia.

## Responsabilidad

- Adquirir un lock con heartbeat y detectar arranque en frío o caliente por `dataVersion`.
- Normalizar películas: título, año, duración, géneros y rating de IMDb.
- Deduplicar por `(título normalizado, año)` y mover duplicados a `movies_quarantine`.
- Saneizar reseñas: spam, fechas dispares, huérfanas y votos duplicados.
- Inferir ratings faltantes con el LLM y degradar a pendiente si falla.
- Registrar cada corrección en `audit_logs` y consolidar métricas en `system_state`.
- Publicar `catalog.cleaned` y `state.changed`.

## Endpoints internos

| Método | Ruta |
|---|---|
| GET | `/internal/audit/summary` |
| GET | `/internal/audit/entries?type&page&limit` |
| GET | `/health` |

## Datos

- Escribe `movies`, `reviews`, `audit_logs`, `system_state` y `movies_quarantine`.
- Los documentos llevan `curationVersion` para no reprocesarse.

## Dependencias

- `mongodb`, `rabbitmq` y el contenedor `ollama` (o un proveedor `openai-compatible`).

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/data-curation/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D6 y D7.
=======
# cleaning-service

Pipeline de curación del dataset: normaliza, deduplica, infiere ratings con LLM y registra cada corrección para auditoría.

## Stack

Lenguaje, framework y librerías de procesamiento a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`). Implementa su propio adaptador de proveedor LLM configurable por entorno (`ollama` y `openai-compatible`).

## Responsabilidad

- Adquirir un lock con heartbeat y detectar arranque en frío o caliente por `dataVersion`.
- Normalizar películas: título, año, duración, géneros y rating de IMDb.
- Deduplicar por `(título normalizado, año)` y mover duplicados a `movies_quarantine`.
- Saneizar reseñas: spam, fechas dispares, huérfanas y votos duplicados.
- Inferir ratings faltantes con el LLM y degradar a pendiente si falla.
- Registrar cada corrección en `audit_logs` y consolidar métricas en `system_state`.
- Publicar `catalog.cleaned` y `state.changed`.

## Endpoints internos

| Método | Ruta |
|---|---|
| GET | `/internal/audit/summary` |
| GET | `/internal/audit/entries?type&page&limit` |
| GET | `/health` |

## Datos

- Escribe `movies`, `reviews`, `audit_logs`, `system_state` y `movies_quarantine`.
- Los documentos llevan `curationVersion` para no reprocesarse.

## Dependencias

- `mongodb`, `rabbitmq` y el contenedor `ollama` (o un proveedor `openai-compatible`).

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/data-curation/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisiones D6 y D7.
>>>>>>> origin/main
