# Sistema de Diseño y Arquitectura del Frontend

Especificación visual, de rutas, componentes y accesibilidad de la SPA de Starflix (`React 19 + Vite + TypeScript + React Router + TanStack Query + Tailwind CSS`).

---

## 1. Rutas y arquitectura de información

| Ruta | Propósito |
|---|---|
| `/` | Home con carrusel de 10 destacadas (mezcla por motivo), rieles “Recomendados para vos”, “Aclamadas por Starflix” y hasta tres “Porque te gustó…” con usuario activo, y acceso por género. |
| `/movies` | Exploración completa con búsqueda, filtros por género y paginación (estado reflejado en URL). |
| `/movies/:id` | Ficha de detalle por ObjectId de la película (sirve igual por enlace directo o recarga), sinopsis, reparto, director, reseñas paginadas, formulario de valoración/reseña y películas similares. Un id con formato inválido muestra “Película no encontrada” sin consultar la API. |
| `/audit` | Panel de auditoría de curación (fuera de la navegación pública): métricas macro con desglose por acción (corregidas, inferidas, en cuarentena, eliminadas), filtros por tipo y tabla de antes/después con justificación del LLM. |

- La identidad activa del usuario (`usr_0001`–`usr_2000`) se persiste en `localStorage`.
- No se incorporan series, favoritos ni reproducción de video: la navegación principal queda en **Inicio** y **Películas**, y el CTA principal del hero es **Ver ficha** (secundario: **Ver reseñas**).

---

## 2. Paleta y tokens

La paleta base consta de cuatro colores. No se agregan colores de marca; superficies y bordes se derivan mediante mezclas y transparencias sobre `#1E1E1E`.

| Token | Valor | Uso |
|---|---|---|
| `--color-bg` | `#1E1E1E` | Fondo global, header, footer y superficies base. |
| `--color-accent` | `#732EE1` | CTA primaria, navegación activa, chip activo, badge, foco y controles de carrusel. |
| `--color-text` | `#D8D8D8` | Texto principal, títulos, metadatos legibles y texto sobre imágenes. |
| `--color-muted` | `#656565` | Bordes, divisores, iconos secundarios y estados deshabilitados. |

- **Superficies elevadas:** `color-mix(in srgb, #D8D8D8 6%, #1E1E1E)`.
- **Bordes:** `color-mix(in srgb, #656565 40%, transparent)`.
- **Scrims:** degradados de `#1E1E1E` con alfa para legibilidad sobre backdrops y posters.
- El acento `#732EE1` se reserva para acciones y estados activos (no como fondo de secciones extensas).
- `#656565` no se usa para texto informativo (contraste insuficiente sobre `#1E1E1E`); los metadatos secundarios usan `#D8D8D8` al 75 %.

---

## 3. Tipografía

- **Inter variable** empaquetada localmente con `@fontsource-variable/inter` (sin CDN en runtime); fallback `system-ui, "Segoe UI", sans-serif`.
- **Display:** mayúsculas, peso `800`, `letter-spacing: -0.01em`, `line-height: 0.95`, `clamp(2.75rem, 6vw, 4.5rem)`.
- **Escala:** título de página `2.25rem/700`; sección `1.75rem/700`; tarjeta `1rem/600`; cuerpo `1rem/1.6`; metadatos `0.875rem`; eyebrow `0.8125rem` en mayúsculas con `letter-spacing: 0.18em`.
- Años, duraciones y ratings usan `font-variant-numeric: tabular-nums`.

---

## 4. Layout, grilla y responsive

- **Contenedor máximo:** `1680px` con padding `clamp(1rem, 4vw, 4rem)`.
- **Header:** `88px` en desktop y `64px` en mobile, sticky, fondo `#1E1E1E` y borde inferior sutil al hacer scroll.
- **Hero:** `min(82vh, 760px)`, contenido alineado a la izquierda con ancho máximo `560px`.
- **Grilla de posters:** 6 cols (`≥1536px`), 5 (`≥1280px`), 4 (`≥1024px`), 3 (`≥768px`), 2 por debajo; `gap: 1.5rem`; relación `2:3` y radio `12px`.
- **Tiles de género:** 4 cols (`≥1024px`), 2 (`≥640px`), 1 por debajo; relación aproximada `2.4:1`.
- **Ritmo vertical:** `4rem` entre secciones en desktop y `2.5rem` en mobile.
- **Breakpoints Tailwind:** `sm` 640, `md` 768, `lg` 1024, `xl` 1280, `2xl` 1536.

