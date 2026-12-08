# ai-service

Microservicio de capacidades de IA orientadas al usuario en Starflix (Python 3.12+ / FastAPI, puerto interno `3005` en `backend_net`). Implementa la traducción dinámica multilingüe de sinopsis y reseñas con caché persistida a través de `repository` y proveedor LLM desacoplado (Gemini / Gemma 4 o mock offline).

## Documentación

- Ver [arquitectura.md](docs/arquitectura.md) para detalles sobre arquitectura interna, caché determinística, adaptador Gemini, variables de entorno y ejecución de pruebas.
- Ver [contrato-http.md](docs/contrato-http.md) para detalles sobre `GET /health`, `POST /internal/ai/translate`, `POST /internal/ai/chat` y códigos de error uniformes.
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
