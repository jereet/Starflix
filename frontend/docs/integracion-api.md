# Integración con el API Gateway

Cómo la SPA consume el `api-gateway`, cómo maneja las funcionalidades bloqueadas (`423`), los avisos superiores, la traducción con IA y los toasts, y cómo se prueba sin backend real.

---

## 1. Cliente HTTP

- Todas las llamadas pasan por `apiFetch` (`src/api/client.ts`) contra `API_BASE_URL` (`/api` por defecto, mismo origen). En el contenedor, Nginx hace proxy de `/api/` a `api-gateway:8000` por `frontend_net`.
- No existen datos simulados en el código de la aplicación: siempre se consume el backend real.
- Errores: cualquier respuesta no `2xx` lanza `ApiRequestError` con `status`, `code` y `message` (formato `{ "error": { "code", "message" } }`) y `retryAfterSeconds`, que se toma del header `Retry-After` numérico (por defecto 10 s).
- `isLockedError(error)` identifica los `423`. React Query no reintenta `404` ni `423` (`App.tsx`): los `423` se resuelven con avisos y el detector silencioso.

| Módulo | Endpoints |
|---|---|
| `api/catalog.ts` | `GET /movies`, `GET /movies/{id}`, `GET /movies/{id}/reviews` |
| `api/users.ts` | `GET /users?q`, `GET /users/{userId}/reviews?minRating&limit` |
| `api/recommendations.ts` | `GET /recommendations?userId&limit`, `GET /movies/{id}/similar` |
| `api/interactions.ts` | `GET /interactions?movieId&userId`, `POST /interactions` |
| `api/audit.ts` | `GET /audit/summary`, `GET /audit/entries` |
| `api/ai.ts` | `POST /ai/translate` (modo lote `texts`) |

## 2. Avisos y bloqueo por `423`

Piezas:

| Archivo | Rol |
|---|---|
| `context/notificationsContext.ts` | Tipos, textos exactos de los avisos, nombres de eventos SSE y hook `useNotifications`. |
| `context/NotificationsProvider.tsx` | Estado por funcionalidad (`idle` → `waiting` → `available` → `dismissed`), conexión SSE única y detector silencioso. |
| `context/recoveryDetector.ts` | Reintentos en segundo plano respetando `Retry-After` (mínimo 1 s). |
| `hooks/useReportLocked.ts` | Ante un error `423` de una query o mutation, registra el bloqueo y el *probe* de reintento. |
| `hooks/useFeatureAvailabilityProbe.ts` | Sonda global que `AppShell` ejecuta al montar la app: detecta el `423` de cada funcionalidad sin depender de la página visitada. |
| `components/layout/TopNotices.tsx` | Renderiza los avisos como banner sticky bajo el header (`sticky top-16 md:top-[88px] z-40`, `role="status"`, `aria-live="polite"`). |

Flujo:

1. Una sección recibe `423` (rieles de recomendaciones/similares, `GET` o `POST` de interacciones) y llama a `useReportLocked(feature, error, probe)`, o la sonda global de §2.1 recibe `423` y llama directamente a `reportBlocked(feature, { probe, retryAfterSeconds })`.
2. La funcionalidad pasa a `waiting`: se muestra el aviso de espera y `isBlocked(feature)` devuelve `true` hasta recargar la página. Las queries de esa funcionalidad se desactivan (`enabled: false`) y la sección queda oculta (rieles) o deshabilitada (reseña).
3. Mientras haya alguna espera, el provider abre **una** conexión `EventSource` a `/api/events` y escucha `recommendations.available` e `interactions.available`.
4. En paralelo, el detector silencioso ejecuta el *probe* (el mismo endpoint que dio `423`, con `fetch` directo y sin tocar el caché de React Query) cada `Retry-After` segundos.
5. Lo primero que llegue (evento SSE o `2xx` del detector) pasa la funcionalidad a `available`: el aviso de disponible reemplaza al de espera, se detiene el detector y, si no quedan esperas, se cierra la conexión SSE. La sección **no** se renderiza: el usuario debe recargar (botón **Recargar** en cada aviso de disponible).
6. Cerrar el aviso de disponible lo pasa a `dismissed`; la sección sigue bloqueada hasta recargar.

Los eventos SSE de funcionalidades que nunca estuvieron bloqueadas se ignoran, por lo que una carga inicial con todo en `200` no muestra avisos.

### 2.1 Sonda global

`AppShell` llama a `useFeatureAvailabilityProbe()`, que al montar la app hace una sola vez, en paralelo:

- **Recomendaciones:** `fetchRecommendations(null)` → `GET /api/recommendations` sin `userId` (populares). `recommendation-service` responde `423` a cualquier recomendación mientras indexa (`require_ready_index`), con o sin usuario.
- **Interacciones:** `fetchUserInteraction(PROBE_MOVIE_ID, PROBE_USER_ID)` → `GET /api/interactions?movieId=000000000000000000000000&userId=usr_0001`. El Gateway exige ObjectId de 24 hex y `usr_XXXX` (si no, `400`); `interaction-service` comprueba la habilitación antes de validar o consultar (`423`) y, ya habilitado, devuelve `200 {"review": null}` porque esa película no existe. Así la sonda no depende del dataset ni del usuario activo.