---

## 5. Componentes base

- `Button` (receta de clases, sin componente propio): primario (`#732EE1` / `#D8D8D8`), secundario (`#D8D8D8` / `#1E1E1E`) y fantasma; altura `48px`, radio `6px`, foco visible `2px` en `#732EE1`.
- `Chip`: pill de `36px`, borde `#656565`, activo `#732EE1` (filtros de género).
- `Select`: desplegable de selección única con el patrón visual del `UserMenu` (pill de `36px` en área táctil de `44px`, panel con opciones de `44px`) y patrón listbox de WAI-ARIA; se usa como selector de idioma de la ficha.
- `Toast`: notificaciones transitorias abajo a la derecha (abajo centradas en mobile), con cierre manual y auto-cierre de 6 s.
- Badges (receta de clases, sin componente propio): clasificación por edad y rating solo cuando el dato exista (no se inventan `NEW`, `4K` ni `HDR`).
- `PosterCard`: imagen con scrim inferior, título superpuesto en mayúsculas y metadatos debajo (`año • género`).
- Encabezado de sección (receta de clases, sin componente propio): título, subtítulo opcional y acción a la derecha.
- `Carousel` (`HeroCarousel`): controles anterior/siguiente, barras indicadoras seleccionables (`aria-current` en la activa), flechas del teclado y avance automático cada 15 s; con `prefers-reduced-motion` no avanza solo (queda en navegación manual).
- `UserMenu`: pill con avatar, identificador activo y chevron con selector buscable.
- Otros: `MovieRail`, `GenreTile`, `InfoCard`, `Pagination`, `SearchField`, `TopNotices` (banner sticky de avisos), `Skeleton`, `EmptyState`, `ErrorState`, `ReviewForm`, `TranslationNotice`, `Footer`.

---

## 6. Composición de pantallas y estados

- **Home `/`:** header, carrusel principal (hero), rieles de recomendaciones solo con usuario activo, sección “Según tu estado de ánimo” con 4 tiles de género hacia `/movies?genre=...` y footer.
  - **Carrusel principal:** siempre 10 películas, con backdrop, etiqueta del motivo del slide, título display, metadatos disponibles, sinopsis 2–3 líneas y CTAs “Ver ficha” / “Ver reseñas”. Controles anterior/siguiente, indicadores en barra (botones con `aria-current`), flechas del teclado y avance automático cada 15 s (sin avance automático con `prefers-reduced-motion`); sin indicador numérico de posición (cada slide se anuncia como “N de 10: Título”). Mientras carga se muestra un skeleton del mismo alto.
  - **Sin usuario activo:** el carrusel se arma con populares en orden aleatorio: se piden 30 (`GET /api/recommendations?limit=30`) y se eligen 10 al azar con una semilla fija por carga de página (el orden no cambia con re-renders ni refetch). Etiqueta “Aclamada por Starflix”. No se muestran rieles de recomendaciones.
  - **Con usuario activo:** el carrusel mezcla tres motivos sin duplicados: 4 “Recomendada para vos” (personalizadas, `GET /api/recommendations?userId`), 3 “Porque te gustó <Título>” (similares a películas que el usuario calificó con 4–5★, repartidas entre ellas) y 3 “Aclamada por Starflix” (populares al azar). Si una fuente no alcanza se completa con las otras en ese orden de prioridad, y los slides se intercalan (personalizada, porque te gustó, aclamada…). El carrusel se muestra cuando todas las fuentes respondieron, para no reordenarse.
  - **Rieles con usuario activo**, en este orden: “Recomendados para vos” (`GET /api/recommendations?userId`), “Aclamadas por Starflix” (populares) y hasta tres “Porque te gustó <Título>” (`GET /api/movies/{id}/similar`), uno por película con reseña positiva del usuario (`rating >= 4`, 5★ primero y luego las más recientes, sin repetir; `GET /api/users/{userId}/reviews?minRating=4`). Sin reseñas positivas no se muestran. Cada riel se oculta si viene vacío.
  - **Recomendaciones en `423` (arranque en frío):** el carrusel nunca queda vacío: usa 10 películas del catálogo al azar (`GET /api/movies`: primera página para conocer el total y luego una página aleatoria, prefiriendo títulos con póster) con la etiqueta neutra “TU PRÓXIMA OBSESIÓN”. Los rieles de recomendaciones se ocultan y se activa el aviso (ver §7). Si el catálogo de respaldo falla, el hero muestra error con reintento; si viene vacío, una bienvenida con acceso al catálogo.
