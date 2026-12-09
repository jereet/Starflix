# ai-service

Microservicio de capacidades de IA orientadas al usuario en Starflix (Python 3.12+ / FastAPI, puerto interno `3005` en `backend_net`). Implementa la traducción dinámica multilingüe de sinopsis y reseñas con Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite` por la API de Gemini, misma `GEMINI_API_KEY` que `cleaning-service` pero con cuota independiente) y caché persistida en la colección `translations` a través de `repository`. En runtime usa siempre el `repository` y el LLM reales; los dobles en memoria existen solo en `tests/`.

El asistente conversacional (chat) queda fuera del alcance de esta entrega: no existe `POST /internal/ai/chat` ni `POST /api/ai/chat`.

## Documentación

- Ver [arquitectura.md](docs/arquitectura.md) para detalles sobre arquitectura interna, caché determinística, adaptador Gemini, variables de entorno y ejecución de pruebas.
- Ver [contrato-http.md](docs/contrato-http.md) para detalles sobre `GET /health`, `POST /internal/ai/translate` y códigos de error uniformes.
- Ver [docs/README.md](../../docs/README.md) para detalles sobre la arquitectura y contratos generales de Starflix.

## Desarrollo y pruebas rápidas

```bash
cd services/ai-service
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

pytest -m "not integration" -v
ruff check .
ruff format --check .
```
