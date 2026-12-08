# Arquitectura Interna de `recommendation-service`

Microservicio responsable de construir y servir los índices de recomendación personalizada, general (*baseline*) y de similitud entre películas de **Starflix** (puerto `3002` en `backend_net`).

---

## 1. Límites arquitectónicos y aislamiento

1. **Aislamiento de red:** pertenece exclusivamente a la red `backend_net`. No expone puertos al host, no forma parte de `frontend_net` y **no pertenece a `data_net`**, por lo que no tiene conectividad directa con `mongodb`.
2. **Persistencia centralizada de negocio:** toda lectura del catálogo curado y de las reseñas históricas se realiza mediante consultas GraphQL paginadas por cursor hacia `POST /internal/graphql` de `repository` (`moviesCursor` y `reviewsCursor`), más `systemState` para verificar el estado de curación.
3. **Almacenamiento propio de artefactos:** el volumen Docker `recommendation_data` (montado en `/data`) almacena únicamente matrices e índices derivados precalculados por este microservicio, nunca datos primarios de negocio.
4. **Cero cómputo pesado en el camino crítico HTTP:** ningún endpoint ejecuta entrenamiento, vectorización TF-IDF ni recorridos lineales sobre todo el catálogo durante una solicitud del usuario.

---

## 2. Estructura de paquetes

```text
services/recommendation-service/
├── app/
│   ├── config.py             # Configuración tipada y validada por entorno (pydantic-settings)
│   ├── errors.py             # Sobre uniforme {"error": {"code", "message"}} y validadores
│   ├── schemas.py            # DTOs HTTP 1:1 con catalog-service y frontend
│   ├── coordinator.py        # Máquina de estados (pending -> indexing -> ready), locks y warm start
│   ├── main.py               # Fábrica FastAPI, lifespan, middleware X-Request-Id y rutas
│   ├── clients/
│   │   ├── repository.py     # Cliente GraphQL async con reintentos
│   │   └── messaging.py      # Bus AMQP (aio-pika) con reconexión y envío diferido
│   └── engine/
│       ├── index.py          # RecommendationIndex inmutable en RAM (lecturas O(1))
│       ├── builder.py        # Pipeline CPU: Baseline + TF-IDF/LSA + Biased SVD + Item-KNN
│       ├── post_ranking.py   # Heurísticas post-ranking: topes director/franquicia + MMR liviano
│       └── storage.py        # Escritura/lectura atómica (.npz + JSON + SHA-256, sin pickle)
└── tests/                    # Pruebas unitarias, de contratos HTTP/AMQP y benchmark CPU real
    └── doubles.py            # Dobles en memoria de RepositoryClient y MessagingBus (solo tests)
```

---

## 3. Decisiones de stack tecnológico

- **Python 3.12 (`python:3.12-slim`) + `NumPy` / `SciPy` / `scikit-learn`:** permite implementar álgebra lineal dispersa (`CSR`/`CSC`), vectorización TF-IDF y descomposición en valores singulares truncada (`TruncatedSVD`) íntegramente en CPU mediante ruedas binarias precompiladas sobre BLAS/LAPACK, sin requerir GPU, compiladores C/Cython en la imagen ni frameworks pesados de deep learning.
- **Control de hilos BLAS en contenedores:** el `Dockerfile` fija `OMP_NUM_THREADS=2`, `OPENBLAS_NUM_THREADS=2` y `MKL_NUM_THREADS=2` para evitar contención excesiva de CPU frente a `mongodb`, `repository` y `cleaning-service` durante el arranque del compose.
- **Ejecución no bloqueante del entrenamiento:** el coordinador delega la construcción del índice y su escritura en disco a un hilo de trabajo (`asyncio.to_thread`), manteniendo el *event loop* de FastAPI libre para responder `/health` (`200`) y solicitudes bloqueadas (`423`) con latencia sub-milisegundo mientras dura la indexación inicial.
- **Modelo en memoria `RecommendationIndex`:** una vez construido o cargado desde disco, el índice es un `dataclass(frozen=True)` inmutable que retiene en RAM:
  - Tupla ordenada de `MovieSummary` lista para serializar sin consultar a `repository` en tiempo de lectura.
  - Tabla `popular_indices` (`int32`) pre-diversificada para *cold start* de usuario.
  - Matriz `user_top_indices` (`(U, 24)`, `int32`) con las recomendaciones personalizadas precalculadas y post-rankeadas de cada usuario activo.
  - Matriz `similar_top_indices` (`(N, 20)`, `int32`) con los vecinos híbridos precalculados y post-rankeados de cada película.
  - Huella total en memoria para ~19.151 películas y 2.000 usuarios: **< 25 MB de RAM**.

---

## 4. Referencias

- Ver [modelo-y-algoritmos.md](modelo-y-algoritmos.md) para detalles sobre el diseño matemático del motor híbrido y las alternativas evaluadas.
- Ver [ciclo-de-vida-y-persistencia.md](ciclo-de-vida-y-persistencia.md) para detalles sobre la coordinación de estados y persistencia en `recommendation_data`.
- Ver [contrato-http-y-eventos.md](contrato-http-y-eventos.md) para detalles sobre endpoints, eventos RabbitMQ y configuración.