- **Exploración `/movies`:** título “Encontrá tu próxima favorita”, subtítulo, chips de género, grilla responsive y paginación accesible.
- **Detalle `/movies/:id`:** backdrop con scrim, poster, metadatos, sinopsis corta y extendida, reparto y director; CTAs “Escribir reseña” y “Ver similares”; riel de similares, tarjeta “Tu reseña” (si el usuario activo ya votó), formulario de valoración/reseña y listado paginado de reseñas de la comunidad.
- **Auditoría `/audit`:** tarjetas de métricas con números en acento y, cuando un tipo mezcla acciones, desglose por acción (corregidas, inferidas, en cuarentena, eliminadas); filtros por tipo y tabla antes/después + justificación LLM (tarjetas apiladas en mobile). El estado de la curación sale de `curationStatus` en `GET /api/audit/summary`; mientras sea `pending` o `running` la vista se refresca periódicamente y muestra métricas parciales.
- **Traducción con IA (ficha):** desplegable de idioma junto al título “Sinopsis” que traduce la sinopsis y las reseñas visibles (ver §8).
- **Estados:** skeletons, estados vacíos con acción, errores con reintento, placeholders para imágenes faltantes y avisos superiores con `aria-live` (ver §7).

---

## 7. Avisos superiores y funcionalidades bloqueadas (`423`)

El frontend no consulta un estado global del sistema. Descubre si cada funcionalidad está operativa por la respuesta de sus propios endpoints; `recommendation-service` e `interaction-service` responden `423` (con `Retry-After`, por defecto 10 s) mientras no estén listos.

### Sonda global al cargar la app

Para que los avisos de espera aparezcan en cualquier página (también en `/movies`, que no consume esos endpoints), el shell de la app hace una única sonda liviana al cargar:

| Funcionalidad | Sonda | Resultado |
|---|---|---|
| Recomendaciones | `GET /api/recommendations` (sin `userId`: populares) | `423` mientras el índice se construye. |
| Interacciones | `GET /api/interactions?movieId=000000000000000000000000&userId=usr_0001` | `423` mientras no estén habilitadas; ya habilitadas, `200 {"review": null}`. |

- La sonda de interacciones usa identificadores fijos con formato válido para pasar la validación del Gateway (ObjectId de 24 hex y `usr_XXXX`); `interaction-service` responde `423` antes de validar o consultar datos, y la película inexistente no tiene reseñas, así que no depende del dataset.
- Ante `423`, la funcionalidad pasa a espera exactamente igual que si una sección hubiera recibido ese `423` (mismo aviso, mismo bloqueo de secciones, detector silencioso con esa sonda y SSE). Un `2xx` o un error de red no hacen nada: cada sección sigue reaccionando a su propio endpoint.
- Los avisos no se duplican: el estado es uno por funcionalidad, sin importar cuántas sondas o secciones reporten el `423`.

### Reglas de bloqueo (solo aviso, sin cambio de layout)

| Sección | Endpoint | Ante `423` |
|---|---|---|
| Rieles “Recomendados para vos”, “Aclamadas por Starflix” y “Porque te gustó…” (home) | `GET /api/recommendations` (con y sin `userId`) y `GET /api/movies/{id}/similar` | Se ocultan y se activa el aviso de espera de recomendaciones. |
| Carrusel principal (home) | `GET /api/recommendations` | No se oculta: si todavía no tenía populares, usa películas del catálogo al azar con etiqueta neutra. |
| Riel “Películas similares” (ficha) | `GET /api/movies/{id}/similar` | Se oculta y se activa el aviso de espera de recomendaciones. |
| Reseña del usuario (ficha) | `GET /api/interactions?movieId&userId` | El formulario se muestra deshabilitado y se activa el aviso de espera de interacciones. |
| Envío de reseña (ficha) | `POST /api/interactions` | No se pierde lo escrito; la sección queda deshabilitada y se activa el aviso de espera de interacciones. |

