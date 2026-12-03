<<<<<<< HEAD
# ai-service

Experiencias asistidas por LLM: traducción de contenidos y chat cinéfilo fundamentado en el catálogo.

## Stack

Python 3.12 + FastAPI, sobre `services/shared`. Usa la interfaz `LLMProvider` con adaptadores `ollama` y `openai-compatible`.

## Responsabilidad

- Traducir sinopsis y reseñas preservando nombres propios.
- Cachear traducciones en la colección `translations` por hash de `(texto, idioma, modelo)`.
- Responder consultas del chat con recuperación de películas del catálogo, sin inventar datos.
- Degradar de forma controlada cuando el proveedor LLM no responde.

## Endpoints internos

| Método | Ruta |
|---|---|
| POST | `/internal/ai/translate` |
| POST | `/internal/ai/chat` |
| GET | `/health` |

## Datos

- Lee el catálogo (`movies`, `reviews`).
- Escribe `translations`.

## Configuración

- Proveedor y credenciales por variables de entorno; cambiar de proveedor no requiere tocar código.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/ai-experience/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D7.
=======
# ai-service

Experiencias asistidas por LLM: traducción de contenidos y chat cinéfilo fundamentado en el catálogo.

## Stack

Lenguaje y framework a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`). Implementa su propio adaptador de proveedor LLM configurable por entorno (`ollama` y `openai-compatible`).

## Responsabilidad

- Traducir sinopsis y reseñas preservando nombres propios.
- Cachear traducciones en la colección `translations` por hash de `(texto, idioma, modelo)`.
- Responder consultas del chat con recuperación de películas del catálogo, sin inventar datos.
- Degradar de forma controlada cuando el proveedor LLM no responde.

## Endpoints internos

| Método | Ruta |
|---|---|
| POST | `/internal/ai/translate` |
| POST | `/internal/ai/chat` |
| GET | `/health` |

## Datos

- Lee el catálogo (`movies`, `reviews`).
- Escribe `translations`.

## Configuración

- Proveedor y credenciales por variables de entorno; cambiar de proveedor no requiere tocar código.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/ai-experience/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D7.
>>>>>>> origin/main
