# AGENTS.md — Guía para Agentes de IA en Starflix (DCIC-Flix26)

Este archivo orienta a agentes de IA (Antigravity, OpenCode u otros) que trabajen en el desarrollo de los microservicios y del frontend de **Starflix**.

---

## 1. Resumen del proyecto

**Starflix** es una plataforma web de catálogo cinematográfico basada en microservicios políglotas, ingesta asincrónica con RabbitMQ, motor de recomendaciones precalculadas de baja latencia y curación de datos asistida por LLMs. Todo el sistema se levanta con un único comando `docker compose up --build`.

### Reglas arquitectónicas no negociables
1. **Aislamiento de red:** `frontend` solo pertenece a `frontend_net` y **nunca** debe poder resolver DNS ni conectarse a `mongodb` (que vive solo en `data_net`).
2. **Entrada única:** toda comunicación del frontend pasa por `api-gateway` bajo `/api/*`.
3. **Gateway liviano sin estado:** `api-gateway` es un proxy sin acceso a datos: **no** consulta a `Repository` ni mantiene estado de negocio. Cada servicio expresa su estado en sus propias respuestas: `catalog-service` y `ai-service` sirven siempre los datos vigentes; `recommendation-service` e `interaction-service` devuelven `423` con `Retry-After` mientras no estén operativos. El Gateway solo traduce los eventos `catalog.cleaned` y `recommendations.ready` en avisos SSE (`GET /api/events`) para el frontend.
4. **Persistencia centralizada:** ningún microservicio de negocio accede directo a MongoDB. Toda lectura/escritura de base de datos pasa por el microservicio **`Repository`** (que además implementa **`Repository MCP`** para el acceso controlado desde LLMs).
5. **Mensajería minimalista (RabbitMQ):** exchange `starflix.events` (topic, durable) con exactamente 2 colas durables: `interactions` y `catalog.cleaned`. `recommendations.ready` es un evento sin cola durable; los consumidores que solo necesitan enterarse de un hito usan colas temporales exclusivas.
6. **Backend políglota sin código compartido:** cada microservicio define su propio lenguaje, framework, dependencias, `Dockerfile`, tests y carpeta `docs/`.
7. **Dataset semilla real:** MongoDB (`peliculas-proyectos`) se inicializa solo con `movies` y `reviews`. No existe colección semilla `users`: las identidades `usr_0001`–`usr_2000` vienen desnormalizadas en `reviews` (`user_id`, `user_name`, `user_email`).

---

## 2. Mapa de documentación (`docs/`)

Antes de diseñar o implementar cualquier microservicio, leé los documentos relevantes en [docs/README.md](docs/README.md):

| Carpeta / Archivo | Qué contiene | Cuándo leerlo |
|---|---|---|
| [docs/README.md](docs/README.md) | Visión general, diagrama de arquitectura y flujos entre componentes | Siempre al iniciar una tarea |
| [docs/arquitectura/componentes.md](docs/arquitectura/componentes.md) | Responsabilidades semánticas y estrategias generales de cada microservicio (incluido `Repository`) | Al diseñar o tocar cualquier servicio |
| [docs/arquitectura/contratos.md](docs/arquitectura/contratos.md) | Mapeo `/api/*` → `/internal/*`, formato de errores, colas RabbitMQ y habilitación progresiva | Al implementar endpoints o mensajería |
| [docs/arquitectura/infraestructura.md](docs/arquitectura/infraestructura.md) | Docker Compose, servicios, redes (`frontend_net`, `backend_net`, `data_net`) y volúmenes | Al agregar `Dockerfile` o servicios al compose |
| [docs/arquitectura/frontend.md](docs/arquitectura/frontend.md) | Rutas, paleta, tipografía, layout, componentes y accesibilidad de la SPA | Al trabajar en `frontend/` |
| [docs/arquitectura/requerimientos-y-flujo.md](docs/arquitectura/requerimientos-y-flujo.md) | Mapeo de requerimientos funcionales (`RF-01` a `RF-16`) | Al validar alcance funcional |
| [docs/datos/dataset.md](docs/datos/dataset.md) | Esquema crudo exacto de `movies` y `reviews`, anomalías reales y `mongo-init.sh` | Al trabajar en `cleaning-service`, `repository` o `dataset/` |
| [docs/datos/modelo-datos.md](docs/datos/modelo-datos.md) | Colecciones operativas de MongoDB e índices iniciales y post-curación | Al trabajar en `repository` o cualquier lector/escritor de datos |
| [docs/datos/inicializacion-mongodb.md](docs/datos/inicializacion-mongodb.md) | Montaje del dataset en Compose, `healthcheck` y modos de arranque de MongoDB | Al trabajar en infraestructura, `repository` o pruebas con MongoDB |
| `docs/specs/*.md` | Especificaciones verificables (formato BDD en español) por capacidad (`deploy`, `api-gateway`, `catalogo`, `identidad-usuario`, `interacciones`, `recomendaciones`, `curacion`, `auditoria`, `ciclo-vida`, `ia`) | Antes de implementar y para escribir tests de aceptación |

---

## 3. Convenciones de trabajo por microservicio

- **Estructura de cada servicio (`services/<servicio>/`):**
  - `README.md`: descripción breve del servicio y puntero a `docs/`.
  - `docs/`: documentación específica de ese microservicio (arquitectura interna, decisiones de implementación, tests y pendientes). **No** volcar detalles de implementación propios de un servicio en `docs/arquitectura/componentes.md`.
  - `Dockerfile` y tests propios del servicio.
- **Documentación del repositorio:**
  - La documentación describe siempre el **estado final objetivo** del sistema (evitar referencias al estado transitorio del repositorio).
  - No commitear archivos de herramientas de planificación temporal como `openspec/` (ya está ignorado en `.gitignore`).
  - Al agregar referencias cruzadas entre documentos, usar el formato: `Ver [<archivo>](<ruta>) para detalles sobre <tema>.`
- **Idioma:** documentación, mensajes de UI y commits en español (estilo Conventional Commits: `feat(servicio): ...`, `fix(servicio): ...`, `docs(...): ...`).