Ante `423`, registra la espera con ese mismo *probe* para el detector silencioso. Un `2xx` o cualquier otro error (red, `4xx`, `5xx`) no hacen nada. Como el estado es uno por funcionalidad, si además una sección de la página recibe `423` no se duplica el aviso (el detector conserva un solo *probe* por funcionalidad). El `AbortController` de la sonda se cancela al desmontar el shell.

## 3. “Tu reseña”

- `ReviewForm` consulta `GET /api/interactions?movieId&userId` con la clave `['interaction', movieId, userId]` cuando hay usuario activo y las interacciones no están bloqueadas.
- Si hay reseña, muestra la tarjeta “Tu reseña” y precarga calificación y comentario una sola vez por película/usuario.
- Tras el `202` del `POST`, actualiza esa clave con lo enviado (`setQueryData`), conserva los valores en el formulario y muestra “¡Listo! Tu reseña se envió correctamente.”. Invalida además el listado de reseñas de la película.

## 4. Home

La lógica de armado del carrusel vive en `utils/homeCarousel.ts` (funciones puras con tests propios) y `pages/HomePage.tsx` orquesta las consultas.

| Query (clave) | Endpoint | Cuándo |
|---|---|---|
| `['recommendations', 'popular', 30]` | `GET /recommendations?limit=30` | Siempre (carrusel y riel “Aclamadas por Starflix”). |
| `['recommendations', userId]` | `GET /recommendations?userId` | Con usuario activo. |
| `['user-reviews', userId, 4, 10]` | `GET /users/{userId}/reviews?minRating=4&limit=10` | Con usuario activo; se toman las 3 primeras películas distintas. |
| `['movie-similar', movieId]` (×≤3) | `GET /movies/{id}/similar` | Una por película que gustó (comparte caché con la ficha). |
| `['movies', 'home-fallback', seed]` | `GET /movies?page=1&limit=30` y una página al azar | Solo si no hay populares por `423` o error. |

- **Aleatoriedad:** al montar la página se genera una semilla (`Math.random`) y todo sorteo usa un PRNG determinístico (`createSeededRandom`), así el orden es distinto en cada carga pero estable durante la vida de la página.
- **Reparto con usuario activo (`HERO_MIX`):** 4 personalizadas, 3 “Porque te gustó…” (round-robin entre las películas que gustaron) y 3 aclamadas; se descartan duplicados por prioridad (personalizadas → porque te gustó → aclamadas), se completan faltantes con las otras fuentes en ese orden y se intercalan.
- **`423`:** cualquier `423` de populares, personalizadas o similares se reporta con `useReportLocked` (probe: populares sin `userId`) y oculta todos los rieles de recomendaciones. El carrusel solo cambia a catálogo si todavía no tenía populares, así no cambia de contenido hasta recargar.

## 5. Traducción con IA (ficha)

| Archivo | Rol |
|---|---|
| `constants/languages.ts` | Idiomas soportados (`es`, `en`, `pt`, `fr`, `de`, `it`), nombres en español y opciones del desplegable (con “Original”). |
| `api/ai.ts` | `translateTexts()` → `POST /api/ai/translate` con `{ texts, targetLanguage, contentType, movieTitle?, preserveTitle? }`; devuelve `translations[].translatedText` en el mismo orden y falla si la cantidad no coincide. |
| `hooks/useTranslatedTexts.ts` | Omite textos vacíos/`null`, hace **un** pedido por lote y realinea el resultado 1:1 con la entrada. Clave `['translation', contentType, idioma, movieTitle, textos]`, `staleTime: Infinity`, sin reintentos. Con “Original” no consulta. Invoca `onError` desde el propio pedido (no ante cancelaciones). |
| `utils/translationErrors.ts` | Texto del toast según el error. |
| `components/movies/TranslatableText.tsx`, `TranslationNotice.tsx` | Párrafo traducible (atenuado con pulso mientras traduce, `lang` del destino) y leyenda “… por IA · Ver original”. |

- `MovieDetailPage` mantiene el idioma elegido en estado de la página y usa dos consultas: sinopsis (`[plot, fullplot]` visibles, `contentType: "synopsis"`, `movieTitle`, `preserveTitle: true`) y reseñas de la página visible (`contentType: "review"`). Paginar cambia los textos y, por lo tanto, la clave: se traduce la nueva página.
- **Errores:** `onError` muestra un toast con id fijo `translation-error` (uno solo aunque fallen las dos consultas) y vuelve el desplegable a “Original”. Una consulta en error no tiene datos, así que volver a elegir el idioma repite el pedido.