- Una sección bloqueada por `423` **no se habilita sola**: queda oculta o deshabilitada hasta que el usuario recarga la página, aunque el backend ya esté disponible. El bloqueo aplica a toda la funcionalidad durante la vida de la página (otras fichas tampoco muestran similares hasta recargar).
- Si en la carga inicial todo responde `200`, no se muestra ningún aviso.

### Avisos

Los avisos se muestran debajo del header, en una región `role="status"` con `aria-live="polite"`. Textos:

| Funcionalidad | Espera | Disponible |
|---|---|---|
| Recomendaciones | “Se está trabajando en las recomendaciones, recibirás una notificación cuando estén disponibles.” | “Recomendaciones disponibles: recargá la página para recibir recomendaciones de películas.” |
| Interacciones | “Se está trabajando en la habilitación de las interacciones, recibirás una notificación cuando estén disponibles.” | “Interacciones disponibles: recargá la página para poder dejar reseñas y valoraciones en las películas” |

- El aviso de disponible reemplaza al de espera de la misma funcionalidad y se puede cerrar; los de espera no se cierran.
- Cada aviso en estado disponible ofrece su propio botón **Recargar**: si las dos funcionalidades están disponibles, el botón aparece en los dos avisos; si solo una lo está, únicamente en el suyo. Los avisos en espera no tienen botón.
- Fuentes del aviso de disponible:
  1. **SSE `GET /api/events`** (`text/event-stream`): eventos `recommendations.available` e `interactions.available` con data `{"dataVersion": string|null}` y keep-alive `: ping`. La SPA abre una única conexión `EventSource` para toda la app mientras exista alguna espera activa.
  2. **Detector silencioso:** mientras haya una espera activa, se reintenta en segundo plano el endpoint que dio `423` respetando `Retry-After`. Cuando responde `2xx` se muestra el aviso de disponible, sin renderizar la sección ni modificar los datos que la pintan.
- Nginx sirve `/api/events` sin buffering, caché ni compresión para no demorar los eventos.

### Banner sticky

Los avisos forman un **banner sticky**: quedan fijos justo debajo del header (también sticky, `64px`/`88px`) al hacer scroll, sin taparlo (`z-40`, por debajo del `z-50` del header y de los toasts). Fondo opaco (`starflix-surface`) con borde inferior y sombra para separarlo del contenido que pasa por debajo. Como el header ocupa el borde superior, el banner no necesita compensar `env(safe-area-inset-top)`; si el header incorpora ese padding, el `top` del banner debe sumar el mismo valor. Al estar en el flujo (no `fixed`), su alto empuja el contenido una sola vez al aparecer, sin superponerse. La región conserva `role="status"` y `aria-live="polite"`.

### “Tu reseña”

- Con un usuario activo, la ficha consulta `GET /api/interactions?movieId&userId` (`200 {"review": Review|null}`). Si existe reseña, se muestra la tarjeta **“Tu reseña”** con calificación, comentario y fecha, y el formulario queda precargado con esos valores.
- Al enviar (`202`), se muestra una confirmación clara (“¡Listo! Tu reseña se envió correctamente.”), sin mencionar colas ni estados internos, y la tarjeta se actualiza con lo enviado. El listado de reseñas de la comunidad se sigue mostrando debajo.

---

## 8. Traducción con IA y toasts

### Selector de idioma

- Ubicación: en la ficha, en la fila del título **Sinopsis** (a la derecha en desktop, debajo en mobile), con la etiqueta visible “Idioma”. Opciones: **Original** (por defecto), Español, Inglés, Portugués, Francés, Alemán e Italiano.
- Una sola selección controla la **sinopsis** (corta y extendida visibles) y las **reseñas de la página actual**. La elección dura lo que la página (no se persiste en `localStorage`, para no disparar traducciones con LLM al abrir otras fichas en sesiones futuras).
- Pedidos (`POST /api/ai/translate`, modo lote `texts`):
  - Sinopsis: `contentType: "synopsis"`, `movieTitle` y `preserveTitle: true` para conservar el título.
  - Reseñas: un solo pedido con los comentarios no vacíos de la página visible (`contentType: "review"`); la respuesta 1:1 reemplaza solo el texto del comentario. Al paginar con un idioma elegido se traduce la nueva página.
  - **Original** muestra el texto original sin pedir nada. Las traducciones se cachean en el cliente por (tipo, idioma, textos): volver a un idioma ya traducido no repite el pedido.
