# recommendation-service

Microservicio de generación y entrega de recomendaciones cinematográficas personalizadas, de respaldo (*baseline*) y de películas similares para **Starflix**, implementado en **Python 3.12** (`FastAPI` + `NumPy`/`SciPy`/`scikit-learn` + `aio-pika` + `httpx`).

Opera íntegramente en CPU con estructuras precalculadas en memoria (`< 2 ms` por consulta, cumpliendo holgadamente el objetivo `p95 < 100 ms`), lee datos curados exclusivamente a través de `Repository` (GraphQL), coordina su ciclo de vida mediante RabbitMQ (`catalog.cleaned` → `recommendations.ready`) y persiste sus artefactos de forma atómica en el volumen `recommendation_data` para arrancar en caliente en menos de un segundo.

---

## Ejecución local y pruebas

```bash
cd services/recommendation-service
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

Levantar en modo desarrollo aislado (con dependencias simuladas):

```bash
REPOSITORY_MODE=mock RABBITMQ_MODE=mock DATA_DIR=/tmp/rec-data \
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 3002
```

---

## Documentación interna del servicio (`docs/`)

- Ver [arquitectura.md](docs/arquitectura.md) para detalles sobre la estructura modular interna, el aislamiento de red, el consumo por cursor de `Repository` y el modelo en memoria.
- Ver [modelo-y-algoritmos.md](docs/modelo-y-algoritmos.md) para detalles sobre el análisis empírico del dataset, las alternativas evaluadas/descartadas, la formulación matemática del ensamble híbrido y las heurísticas post-ranking.
- Ver [ciclo-de-vida-y-persistencia.md](docs/ciclo-de-vida-y-persistencia.md) para detalles sobre *cold start* vs. *warm start*, auto-recuperación y el formato atómico de artefactos sin `pickle`.
- Ver [contrato-http-y-eventos.md](docs/contrato-http-y-eventos.md) para detalles sobre los endpoints internos, códigos de error, alineación con `api-gateway`, eventos RabbitMQ y variables de entorno.
- Ver [README.md](../../docs/README.md) para detalles sobre la arquitectura global de la plataforma Starflix.