| Error | Origen | Toast |
|---|---|---|
| `503 UPSTREAM_UNAVAILABLE` (sin `Retry-After`) | Gateway: timeout de 30 s (`AI_UPSTREAM_TIMEOUT_MS`) o `ai-service` caído | “La traducción tardó demasiado. Probá de nuevo en unos segundos.” |
| `504` o error de red (`TypeError`) | Proxy intermedio o conexión | Igual que el anterior. |
| `503 LLM_UNAVAILABLE` (`Retry-After: 10`) / `503 REPOSITORY_UNAVAILABLE` | `ai-service` | “El servicio de traducción no está disponible en este momento.” |
| Otros (`400 BAD_USER_INPUT`, `500`, respuesta 1:1 inválida) | — | “No pudimos traducir el contenido. Se muestra el texto original.” |

## 6. Toasts

- `context/toastContext.ts` (tipos, `useToast`, `DEFAULT_TOAST_DURATION_MS = 6000`) y `context/ToastProvider.tsx` (estado en memoria). `ToastProvider` envuelve la app en `App.tsx` y en `TestProviders`.
- `showToast({ message, variant?: 'error' | 'info' | 'success', id?, durationMs? })` devuelve el id; un `id` repetido reemplaza el toast existente. `durationMs: null` desactiva el auto-cierre. `dismissToast(id)` cierra.
- `components/ui/ToastViewport.tsx` renderiza la región fija (`role="status"`, `aria-live="polite"`, nombre “Notificaciones”).

## 7. Auditoría

`/audit` usa `curationStatus` de `GET /api/audit/summary`. Mientras sea `pending` o `running`, refresca resumen y registros cada 2 s; al pasar a un estado final invalida los registros para mostrar el resultado completo.

## 8. Nginx

`nginx.conf` define `location = /api/events` antes de `location /api/`, con el mismo `resolver` y `$upstream_gateway`, y además `proxy_http_version 1.1`, `Connection ''`, `proxy_buffering off`, `proxy_cache off`, `gzip off`, `proxy_read_timeout 1h` y `chunked_transfer_encoding on` para que los eventos SSE lleguen sin demoras. Las cabeceras de seguridad (`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`) se declaran en el `server` y se repiten en `location /` y `location /assets/`, porque Nginx no hereda los `add_header` en un bloque que define los suyos.

## 9. Tests

- `src/test/setup.ts` instala antes de cada test un backend simulado (`src/test/fakeApi.ts`) que reemplaza `fetch` global con el contrato HTTP del gateway, y un `EventSource` falso (`FakeEventSource`, con `emit(evento, data)`).
- Datos de prueba en `src/test/fixtures/` (películas, reseñas, auditoría y usuarios); se usan solo en tests.
- El backend simulado respeta `limit` en `GET /api/recommendations` y responde `GET /api/users/{userId}/reviews` (filtra por `minRating`, ordena por calificación y fecha y agrega `movieTitle`).
- `getFakeApi()` permite bloquear funcionalidades (`locked.recommendations`, `locked.interactions`), ajustar `retryAfter`, simular errores de traducción (`translate.failWith = { status, code, message }`) e inspeccionar las solicitudes (`requestsTo(path, method)`).
- `POST /api/ai/translate` simulado devuelve cada texto como `[<idioma>] <texto>` (modo `text` y `texts`).
- `pages/MovieDetailTranslation.test.tsx` cubre: traducción de sinopsis y reseñas en lote, “Original” y “Ver original”, caché del cliente, paginación, toast único y vuelta a “Original” ante `503 UPSTREAM_UNAVAILABLE` y `503 LLM_UNAVAILABLE`, auto-cierre a los 6 s y teclado/ARIA del desplegable. `accessibility.test.tsx` audita con `axe` la ficha traducida con el desplegable abierto y con un toast visible.
- `TestProviders` monta React Query, `ToastProvider`, `NotificationsProvider` (con espera del detector de 25 ms) y `UserProvider`.
- Los tests que montan `AppShell` disparan la sonda global; el backend simulado responde `200 {"review": null}` a la sonda de interacciones y `200` con populares a la de recomendaciones salvo que la funcionalidad esté bloqueada (`AppShell.test.tsx` cubre `423`, `200`, errores de red y la no duplicación de avisos).

Comandos: `npm ci`, `npm run lint`, `npm test`, `npm run build`.

---

## Referencias

- Ver [frontend.md](../../docs/arquitectura/frontend.md) para detalles sobre las reglas de avisos, bloqueo y “Tu reseña” a nivel de arquitectura.
- Ver [contratos.md](../../docs/arquitectura/contratos.md) para detalles sobre los endpoints `/api/*` del API Gateway.
- Ver [sistema-de-diseno.md](sistema-de-diseno.md) para detalles sobre las recetas visuales de `TopNotices`, `ReviewForm`, `Select` y `Toast`.
