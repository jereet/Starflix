# Tests

Pruebas transversales del sistema. Las pruebas unitarias viven junto a cada servicio; aquí se concentran las de integración, aislamiento y rendimiento.

## Estructura prevista

| Directorio | Contenido |
|---|---|
| `fixtures/` | Fixtures reducidos del dataset para pruebas; se verifican con `node tests/fixtures/verify-load.mjs` |
| `integration/` | Cold start, flujo de interacciones, auditoría y estado |
| `isolation/` | Verificación de aislamiento de redes Docker |
| `load/` | Medición de latencia p95 de recomendaciones |

## Tipos de prueba

- **Integración**: compose completo, transición de estados y flujo de usuario.
- **Aislamiento**: desde el contenedor del frontend, `getent hosts mongodb` y la conexión TCP a MongoDB deben fallar.
- **Carga**: p95 de recomendaciones por debajo de 100 ms.
- **Aceptación**: `docker compose down -v && docker compose up --build` y recorrido manual.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/design.md` — decisión D13.
- `openspec/changes/build-starflix-platform/tasks.md` — tareas T26, T46, T50, T54 y T67.