- Indicadores: mientras traduce, el texto original queda atenuado con pulso (skeleton sobre el propio texto, sin salto de layout) y la leyenda dice “Traduciendo al <idioma>…”. Traducido, cada bloque muestra “Sinopsis traducida al <idioma> por IA · Ver original” o “Reseñas traducidas al <idioma> por IA · Ver original”; el texto traducido lleva `lang` del idioma destino.

### Errores de traducción

Ante cualquier error del pedido se muestra **un único toast** (aunque fallen sinopsis y reseñas) y el desplegable **vuelve a “Original”** con los textos originales; no queda un idioma elegido a medias ni botón de reintento: el usuario puede volver a elegir el idioma, lo que repite el pedido.

| Respuesta | Toast |
|---|---|
| `503 UPSTREAM_UNAVAILABLE` (el Gateway no obtuvo respuesta del `ai-service`, incluido su timeout de 30 s), `504` o error de red | “La traducción tardó demasiado. Probá de nuevo en unos segundos.” |
| `503` del `ai-service` (`LLM_UNAVAILABLE`, `REPOSITORY_UNAVAILABLE`) | “El servicio de traducción no está disponible en este momento.” |
| Otro error (`400 BAD_USER_INPUT`, `500`, respuesta inválida) | “No pudimos traducir el contenido. Se muestra el texto original.” |

### Toasts

- Sistema propio, sin dependencias: `ToastProvider` + hook `useToast()`; contenedor fijo abajo a la derecha en desktop y abajo centrado en mobile (respeta `env(safe-area-inset-bottom)`), por encima del contenido.
- Región `role="status"` con `aria-live="polite"` siempre presente; cada toast tiene botón de cierre de `44px` y se cierra solo a los 6 s (la cuenta se pausa con el puntero o el foco encima). Un toast con el mismo identificador reemplaza al anterior en lugar de apilarse.

---

## 9. Accesibilidad y assets

- Landmarks semánticos, enlace “Saltar al contenido”, foco visible en `#732EE1` y navegación completa por teclado.
- Objetivos táctiles `≥44px`; sin desborde horizontal desde `320px`.
- `alt` descriptivo en posters/backdrops y `aria-label` en controles de icono y carrusel.
- Contraste mínimo WCAG AA para texto informativo y respeto de `prefers-reduced-motion` (sin avance automático del carrusel ni transiciones largas).
- Posters con `loading="lazy"`, `decoding="async"` y dimensiones explícitas; ante error o ausencia se muestra un placeholder sobre `starflix-surface` con el icono `Film` y el título (sin icono de imagen rota).
- Iconos con `lucide-react` y tipografía empaquetada sin dependencias de CDN en tiempo de ejecución.
- Revisión visual objetivo en `1440×900`, `1024×768` y `390×844`, y auditoría de accesibilidad (`axe`) sin violaciones críticas en `/`, `/movies`, `/movies/:id` y `/audit`.

---

## Referencias

- Ver [sistema-de-diseno.md](../../frontend/docs/sistema-de-diseno.md) para detalles sobre la implementación concreta en Tailwind/TSX, recetas de componentes y pendientes conocidos de `frontend/src`.
- Ver [contratos.md](contratos.md) para detalles sobre los endpoints `/api/*` consumidos por el frontend.
- Ver [integracion-api.md](../../frontend/docs/integracion-api.md) para detalles sobre la implementación del cliente HTTP, los avisos, el detector silencioso, SSE y los tests del frontend.
- Ver [catalogo.md](../specs/catalogo.md) para detalles sobre requerimientos de exploración, búsqueda, detalle y reseñas.
- Ver [identidad-usuario.md](../specs/identidad-usuario.md) para detalles sobre el selector de identidad y persistencia en cliente.
- Ver [auditoria.md](../specs/auditoria.md) para detalles sobre la ruta oculta `/audit`.
- Ver [ia.md](../specs/ia.md) para detalles sobre la traducción de sinopsis y reseñas.
