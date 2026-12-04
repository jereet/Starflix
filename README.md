# Starflix (DCIC-Flix26)

Plataforma web de catálogo cinematográfico basada en microservicios, ingesta asincrónica con RabbitMQ, sistema de recomendaciones y curación de datos asistida por LLMs.

---

## Estructura del repositorio

```text
Starflix/
├── frontend/          # SPA React servida por Nginx
├── services/          # Microservicios backend (lenguaje dependiente del servicio)
│   ├── api-gateway/
│   ├── catalog-service/
│   ├── interaction-service/
│   ├── interaction-worker/
│   ├── recommendation-service/
│   ├── cleaning-service/
│   ├── ai-service/
|   └── repository/
├── infra/             # Docker Compose, redes y volúmenes
├── dataset/           # Datos semilla e inicialización de MongoDB
├── tests/             # Pruebas de integración, aislamiento y carga
└── docs/              # Documentación de arquitectura general
```

Cada directorio de servicio incluye su propio `README.md` con una descripción general del microservicio y su directorio docs/ con toda la documentación del microservicio, incluyendo arquitectura, decisiones de implementación, tests y pendientes.

---

## Estructura del Sistema

* **Frontend**: microservicio que procesa las requests del usuario y provee vistas.
* **Microservicios**:
  * **API Gateway**: Punto único de acceso del frontend a los servicios del backend distribuidos en el resto de microservicios.
  * **Catalog Service**: Exploración, búsqueda y detalle de películas.
  * **Interaction Service**: Recepción y encolado de valoraciones y reseñas.
  * **Interaction Worker**: Procesamiento desacoplado y persistencia de interacciones.
  * **Recommendation Service**: Cálculo y entrega de recomendaciones personalizadas y similares.
  * **Cleaning Service**: Detección de anomalías y saneamiento del catálogo.
  * **AI Service**: Traducción de contenidos y asistente cinéfilo conversacional.
  * **Repository**: Interfaz común de acceso a los modelos de la base de datos, que abstrae la instancia concreta de la misma. Incluye la implementación de un Repository MCP para proveer el acceso a los LLMs usados en los microservicios que lo necesiten.
* **Mensajería**: RabbitMQ (absorción de ráfagas y coordinación de eventos de estado).
* **Persistencia**: actualmente MongoDB (`Movies`, `Reviews`, `Audit Logs`) mediado por una capa centralizada `Repository`.

---

## Documentación de Arquitectura

El detalle de la ingeniería del sistema se encuentra documentado en la carpeta [docs/](docs/README.md):

## Ejecución del entorno

El sistema completo se orquesta mediante Docker Compose:

```bash
docker compose up --build
```
