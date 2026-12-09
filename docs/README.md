# Arquitectura del Sistema

Visión general y diseño de componentes de la plataforma Starflix (DCIC-Flix26), basada en microservicios, procesamiento asincrónico por eventos y agentes de IA.

## Diagrama de Arquitectura

![Diagrama de Arquitectura](diagramas/starflix-arquitectura-final.png)

> Archivo fuente editable disponible en [starflix-arquitectura-final.drawio](diagramas/starflix-arquitectura-final.drawio).

> Los diagramas de las versiones anteriores de la arquitectura (v1 a v3, previos al desacople de estado) se conservan como referencia histórica en [diagramas/legado/](diagramas/legado/); no describen el sistema actual.

---

## Flujo general de componentes

* **Frontend y Gateway**:
  * `Frontend → API Gateway` (único punto de entrada, bajo `/api/*`)
  * `API Gateway → Catalog Service`
  * `API Gateway → Recommendation Service`
  * `API Gateway → Interaction Service`
  * `API Gateway → Cleaning Service` (auditoría)
  * `API Gateway → AI Service → LLM` (traducción con Gemini 3.5 Flash-Lite)
  * `RabbitMQ (catalog.cleaned, recommendations.ready) → API Gateway` (solo escucha, con colas temporales)
  * `API Gateway → Frontend (SSE en GET /api/events)`

* **Catálogo**:
  * `Catalog Service → Repository`

* **Interacciones asincrónicas**:
  * `Interaction Service → Repository` (validación de usuario y película; consulta de la reseña vigente)
  * `Interaction Service → RabbitMQ (interactions)`
  * `RabbitMQ (interactions) → Interaction Worker → Repository`

* **Curación y Auditoría**:
  * `Cleaning Service → Repository MCP (Repository)` (lotes y escrituras validadas)
  * `Cleaning Service → LLM` (Gemma 4, sin herramientas)
  * `Cleaning Service → Repository`
  * `Cleaning Service → RabbitMQ (catalog.cleaned)`

* **Recomendaciones y habilitación progresiva**:
  * `RabbitMQ (catalog.cleaned) → Recommendation Service` (cola durable)
  * `RabbitMQ (catalog.cleaned) → Interaction Service / API Gateway` (colas temporales)
  * `Recommendation Service → Repository`
  * `Recommendation Service → RabbitMQ (recommendations.ready)`

* **IA para el usuario**:
  * `AI Service → Repository` (caché de traducciones en `translations`, vía GraphQL)
  * El asistente conversacional (chat) está fuera del alcance de la entrega.

* **Persistencia centralizada**:
  * `Repository → MongoDB (movies, reviews, users, audit_logs, system_state, movies_quarantine, translations)`

---

## Índice de Documentación

### Arquitectura (`arquitectura/`)
* Ver [componentes.md](arquitectura/componentes.md) para detalles sobre responsabilidades y estrategias de cada microservicio.
* Ver [contratos.md](arquitectura/contratos.md) para detalles sobre endpoints REST, eventos RabbitMQ, ingesta asincrónica y estado del sistema.
* Ver [requerimientos-y-flujo.md](arquitectura/requerimientos-y-flujo.md) para detalles sobre el mapeo de requerimientos funcionales y flujos entre componentes.
* Ver [infraestructura.md](arquitectura/infraestructura.md) para detalles sobre Docker Compose, servicios, redes aisladas y volúmenes.
* Ver [frontend.md](arquitectura/frontend.md) para detalles sobre rutas, paleta, tipografía, layout, componentes y accesibilidad de la SPA.
* Ver [notas-y-propuestas.md](arquitectura/notas-y-propuestas.md) para detalles sobre consideraciones y propuestas técnicas del equipo.

### Datos (`datos/`)
* Ver [dataset.md](datos/dataset.md) para detalles sobre el dataset semilla crudo, campos, tipos y anomalías.
* Ver [modelo-datos.md](datos/modelo-datos.md) para detalles sobre el esquema operativo de colecciones en MongoDB e índices.
* Ver [inicializacion-mongodb.md](datos/inicializacion-mongodb.md) para detalles sobre el montaje del dataset en Docker Compose, el `healthcheck` y los modos de arranque de MongoDB.

### Especificaciones (`specs/`)
* Ver [deploy.md](specs/deploy.md) para detalles sobre requerimientos verificables de despliegue y persistencia.
* Ver [api-gateway.md](specs/api-gateway.md) para detalles sobre requerimientos verificables del API Gateway.
* Ver [catalogo.md](specs/catalogo.md) para detalles sobre requerimientos verificables de exploración, búsqueda y detalle del catálogo.
* Ver [identidad-usuario.md](specs/identidad-usuario.md) para detalles sobre requerimientos verificables del selector de identidad de usuarios.
* Ver [interacciones.md](specs/interacciones.md) para detalles sobre requerimientos verificables de emisión e ingesta asincrónica de reseñas.
* Ver [recomendaciones.md](specs/recomendaciones.md) para detalles sobre requerimientos verificables del motor de recomendaciones.
* Ver [curacion.md](specs/curacion.md) para detalles sobre requerimientos verificables de curación de datos e inferencia con LLM.
* Ver [auditoria.md](specs/auditoria.md) para detalles sobre requerimientos verificables de la vista de auditoría `/audit`.
* Ver [ciclo-vida.md](specs/ciclo-vida.md) para detalles sobre requerimientos verificables de arranque en frío, arranque en caliente y disponibilidad progresiva.
* Ver [ia.md](specs/ia.md) para detalles sobre requerimientos verificables de traducción dinámica de sinopsis y reseñas.
