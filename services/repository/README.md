# repository

Microservicio que centraliza todo el acceso de lectura y escritura sobre MongoDB (`peliculas-proyectos`) mediante una API GraphQL interna (`POST /internal/graphql`) y la interfaz **`Repository MCP`** (`POST /internal/mcp`) para curación asistida por LLMs. Ningún otro microservicio de negocio se conecta directamente a MongoDB.

## Stack

- **Lenguaje / Runtime:** Python 3.12 (`python:3.12-slim`)
- **Servidor HTTP / ASGI:** FastAPI + Uvicorn
- **API GraphQL:** Strawberry GraphQL (`QueryDepthLimiter(max_depth=6)`)
- **Servidor MCP:** SDK oficial `mcp` (`FastMCP` con Streamable HTTP en `/internal/mcp`)
- **Persistencia:** PyMongo (`AsyncMongoClient`) sobre MongoDB 7.0
- **Configuración:** `pydantic-settings` por variables de entorno (ver [../../.env.example](../../.env.example))

## Ejecución y pruebas con Docker Compose

```bash
# Levantar MongoDB (con dataset semilla) y Repository
docker compose up --build -d --wait mongodb repository

# Ejecutar la suite completa de tests (unitarios, integración aislada y dataset real)
docker compose exec -T repository pytest -v

# Verificar salud del servicio
docker compose exec -T repository python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())"
```

## Documentación

- Ver [docs/arquitectura.md](docs/arquitectura.md) para detalles sobre diseño interno, tolerancia a datos crudos, proyecciones MongoDB, idempotencia y pruebas.
- Ver [docs/contrato-graphql.md](docs/contrato-graphql.md) para detalles sobre el endpoint `/internal/graphql`, códigos de error, ejemplos por microservicio y el schema SDL completo.
- Ver [docs/contrato-mcp.md](docs/contrato-mcp.md) para detalles sobre `Repository MCP` en `/internal/mcp`, sus 8 herramientas y guardrails de curación.
- Ver [../../docs/README.md](../../docs/README.md) para detalles sobre la arquitectura general de Starflix.
