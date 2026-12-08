# Integración con el API Gateway

Cómo la SPA consume el `api-gateway`, cómo maneja las funcionalidades bloqueadas (`423`), los avisos superiores y cómo se prueba sin backend real.

---

## 1. Cliente HTTP

- Todas las llamadas pasan por `apiFetch` (`src/api/client.ts`) contra `API_BASE_URL` (`/api` por defecto, mismo origen). En el contenedor, Nginx hace proxy de `/api/` a `api-gateway:8000` por `frontend_net`.
- No existen datos simulados en el código de la aplicación: siempre se consume el backend real.
- Errores: cualquier respuesta no `2xx` lanza `ApiRequestError` con `status`, `code` y `message` (formato `{ "error": { "code", "message" } }`) y `retryAfterSeconds`, que se toma del header `Retry-After` numérico (por defecto 10 s).
- `isLockedError(error)` identifica los `423`. React Query no reintenta `404` ni `423` (`App.tsx`): los `423` se resuelven con avisos y el detector silencioso.

| Módulo | Endpoints |
|---|---|
| `api/catalog.ts` | `GET /movies`, `GET /movies/{id}`, `GET /movies/{id}/reviews` |
| `api/users.ts` | `GET /users?q` |
| `api/recommendations.ts` | `GET /recommendations?userId`, `GET /movies/{id}/similar` |
| `api/interactions.ts` | `GET /interactions?movieId&userId`, `POST /interactions` |
| `api/audit.ts` | `GET /audit/summary`, `GET /audit/entries` |

## 2. Avisos y bloqueo por `423`

Piezas:

| Archivo | Rol |
|---|---|
| `context/notificationsContext.ts` | Tipos, textos exactos de los avisos, nombres de eventos SSE y hook `useNotifications`. |
| `context/NotificationsProvider.tsx` | Estado por funcionalidad (`idle` → `waiting` → `available` → `dismissed`), conexión SSE única y detector silencioso. |
| `context/recoveryDetector.ts` | Reintentos en segundo plano respetando `Retry-After` (mínimo 1 s). |
| `hooks/useReportLocked.ts` | Ante un error `423` de una query o mutation, registra el bloqueo y el *probe* de reintento. |
| `components/layout/TopNotices.tsx` | Renderiza los avisos bajo el header (`role="status"`, `aria-live="polite"`). |

Flujo:

1. Una sección recibe `423` (rieles de recomendaciones/similares, `GET` o `POST` de interacciones) y llama a `useReportLocked(feature, error, probe)`.
2. La funcionalidad pasa a `waiting`: se muestra el aviso de espera y `isBlocked(feature)` devuelve `true` hasta recargar la página. Las queries de esa funcionalidad se desactivan (`enabled: false`) y la sección queda oculta (rieles) o deshabilitada (reseña).
3. Mientras haya alguna espera, el provider abre **una** conexión `EventSource` a `/api/events` y escucha `recommendations.available` e `interactions.available`.
4. En paralelo, el detector silencioso ejecuta el *probe* (el mismo endpoint que dio `423`, con `fetch` directo y sin tocar el caché de React Query) cada `Retry-After` segundos.
5. Lo primero que llegue (evento SSE o `2xx` del detector) pasa la funcionalidad a `available`: el aviso de disponible reemplaza al de espera, se detiene el detector y, si no quedan esperas, se cierra la conexión SSE. La sección **no** se renderiza: el usuario debe recargar (botón **Recargar** en el aviso de interacciones).
6. Cerrar el aviso de disponible lo pasa a `dismissed`; la sección sigue bloqueada hasta recargar.

Los eventos SSE de funcionalidades que nunca estuvieron bloqueadas se ignoran, por lo que una carga inicial con todo en `200` no muestra avisos.

## 3. “Tu reseña”

- `ReviewForm` consulta `GET /api/interactions?movieId&userId` con la clave `['interaction', movieId, userId]` cuando hay usuario activo y las interacciones no están bloqueadas.
- Si hay reseña, muestra la tarjeta “Tu reseña” y precarga calificación y comentario una sola vez por película/usuario.
- Tras el `202` del `POST`, actualiza esa clave con lo enviado (`setQueryData`), conserva los valores en el formulario y muestra “¡Listo! Tu reseña se envió correctamente.”. Invalida además el listado de reseñas de la película.

## 4. Auditoría

`/audit` usa `curationStatus` de `GET /api/audit/summary`. Mientras sea `pending` o `running`, refresca resumen y registros cada 2 s; al pasar a un estado final invalida los registros para mostrar el resultado completo.

## 5. Nginx

`nginx.conf` define `location = /api/events` antes de `location /api/`, con el mismo `resolver` y `$upstream_gateway`, y además `proxy_http_version 1.1`, `Connection ''`, `proxy_buffering off`, `proxy_cache off`, `gzip off`, `proxy_read_timeout 1h` y `chunked_transfer_encoding on` para que los eventos SSE lleguen sin demoras.

## 6. Tests

- `src/test/setup.ts` instala antes de cada test un backend simulado (`src/test/fakeApi.ts`) que reemplaza `fetch` global con el contrato HTTP del gateway, y un `EventSource` falso (`FakeEventSource`, con `emit(evento, data)`).
- Datos de prueba en `src/test/fixtures/` (películas, reseñas, auditoría y usuarios); se usan solo en tests.
- `getFakeApi()` permite bloquear funcionalidades (`locked.recommendations`, `locked.interactions`), ajustar `retryAfter` e inspeccionar las solicitudes (`requestsTo(path, method)`).
- `TestProviders` monta React Query, `NotificationsProvider` (con espera del detector de 25 ms) y `UserProvider`.

Comandos: `npm ci`, `npm run lint`, `npm test`, `npm run build`.

---

## Referencias

- Ver [frontend.md](../../docs/arquitectura/frontend.md) para detalles sobre las reglas de avisos, bloqueo y “Tu reseña” a nivel de arquitectura.
- Ver [contratos.md](../../docs/arquitectura/contratos.md) para detalles sobre los endpoints `/api/*` del API Gateway.
- Ver [sistema-de-diseno.md](sistema-de-diseno.md) para detalles sobre las recetas visuales de `TopNotices` y `ReviewForm`.
