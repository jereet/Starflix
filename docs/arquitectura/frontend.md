# Sistema de Diseño y Arquitectura del Frontend

Especificación visual, de rutas, componentes y accesibilidad de la SPA de Starflix (`React 19 + Vite + TypeScript + React Router + TanStack Query + Tailwind CSS`).

---

## 1. Rutas y arquitectura de información

| Ruta | Propósito |
|---|---|
| `/` | Home con hero destacado, riel de recomendaciones personalizadas y acceso por género. |
| `/movies` | Exploración completa con búsqueda, filtros por género y paginación (estado reflejado en URL). |
| `/movies/:id` | Ficha de detalle, sinopsis, reparto, director, reseñas paginadas, formulario de valoración/reseña y películas similares. |
| `/audit` | Panel de auditoría de curación (fuera de la navegación pública): métricas macro, filtros por tipo y tabla de antes/después con justificación del LLM. |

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

- `Button`: primario (`#732EE1` / `#D8D8D8`), secundario (`#D8D8D8` / `#1E1E1E`) y fantasma; altura `48px`, radio `6px`, foco visible `2px` en `#732EE1`.
- `Chip`: pill de `36px`, borde `#656565`, activo `#732EE1` (filtros y selector de idioma).
- `Badge`: `NEW`, clasificación por edad, calidad y rating solo cuando el dato exista (no se inventan).
- `PosterCard`: imagen con scrim inferior, título superpuesto en mayúsculas y metadatos debajo (`año • género`).
- `SectionHeader`: título, subtítulo opcional y enlace “Ver todo →”.
- `Carousel`: controles anterior/siguiente, indicador numérico y barras; navegación por teclado; sin autoplay por defecto (si se activa: 8 s, pausa al interactuar y desactivado con `prefers-reduced-motion`).
- `UserMenu`: pill con avatar, identificador activo y chevron con selector buscable.
- Otros: `SearchField`, `StatusBanner`, `Skeleton`, `EmptyState`, `ErrorState`, `ReviewForm`, `ChatPanel`, `Footer`.

---

## 6. Composición de pantallas y estados

- **Home `/`:** header, hero con backdrop, eyebrow (“TU PRÓXIMA OBSESIÓN” / “RECOMENDADO PARA VOS”), título display, metadatos disponibles, sinopsis 2–3 líneas, CTAs “Ver ficha” / “Ver reseñas”; riel “Recomendadas para vos” (se oculta si no hay datos); sección “Según tu estado de ánimo” con 4 tiles de género hacia `/movies?genre=...`; footer.
- **Exploración `/movies`:** título “Encontrá tu próxima favorita”, subtítulo, chips de género, grilla responsive y paginación accesible.
- **Detalle `/movies/:id`:** backdrop con scrim, poster, metadatos, sinopsis corta y extendida, reparto y director; CTAs “Escribir reseña” y “Ver similares”; formulario, listado paginado de reseñas y riel de similares.
- **Auditoría `/audit`:** tarjetas de métricas con números en acento, filtros por tipo y tabla antes/después + justificación LLM (tarjetas apiladas en mobile).
- **Asistente y traducción:** chat cinéfilo en panel lateral con historial y estados de carga/error; selector de idioma mediante chip en header o ficha.
- **Estados:** skeletons, estados vacíos con acción, errores con reintento, placeholders para imágenes faltantes y banner de estado con `aria-live`.

---

## 7. Accesibilidad y assets

- Landmarks semánticos, enlace “Saltar al contenido”, foco visible en `#732EE1` y navegación completa por teclado.
- Objetivos táctiles `≥44px`; sin desborde horizontal desde `320px`.
- `alt` descriptivo en posters/backdrops y `aria-label` en controles de icono y carrusel.
- Contraste mínimo WCAG AA para texto informativo y respeto de `prefers-reduced-motion`.
- Posters con `loading="lazy"`, `decoding="async"` y dimensiones explícitas; ante error o ausencia se muestra placeholder con el título sobre `#656565` (sin icono de imagen rota).
- Iconos con `lucide-react` y tipografía empaquetada sin dependencias de CDN en tiempo de ejecución.
- Revisión visual objetivo en `1440×900`, `1024×768` y `390×844`, y auditoría de accesibilidad (`axe`) sin violaciones críticas en `/`, `/movies`, `/movies/:id` y `/audit`.

---

## Referencias

- Ver [sistema-de-diseno.md](../../frontend/docs/sistema-de-diseno.md) para detalles sobre la implementación concreta en Tailwind/TSX, recetas de componentes y pendientes conocidos de `frontend/src`.
- Ver [contratos.md](contratos.md) para detalles sobre los endpoints `/api/*` consumidos por el frontend.
- Ver [catalogo.md](../specs/catalogo.md) para detalles sobre requerimientos de exploración, búsqueda, detalle y reseñas.
- Ver [identidad-usuario.md](../specs/identidad-usuario.md) para detalles sobre el selector de identidad y persistencia en cliente.
- Ver [auditoria.md](../specs/auditoria.md) para detalles sobre la ruta oculta `/audit`.
- Ver [ia.md](../specs/ia.md) para detalles sobre selector de idioma y panel de chat cinéfilo.
