# Sistema de diseño del frontend

Documento de referencia para construir y revisar pantallas de Starflix sin inventar colores, medidas ni comportamientos. Describe el sistema **tal como está implementado** en `frontend/src` y las decisiones de diseño de [frontend.md](../../docs/arquitectura/frontend.md). Cuando una receta todavía no tiene componente propio, queda anotada en §14.

## 1. Principios

1. **Oscuro y cinematográfico**: el contenido manda; el fondo es casi negro y el acento violeta aparece solo en acciones y estados activos.
2. **Cuatro colores de marca**: `#1E1E1E`, `#732EE1`, `#D8D8D8` y `#656565`. Todo lo demás se deriva con mezclas, transparencias o colores semánticos de estado.
3. **Datos reales, no ficción**: no se inventan series, favoritos, calidad 4K, clasificaciones de edad, badges `NEW` ni posters. Si el dato no existe, no se muestra.
4. **Mobile-first y accesible**: foco visible, objetivos táctiles de 44 px, contraste AA, navegación por teclado y respeto por `prefers-reduced-motion`.

## 2. Fuente de verdad y mapa de archivos

| Archivo | Contenido |
|---|---|
| `frontend/src/index.css` | Tokens de color y tipografía (`@theme`), clases tipográficas, `.starflix-container`, fondo global. |
| `frontend/src/components/layout/AppShell.tsx` | Shell: header, avisos superiores (`TopNotices`), `main` y footer; lanza la sonda global de disponibilidad. |
| `frontend/src/components/layout/Header.tsx` | Header sticky, navegación, pill de usuario y menú móvil. |
| `frontend/src/components/layout/Footer.tsx` | Footer compacto con marca y copyright. |
| `frontend/src/components/ui/*.tsx` | Componentes base reutilizables: `Chip`, `SearchField`, `Select`, `PosterCard`, `GenreTile`, `InfoCard`, `Pagination`, `Skeleton`, `EmptyState`, `ErrorState` y `ToastViewport`. |
| `frontend/src/components/movies/*.tsx` | `MovieRail` (riel horizontal con título, acción y estados), `MovieReviewsSection`, `ReviewForm`, `TranslatableText` y `TranslationNotice`. |
| `frontend/src/context/ToastProvider.tsx` | Estado de los toasts y hook `useToast` (`context/toastContext.ts`). |
| `frontend/src/components/home/HeroCarousel.tsx` | Carrusel principal de la home (10 slides con etiqueta de motivo: recomendaciones, populares o catálogo como respaldo). |
| `frontend/src/pages/*.tsx` | Composiciones de home, exploración, detalle, auditoría y 404. |
| `frontend/src/utils/*.ts` | Helpers compartidos: `getMoviePath`/`isMovieId` (`slug.ts`), `formatReviewDate`/`parsePageParam` (`format.ts`) y `prefersReducedMotion` (`motion.ts`). |
| `docs/arquitectura/frontend.md` | Arquitectura visual de alto nivel (rutas, tokens, tipografía, layout, componentes y accesibilidad). |

> Si se cambia un token, se actualiza `index.css` **y** este documento en el mismo cambio. Las recetas de clases de este documento son copiables tal cual.

## 3. Tokens

### 3.1 Paleta base

| Token CSS | Valor | Utilidad Tailwind | Uso permitido | Uso prohibido |
|---|---|---|---|---|
| `--color-starflix-bg` | `#1E1E1E` | `bg-starflix-bg` | Fondo global, header, footer, hero, superficies base. | — |
| `--color-starflix-accent` | `#732EE1` | `bg-starflix-accent`, `text-starflix-accent`, `border-starflix-accent`, `ring-starflix-accent` | CTA primaria, nav activa, chip activo, badge, foco, controles de carrusel, ratings. | Fondos extensos de secciones, texto de párrafo, decoración masiva. |
| `--color-starflix-text` | `#D8D8D8` | `text-starflix-text` | Texto principal, títulos, texto sobre imágenes. | — |
| `--color-starflix-muted` | `#656565` | `text-starflix-muted`, `border-starflix-muted` | Bordes, divisores, iconos secundarios, placeholders, estados deshabilitados. | Texto informativo o metadatos: su contraste sobre `#1E1E1E` es insuficiente. |

### 3.2 Tokens derivados

| Token CSS | Valor | Utilidad Tailwind | Uso |
|---|---|---|---|
| `--color-starflix-surface` | `color-mix(in srgb, #D8D8D8 6%, #1E1E1E)` | `bg-starflix-surface` | Tarjetas, chips inactivos, inputs, tiles, sidebar. |
| `--color-starflix-border` | `color-mix(in srgb, #656565 40%, transparent)` | `border-starflix-border` | Borde estándar de tarjetas, inputs y chips. |
| `--color-starflix-text-secondary` | `rgba(216, 216, 216, 0.75)` | `text-starflix-text-secondary` | Subtítulos, metadatos, texto de apoyo. |

Equivalentes con las clases usadas hoy en el código:

| Clase actual | Clase canónica |
|---|---|
| `bg-[#1E1E1E]` | `bg-starflix-bg` |
| `text-[#D8D8D8]` | `text-starflix-text` |
| `bg-[#732EE1]` | `bg-starflix-accent` |
| `text-[#656565]` | `text-starflix-muted` |
| `bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)]` | `bg-starflix-surface` |
| `border-[#656565]/40` | `border-starflix-border` |
| `text-[#D8D8D8]/75` | `text-starflix-text-secondary` |

`:root` conserva alias históricos (`--color-bg`, `--color-accent`, `--surface-elevated`, etc.) usados por los estilos base. Para clases Tailwind, la fuente de verdad son los tokens `--color-starflix-*` de `@theme`.

La migración a las utilidades canónicas es oportunista: al tocar una pantalla, se reemplazan las clases arbitrarias por los tokens. No se introducen hex nuevos.

### 3.3 Variantes de opacidad permitidas

No se inventan valores intermedios. Estas son las variantes documentadas:

| Variante | Uso |
|---|---|
| `bg-starflix-accent/10` | Glow decorativo de tiles. |
| `bg-starflix-accent/20` | Fondo de badge/eyebrow e iconos de estado. |
| `shadow-[#732EE1]/25` | Sombra de CTA primaria. |
| `bg-starflix-accent/30` | Avatar del pill de usuario. |
| `border-starflix-accent/40` | Borde de badge/eyebrow. |
| `bg-starflix-accent/90` | Hover de CTA primaria. |
| `border-starflix-muted/20` | Divisores muy sutiles (filas de ficha, barra inferior). |
| `border-starflix-muted/30` | Borde de poster, borde superior/inferior de secciones. |
| `border-starflix-muted/40` | Borde estándar (equivale a `border-starflix-border`). |
| `text-starflix-text/50` | Enlace terciario del footer. |
| `text-starflix-text/75` | Texto secundario (equivale a `text-starflix-text-secondary`). |
| `text-starflix-text/80` | Sinopsis y párrafos largos. |
| `bg-starflix-muted/20` | Hover de item de navegación móvil. |
| `bg-starflix-muted/30` | Chip de metadato sobre hero (año). |

### 3.4 Colores semánticos de estado

Fuera de la paleta de marca, solo para estados del sistema:

| Color | Uso |
|---|---|
| `emerald-500` | Punto de “servicio operativo” (`animate-pulse`). |
| `emerald-400` | Confirmación, “curado”, “verificado”. |
| `amber-400` | Advertencia, anomalías resueltas. |

No se usan como decoración ni como acento alternativo. Si se necesita un estado nuevo, se documenta aquí antes de usarlo.

### 3.5 Reglas de color

- El acento se reserva para **acciones y estados activos**; no se usa como fondo de secciones extensas.
- `#656565` nunca es texto informativo principal. Se admite en placeholders, iconos y etiquetas decorativas de baja jerarquía; no en párrafos, metadatos ni etiquetas que deban leerse. Los metadatos usan `#D8D8D8` al 75 %.
- Blanco puro (`#FFFFFF`) solo para iconos o texto sobre el acento (logo, nav móvil activa), el wordmark y el hover de énfasis en títulos de tile. No para cuerpo de texto.
- Los degradados solo se construyen con `#1E1E1E` y alfa, o con el acento como glow radial. No se inventan degradados multicolor.
- Prohibido: `#000000` como fondo, grises ajenos a la escala, rojos/azules de marca, sombras de colores no documentados.

## 4. Tipografía

### 4.1 Familia

- **Inter Variable**, empaquetada con `@fontsource-variable/inter`; sin CDN.
- Fallback: `system-ui, "Segoe UI", sans-serif`.
- `font-sans` y `font-display` apuntan a la misma familia. La jerarquía se construye con tamaño, peso y caja, no con una segunda familia.

### 4.2 Escala

| Clase | Tamaño | Peso | Interlineado | Otros | Uso |
|---|---|---|---|---|---|
| `.font-display-title` | `clamp(2.75rem, 6vw, 4.5rem)` | 800 | 0.95 | Mayúsculas, `letter-spacing: -0.01em` | Hero y 404. Una vez por pantalla. |
| `.font-page-title` | `2.25rem` (36 px) | 700 | 1.2 | — | Título de página. Uno por vista. |
| `.font-section-title` | `1.75rem` (28 px) | 700 | 1.25 | — | Título de sección. |
| `.font-card-title` | `1rem` (16 px) | 600 | 1.35 | — | Título de tarjeta/poster. |
| `.font-body` | `1rem` (16 px) | 400 | 1.6 | — | Párrafos y sinopsis. |
| `.font-metadata` | `0.875rem` (14 px) | 400 | heredado | Color secundario, `tabular-nums` | Año, duración, rating, conteos. |
| `.font-eyebrow` | `0.8125rem` (13 px) | 600 | heredado | Mayúsculas, `letter-spacing: 0.18em` | Etiqueta sobre títulos (“TU PRÓXIMA OBSESIÓN”). |

Reglas:

- Números (años, duraciones, ratings, métricas) siempre con `tabular-nums` o `.font-metadata`.
- `font-display-title` no se usa en tarjetas ni en títulos de sección.
- No se baja de `0.75rem` (12 px) para texto legible; `11px` solo se admite en la nota legal del footer.
- Sinopsis: `line-clamp-3` en hero y `max-w-2xl`/`max-w-3xl` para lectura.
- Los pesos de la escala son 400, 600, 700 y 800. Se admite 500 en controles pequeños (pill de usuario, “Saltar al contenido”) y 900 solo en el wordmark del logo.

## 5. Espaciado y layout

### 5.1 Escala

Base de 4 px (escala Tailwind). Pasos usados:

| Paso | px | Uso típico |
|---|---|---|
| `0.5` | 2 | Ajustes ópticos mínimos. |
| `1` | 4 | Separación icono/texto pequeña. |
| `1.5` | 6 | Gap interno de pill. |
| `2` | 8 | Gap entre chips, separación de metadatos. |
| `2.5` | 10 | Gap del pill de usuario. |
| `3` | 12 | Padding de badges, separación de filas. |
| `3.5` | 14 | Posición de icono en input. |
| `4` | 16 | Gap de botones, padding horizontal de chips. |
| `5` | 20 | Padding de metric cards. |
| `6` | 24 | Gap de grillas, padding de tarjetas/tiles. |
| `8` | 32 | Separación entre bloques, `py` de página móvil. |
| `10` | 40 | Gap del detalle. |
| `12` | 48 | `py` de sección móvil, `py` de página desktop. |
| `16` | 64 | `py` de sección desktop, hero móvil. |
| `24` | 96 | Hero desktop / 404. |

No se usan valores fuera de la escala salvo las medidas de componente documentadas en §5.4–§5.7 y los `clamp()` del contenedor y del título display.

### 5.2 Ritmo vertical

- Página: `py-8 md:py-12` (32/48 px).
- Sección: `py-12 md:py-16` (48/64 px).
- Encabezado de sección → contenido: `mb-8` (32 px).
- Título → subtítulo: `mb-2` (8 px).
- Bloques de formulario/filtros: `mb-8` o `mb-10`.
- Stack interno de hero: `gap-6` (24 px).
- Fila de CTAs: `gap-4` (16 px).

### 5.3 Contenedor

```css
.starflix-container {
  width: 100%;
  max-width: 1680px;
  margin-inline: auto;
  padding-inline: clamp(1rem, 4vw, 4rem);
}
```

Toda sección de página usa `.starflix-container`. El header y el footer también. No se agregan anchos máximos alternativos; para texto se limita el hijo (`max-w-2xl`, `max-w-[560px]`), no el contenedor.

### 5.4 Shell

| Elemento | Medida |
|---|---|
| Header | `h-[64px] md:h-[88px]`, sticky, `z-50`, fondo `#1E1E1E`. |
| Header al hacer scroll (>10 px) | Borde inferior `#656565/40` + `shadow-lg`. |
| `main` | `flex-1`, `id="main-content"`. |
| Footer | `border-t #656565/30`, `py-8 md:py-10`, `mt-auto`. |
| Página | `min-h-screen flex flex-col`. |

### 5.5 Hero y backdrop

- Altura mínima: `min-h-[min(82vh,760px)]`.
- Contenido alineado a la izquierda, ancho máximo `560px`.
- Padding vertical: `py-16 md:py-24`.
- Fondo: `#1E1E1E` con scrim vertical y glow radial `rgba(115,46,225,0.22)`–`0.25`.
- Orden: eyebrow → título display → fila de metadatos → sinopsis → CTAs.
- Carrusel de la home: el eyebrow muestra el motivo del slide (“Recomendada para vos”, “Porque te gustó <Título>”, “Aclamada por Starflix” o el neutro “TU PRÓXIMA OBSESIÓN”), truncado en una línea con el texto completo en `title`. Controles abajo a la izquierda: anterior/siguiente e indicadores en barra; sin contador numérico.
- Backdrop de detalle: `h-[360px] md:h-[460px]`, glow radial de acento al 25 % y borde inferior `#656565/30`.

### 5.6 Grillas

| Grilla | Composición | Gap | Notas |
|---|---|---|---|
| Posters | `grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6` | `gap-6` (24 px) | Poster `aspect-[2/3]`, radio 12 px. |
| Tiles de género | `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4` | `gap-6` | Altura mínima 140 px. |
| Detalle | `grid-cols-1 md:grid-cols-3` | `gap-10` | Contenido `md:col-span-2`, sidebar 1 columna. |

### 5.7 Radios, bordes y sombras

| Token visual | Valor | Uso |
|---|---|---|
| `rounded` | 4 px | Logo, foco de enlaces. |
| `rounded-md` | 6 px | Botones. |
| `rounded-lg` | 8 px | Input de búsqueda. |
| `rounded-xl` | 12 px | Tarjetas, posters, tiles, sidebar. |
| `rounded-full` | 9999 px | Chips, pill de usuario, avatar. |
| Borde estándar | `border-starflix-border` (`#656565` al 40 %) | Tarjetas, inputs, chips. |
| Borde sutil | `#656565/20`–`/30` | Divisores, bordes de sección, poster. |
| Sombra estándar | `shadow-md` / `shadow-lg` | Header al scroll, chip activo. |
| Sombra de acento | `shadow-lg shadow-[#732EE1]/25` | CTA primaria. |

## 6. Breakpoints

Se usan los breakpoints por defecto de Tailwind, mobile-first:

| Token | Ancho mínimo | Cambios principales |
|---|---|---|
| base | 0 | 1 columna; header 64 px; menú hamburguesa; grilla de posters 2 columnas. |
| `sm` | 640 px | Tiles 2 columnas; posters 3 columnas; se muestra el identificador de usuario. |
| `md` | 768 px | Header 88 px; navegación desktop; posters 4 columnas; detalle en 3 columnas; footer 3 columnas. |
| `lg` | 1024 px | Tiles 4 columnas. |
| `xl` | 1280 px | Posters 5 columnas. |
| `2xl` | 1536 px | Posters 6 columnas. |

Objetivos de revisión: **1440×900**, **1024×768** y **390×844**. Soporte mínimo: **320 px** sin desborde horizontal.

## 7. Componentes base

> Las recetas de esta sección están implementadas como componentes en `frontend/src/components/` (ver §2), salvo `Button`, `SectionHeader` y `Badge`, que son recetas de clases aplicadas dentro de los componentes y páginas (no existen como componentes). Cualquier cambio de medidas o estados se hace en el componente **y** en esta sección.

### 7.1 Button (receta de clases)

**Primario**

```tsx
<button className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent">
```

- Altura 48 px, padding horizontal 24 px, radio 6 px.
- Icono 16 px (`w-4 h-4`).
- Foco: anillo de 2 px en acento.

**Secundario**

```tsx
<button className="h-12 px-6 rounded-md bg-starflix-text text-starflix-bg font-semibold inline-flex items-center gap-2 hover:bg-starflix-text/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent">
```

**Fantasma / enlace**

```tsx
<button className="text-sm font-semibold text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded">
```

Reglas: un solo primario por bloque de acciones; el secundario no compite en color; el fantasma se usa para “Volver”, “Ver todo →” y acciones terciarias. Deshabilitado: `opacity-50 cursor-not-allowed` + `aria-disabled` + motivo visible.

### 7.2 Chip (`components/ui/Chip.tsx`)

```tsx
<button className="h-9 px-4 rounded-full text-xs font-semibold tracking-wide border bg-starflix-surface text-starflix-text-secondary border-starflix-border hover:border-starflix-accent hover:text-starflix-text transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent">
```

- Altura visual 36 px, radio pill, texto 12 px.
- Activo: `bg-starflix-accent text-starflix-text border-starflix-accent shadow-md`.
- Se usa para filtros de género. No para navegación principal ni para el selector de idioma (que usa `Select`, §7.15).
- Para uso táctil, el chip debe quedar dentro de un área de toque de 44 px (`min-h-11` en el contenedor o padding vertical adicional).

### 7.3 SearchField (`components/ui/SearchField.tsx`)

```tsx
<div className="relative flex-1">
  <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-starflix-muted" aria-hidden="true" />
  <input
    type="search"
    className="w-full h-11 pl-10 pr-4 rounded-lg bg-starflix-surface border border-starflix-border text-starflix-text placeholder:text-starflix-muted text-sm focus:outline-none focus:border-starflix-accent focus:ring-1 focus:ring-starflix-accent transition-colors"
  />
</div>
```

- Altura 44 px, radio 8 px, icono 16 px a 14 px del borde.
- Placeholder en `#656565`; texto en `#D8D8D8`.
- Foco: borde + anillo de 1 px en acento.

### 7.4 PosterCard (`components/ui/PosterCard.tsx`)

```tsx
<Link to={`/movies/${id}`} className="group flex flex-col rounded-xl overflow-hidden focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent">
  <div className="relative aspect-[2/3] w-full rounded-xl overflow-hidden bg-starflix-surface border border-starflix-muted/30 group-hover:border-starflix-accent transition-all">
    {/* width/height explícitos; cualquier par con relación 2:3 evita saltos de layout */}
    <img src={poster} alt={title} loading="lazy" decoding="async" width={400} height={600} className="w-full h-full object-cover" />
    <div className="absolute inset-0 bg-gradient-to-t from-starflix-bg via-starflix-bg/20 to-transparent opacity-80" />
    <div className="absolute bottom-3 left-3 right-3">
      <p className="font-card-title text-xs uppercase tracking-tight text-starflix-text font-bold line-clamp-1">{title}</p>
    </div>
  </div>
  <div className="pt-2 px-1">
    <p className="font-metadata text-xs text-starflix-text-secondary flex items-center justify-between">
      <span>{year} • {genre}</span>
      <span className="inline-flex items-center gap-1 text-starflix-accent font-semibold">
        <Star className="w-3 h-3 fill-current" /> {rating}
      </span>
    </p>
  </div>
</Link>
```

- Relación 2:3, radio 12 px, scrim inferior.
- Título superpuesto en mayúsculas (12 px, 700) y metadatos debajo (12 px).
- Hover: borde acento; la imagen puede escalar a 1.05 en 300 ms.
- Si falta la imagen: placeholder con `bg-starflix-surface`, icono `Film` en `#656565` y el título. Nunca icono de imagen rota.

### 7.5 SectionHeader (receta de clases)

```tsx
<div className="mb-8">
  <h2 className="font-section-title text-starflix-text mb-2">Título</h2>
  <p className="text-sm text-starflix-text-secondary">Subtítulo opcional.</p>
</div>
```

Con enlace “Ver todo →” a la derecha, el enlace es fantasma y se alinea al baseline del título. En mobile, el enlace baja debajo del subtítulo. No tiene componente propio: `MovieRail` implementa su encabezado (título + `headerAction`) y la sección “Según tu estado de ánimo” de la home usa la receta directamente.

### 7.6 GenreTile (`components/ui/GenreTile.tsx`)

```tsx
<Link className="group relative p-6 rounded-xl bg-starflix-surface border border-starflix-border hover:border-starflix-accent transition-all duration-200 overflow-hidden flex flex-col justify-end min-h-[140px] focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent">
  <div className="absolute top-0 right-0 w-24 h-24 bg-starflix-accent/10 rounded-full blur-2xl group-hover:bg-starflix-accent/20 transition-all" />
  <span className="text-xs font-semibold uppercase tracking-wider text-starflix-accent mb-1">Descripción corta</span>
  <h3 className="text-lg font-bold text-starflix-text group-hover:text-white transition-colors">Género →</h3>
</Link>
```

- Altura mínima 140 px, padding 24 px.
- Glow decorativo de 96 px con `blur-2xl` (40 px) en la esquina superior derecha.
- Enlaza a `/movies?genre=...` con el género codificado en la URL.

### 7.7 InfoCard (ficha técnica, `components/ui/InfoCard.tsx`)

- `p-6 rounded-xl bg-starflix-surface border border-starflix-border`.
- Título `font-card-title text-sm uppercase font-bold`.
- Filas `text-xs` con `border-b border-starflix-muted/20`; etiqueta en `#D8D8D8` al 75 %, valor en `#D8D8D8`.
- En mobile se apila debajo del contenido principal.

### 7.8 UserMenu pill

- Pill `px-3 py-1.5 rounded-full bg-starflix-surface border border-starflix-border text-xs`.
- Avatar de 24 px con `bg-starflix-accent/30` e icono `User` de 14 px.
- Identificador `tabular-nums`; en mobile se oculta el texto (`hidden sm:inline`).
- Chevron de 14 px en `#656565`.
- Foco visible con anillo de 2 px en acento. El menú desplegable debe ser navegable por teclado y cerrarse con `Escape`.

### 7.9 Header

- Sticky, `z-50`, fondo `#1E1E1E`, altura 64/88 px.
- Nav desktop: enlaces `text-sm font-semibold`; activo con subrayado de 2 px en acento; inactivo al 75 %.
- Nav mobile: panel debajo del header, ítems `px-4 py-2.5 rounded text-sm font-semibold`; activo con fondo acento.
- Enlace “Saltar al contenido” visible solo con foco.
- Logo: imagen `logo.png` (28/44 px de alto) y wordmark `Starflix` (la parte “flix” en acento).

### 7.10 Footer

- `border-t border-starflix-muted/30`, `py-8 md:py-10`.
- Una sola fila: marca a la izquierda y copyright a la derecha (`flex items-center justify-between gap-4`).
- Logo del footer: imagen `logo.png` de 28 px (`h-7`) y wordmark `text-xl`.
- Copyright: `text-[11px] sm:text-xs text-starflix-muted text-right leading-tight`.

### 7.11 Hero, eyebrow y fila de metadatos

- Eyebrow: `font-eyebrow px-3 py-1 rounded bg-starflix-accent/20 border border-starflix-accent/40 text-starflix-text`, solo texto (la etiqueta del motivo del slide no lleva ícono); únicamente el eyebrow del estado vacío conserva el ícono `Film`.
- Título: `.font-display-title`.
- Metadatos: `.font-metadata text-xs md:text-sm`, separados por `•`; el rating va en acento con estrella de 12 px.
- Chip de año: `px-2 py-0.5 rounded bg-starflix-muted/30 border border-starflix-muted/40`.
- Sinopsis: `.font-body text-sm md:text-base text-starflix-text/80 line-clamp-3`.
- CTAs: primario “Ver ficha” y secundario “Explorar catálogo” (o “Ver reseñas” según el contexto).

### 7.12 Badge (receta de clases)

- Solo cuando el dato existe: clasificación por edad (`rated`) o rating. Se aplica con clases en el hero, la ficha y `PosterCard`; no hay componente propio.
- Contorno o fondo de acento según el caso; altura y radio de chip.
- Prohibido inventar `NEW`, `4K`, `HDR` o clasificaciones si el dataset no los provee.

### 7.13 Carousel (`components/home/HeroCarousel.tsx`)

- Carrusel principal de la home con 10 slides (`slides: HeroSlide[]`, ver `utils/homeCarousel.ts`); la composición por usuario y el fallback de catálogo están en [frontend.md](../../docs/arquitectura/frontend.md) §6.
- Controles anterior/siguiente de 44 px y barras seleccionables (`aria-current` en la activa); sin indicador numérico visible. Cada slide es un `group` con `aria-roledescription="slide"` y nombre “N de 10: Título”.
- Navegación por teclado con flechas izquierda/derecha.
- Avance automático cada 15 s; las barras muestran el progreso del intervalo. Con `prefers-reduced-motion` no hay avance automático (la barra activa queda llena, sin animación) ni transiciones de slide; la navegación es solo manual.
- Eyebrow con el motivo del slide (“Recomendada para vos”, “Porque te gustó <Título>”, “Aclamada por Starflix”) o el neutro “TU PRÓXIMA OBSESIÓN” para el respaldo de catálogo.
- Estados: skeleton mientras carga, bienvenida de marca si no hay películas y error con “Reintentar”.
- Controles en acento; el resto en tokens.

### 7.14 Feedback

| Componente | Receta | Estado |
|---|---|---|
| `Skeleton` | Bloque `bg-starflix-surface animate-pulse rounded-xl` con las dimensiones del contenido final (`PosterCardSkeleton`, `MoviesGridSkeleton`, `ReviewsListSkeleton`, `MovieDetailSkeleton`, `HeroSkeleton`). | Implementado (`components/ui/Skeleton.tsx`). |
| `EmptyState` | Icono 32–48 px en `#656565`, título `.font-section-title`, texto secundario y CTA. | Implementado (`components/ui/EmptyState.tsx`). |
| `ErrorState` | Igual que vacío + botón “Reintentar” y mensaje del error. | Implementado (`components/ui/ErrorState.tsx`). |
| `TopNotices` | Banner sticky bajo el header (`sticky top-16 md:top-[88px] z-40`: queda fijo al hacer scroll sin tapar el header `z-50`): barra opaca `bg-starflix-surface border-b border-starflix-border shadow-md`, punto ámbar en espera, `CheckCircle2` esmeralda en disponible y cerrar (44 px) en los de disponible. Botón “Recargar” (primario chico) en cada aviso de disponible (en los dos si ambas funcionalidades lo están); los de espera no tienen botón. Región `role="status"` + `aria-live="polite"`. | Implementado (`components/layout/TopNotices.tsx`). |
| `ReviewForm` | Card `bg-starflix-surface`, tarjeta “Tu reseña” con borde acento, rating 1–5, textarea, botón primario, estado de envío y confirmación (“¡Listo! Tu reseña se envió correctamente.”). | Implementado (`components/movies/ReviewForm.tsx`). |
| `Toast` | Ver §7.16. | Implementado (`components/ui/ToastViewport.tsx`). |
| `TranslationNotice` | Leyenda `font-metadata text-xs` secundaria con icono `Languages` (14 px, acento): “Sinopsis/Reseñas traducidas al <idioma> por IA · Ver original” (o “Traduciendo al <idioma>…”); “Ver original” es fantasma subrayado con área de 44 px. | Implementado (`components/movies/TranslationNotice.tsx`). |
| `TranslatableText` | Párrafo que muestra la traducción (con `lang` destino) o el original; mientras traduce, el original queda `opacity-50 animate-pulse` (skeleton sobre el texto, sin salto de layout; sin pulso con `prefers-reduced-motion`) y `aria-busy`. | Implementado (`components/movies/TranslatableText.tsx`). |

### 7.15 Select (`components/ui/Select.tsx`)

Desplegable de selección única extraído del patrón visual de `UserMenu` (§7.8).

```tsx
<Select
  label="Idioma"
  icon={<Languages className="w-3.5 h-3.5 text-starflix-accent" aria-hidden="true" />}
  value={value}
  options={[{ value: 'original', label: 'Original' }, { value: 'es', label: 'Español' }]}
  onChange={setValue}
/>
```

- Etiqueta visible `text-xs font-semibold text-starflix-text-secondary` con icono opcional.
- Disparador: área táctil `min-h-11` con pill `h-9 pl-3.5 pr-3 rounded-full bg-starflix-surface border border-starflix-border text-xs font-semibold`, chevron de 14 px en `#656565` que rota al abrir; hover y abierto con borde acento; foco con anillo de 2 px en acento.
- Panel: `absolute top-full mt-1 min-w-48 rounded-xl bg-starflix-bg border border-starflix-border shadow-lg p-1.5`, alineado a la derecha por defecto (`align`).
- Opciones `min-h-11 px-3 rounded-lg text-xs font-semibold`; seleccionada `bg-starflix-accent/20` + `Check` de 16 px en acento; resaltada `bg-starflix-surface` con anillo interno de 1 px en acento.
- Accesibilidad (patrón listbox de WAI-ARIA): botón con `aria-haspopup="listbox"`, `aria-expanded`, `aria-controls` y nombre “<etiqueta> <valor>” (`aria-labelledby`); al abrir, el foco pasa a la lista (`role="listbox"`, `aria-activedescendant`). Teclas: flechas (también abren desde el botón), Inicio/Fin, Enter/Espacio eligen, Escape cierra y devuelve el foco, Tab y clic afuera cierran.
- Deshabilitado: `opacity-50 cursor-not-allowed`.

### 7.16 Toast (`context/ToastProvider.tsx` + `components/ui/ToastViewport.tsx`)

- Contenedor `fixed z-50`: abajo centrado en mobile (`inset-x-4`, `bottom` con `env(safe-area-inset-bottom)` y mínimo 16 px) y abajo a la derecha desde `sm` (`right-6 bottom-6`); apila con `gap-3`.
- Toast: `w-full sm:w-96 rounded-xl bg-starflix-bg border border-starflix-border shadow-lg`, icono de 20 px (`AlertTriangle` `amber-400` en error, `Info` acento, `CheckCircle2` `emerald-400` en éxito), mensaje `text-sm text-starflix-text` y botón cerrar de 44 px (“Cerrar notificación”).
- Comportamiento: auto-cierre a los 6 s (configurable o desactivable), pausa con hover o foco, cierre manual; mismo `id` reemplaza en lugar de duplicar.
- Región `role="status"` + `aria-live="polite"` (“Notificaciones”) siempre presente.
- Uso: errores transitorios y confirmaciones que no pertenecen a una sección; los estados de una sección siguen usando `ErrorState`/`EmptyState`, y la disponibilidad de funcionalidades, `TopNotices`.

## 8. Estados

| Estado | Regla visual | Regla de comportamiento |
|---|---|---|
| Default | Tokens base. | — |
| Hover | Acento al 90 % en botones; borde acento en tarjetas/chips; texto a blanco solo en títulos de tile. | `transition-colors` 200 ms o `transition-all` 200–300 ms. |
| Focus visible | Anillo de 2 px en `#732EE1`, sin `outline` nativo. | Obligatorio en todo elemento interactivo; no se elimina el foco. |
| Active / selected | Fondo acento, texto `#D8D8D8` (blanco en nav móvil activa), borde acento. | Chip, nav móvil, tab. |
| Disabled | `opacity-50`, `cursor-not-allowed`. | `aria-disabled="true"` + motivo visible; no se dispara la acción. |
| Loading | Skeleton con las dimensiones finales; `animate-pulse`; punto de estado. | No bloquear toda la pantalla si solo carga una sección. |
| Empty | Icono, título, explicación y acción. | No mostrar una grilla vacía sin contexto. |
| Error | Mensaje claro + “Reintentar”. | No exponer stack traces; mantener navegación. |
| Missing image | Placeholder `bg-starflix-surface` + icono `Film` + título. | `alt` descriptivo; sin icono de imagen rota. |
| Funcionalidad bloqueada (`423`) | Aviso superior con `aria-live="polite"`; la sección se oculta (rieles) o se deshabilita (reseña). | Solo aviso: la sección no se habilita sola; al estar disponible se pide recargar la página. |
| Reduced motion | Sin avance automático del carrusel, sin escalas ni transiciones largas. | Respetar `prefers-reduced-motion`. |

## 9. Accesibilidad

- Landmarks semánticos: `header`, `nav`, `main`, `footer`; enlace “Saltar al contenido”.
- Foco visible en acento; navegación completa por teclado.
- Objetivos táctiles de al menos 44 px. Los botones miden 48 px; los chips de 36 px se envuelven en un área de toque de 44 px.
- Contraste AA para texto informativo. `#656565` solo en bordes, iconos secundarios, placeholders y deshabilitados; nunca en párrafos ni metadatos.
- `alt` descriptivo en posters y backdrops; `aria-label` en iconos y controles de carrusel.
- `aria-live` para los avisos superiores y las confirmaciones asincrónicas.
- Sin desborde horizontal desde 320 px.
- `prefers-reduced-motion`: el carrusel no avanza solo y se omiten escalas en hover y transiciones largas.

## 10. Assets e imágenes

- Posters y backdrops salen de `movies.poster`; no se inventan URLs.
- `loading="lazy"`, `decoding="async"` y dimensiones explícitas para evitar saltos de layout.
- Relación de poster 2:3; backdrop libre con scrim.
- Si falta la imagen o falla la carga, placeholder de marca con el título.
- Iconos con `lucide-react`: 12–16 px inline, 20–24 px en controles, 32–48 px en estados vacíos.
- Tipografía empaquetada; sin CDN en tiempo de ejecución.
- Los únicos assets propios son `src/assets/logo.png` (logo de header y footer) y `public/favicon.png`.
- Las imágenes de referencia de diseño (§11) **no** se incluyen en el bundle ni se sirven como assets de la aplicación.

## 11. Criterios de adaptación de las referencias visuales

Las referencias visuales usadas para el diseño (pantallas de inicio, exploración y banner de un catálogo de streaming) no forman parte del repositorio; los criterios de esta sección son la fuente de verdad.

### 11.1 Qué se toma

- **Tono**: fondo oscuro y atmósfera cinematográfica; el acento violeta es la traducción de marca de ese tono.
- **Jerarquía**: hero con título display, metadatos y CTAs; secciones con título y grilla.
- **Densidad**: grilla de posters compacta, chips de filtro y tarjetas con scrim.
- **Composición**: header sticky, hero a la izquierda, rieles/grillas, footer sobrio.
- **Lenguaje visual**: títulos en mayúsculas, chips tipo pill, posters 2:3, scrims para legibilidad.

### 11.2 Qué no se toma

- Textos, títulos, sinopsis y posters ficticios de las imágenes.
- Series, “Mi lista”, favoritos, reproducción de video, “Continuar viendo” y barras de progreso.
- Clasificaciones de edad, calidad 4K/HDR o badges `NEW` si el dataset no los provee.
- Pixel-perfect: las referencias no son un contrato de medidas.

### 11.3 Reglas de decisión

1. Si un dato no existe en el dataset, no se muestra ni se simula.
2. Si una función no está en el alcance (series, favoritos, playback), no se agrega al frontend.
3. Si la referencia usa un patrón que no tiene equivalente funcional, se adapta al equivalente más cercano (p. ej. chips de género en lugar de tipos de contenido).
4. Las diferencias se registran en la tabla siguiente y se revisan en 1440×900, 1024×768 y 390×844.

### 11.4 Diferencias deliberadas respecto de las referencias

| Elemento de la referencia | Decisión en Starflix | Motivo |
|---|---|---|
| Navegación con Inicio / Series / Películas / Mi lista | Solo **Inicio** y **Películas** | El alcance es un catálogo de películas; no hay series ni lista personal. |
| CTA “Reproducir” | CTA **“Ver ficha”** (y “Ver reseñas” según contexto) | No hay reproducción de video en el alcance. |
| Filas de “Continuar viendo” o “Mi lista” | Riel de recomendaciones y tiles de género | No hay playback ni lista; las recomendaciones sí son parte del sistema. |
| Chips por tipo de contenido | Chips por **género** | El catálogo se filtra por género; es el dato disponible. |
| Badges de edad, 4K, HDR, `NEW` | Solo si el dato existe; por defecto no se muestran | Evitar inventar metadatos. |
| Posters y títulos ficticios | Posters y títulos reales del dataset, con placeholder si faltan | Contenido real y fallbacks de marca. |
| Tipografía de la referencia | **Inter Variable** empaquetada | Disponibilidad sin CDN y coherencia con el resto del producto. |
| Acento de la referencia | Acento **violeta `#732EE1`** | Identidad propia de Starflix. |
| Densidad y cantidad de columnas de la referencia | Contenedor de 1680 px y grilla 2/3/4/5/6 | Adaptación al viewport y al tamaño real del catálogo. |
| Hero con carrusel | Carrusel con las destacadas reales del catálogo | Sin contenido real se muestra la bienvenida de marca, sin carrusel ni autoplay. |
| Footer de la referencia | Footer compacto con marca y copyright | Simplicidad y alcance del producto. |

## 12. Cómo construir una pantalla nueva

1. **Elegir la ruta y el shell**: toda pantalla pública vive dentro de `AppShell` (`Header` + `main` + `Footer`).
2. **Abrir con `.starflix-container`** y aplicar el ritmo de página (`py-8 md:py-12`) o de sección (`py-12 md:py-16`).
3. **Elegir la jerarquía tipográfica**: un `.font-page-title`, secciones con `.font-section-title`, tarjetas con `.font-card-title`, cuerpo con `.font-body`, metadatos con `.font-metadata`.
4. **Usar solo tokens**: `bg-starflix-bg`, `bg-starflix-surface`, `text-starflix-text`, `text-starflix-text-secondary`, `text-starflix-muted`, `bg-starflix-accent`, `border-starflix-border`. Las variantes de opacidad permitidas están en §3.3.
5. **Reutilizar componentes base** de §7 antes de crear uno nuevo. Si se crea, documentar su receta y sus estados aquí.
6. **Definir los estados**: default, hover, focus-visible, active, disabled, loading, empty, error y missing image. Ninguna pantalla se considera terminada sin vacío y error.
7. **Resolver responsive** con la matriz de §6 y verificar 320/390/768/1024/1280/1440/1536 px.
8. **Revisar accesibilidad**: foco, teclado, `alt`, `aria-label`, contraste y `prefers-reduced-motion`.
9. **Comparar con las referencias** y registrar cualquier diferencia deliberada en §11.4.

Plantilla mínima:

```tsx
export function NuevaPagina() {
  return (
    <div className="starflix-container py-8 md:py-12 flex-1">
      <header className="max-w-2xl mb-8">
        <p className="font-eyebrow text-starflix-accent mb-2">SECCIÓN</p>
        <h1 className="font-page-title text-starflix-text mb-2">Título de la pantalla</h1>
        <p className="text-sm text-starflix-text-secondary">
          Subtítulo breve con el propósito de la vista.
        </p>
      </header>

      <section aria-labelledby="seccion-1" className="mb-10">
        <h2 id="seccion-1" className="font-section-title text-starflix-text mb-4">
          Título de sección
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Tarjetas con bg-starflix-surface border border-starflix-border rounded-xl */}
        </div>
      </section>
    </div>
  )
}
```

### Checklist de aceptación

- [ ] No hay colores fuera de §3.1–§3.5.
- [ ] No hay medidas fuera de §5 y §7 salvo `clamp()` documentados.
- [ ] Se usan las clases tipográficas de §4.2, no tamaños sueltos.
- [ ] Los componentes siguen las recetas de §7.
- [ ] Están cubiertos los estados de §8 (como mínimo vacío y error).
- [ ] Funciona a 390 px sin desborde horizontal.
- [ ] Foco visible y navegación por teclado.
- [ ] Las diferencias con las referencias están en §11.4.

## 13. Reglas de contribución

- **No inventar colores**: si falta un color, se agrega como token en `index.css` y se documenta aquí; no se usa un hex suelto.
- **No inventar medidas**: usar la escala de §5 y las medidas de componente de §7. Si se necesita una medida nueva, se justifica y se agrega a la tabla.
- **Preferir utilidades semánticas** (`bg-starflix-surface`) sobre valores arbitrarios (`bg-[color-mix(...)]`).
- **Extraer componentes** cuando una receta se repite en dos o más pantallas; conservar nombre, medidas y estados.
- **No usar las referencias como assets** ni copiar textos/pósters de ellas.
- **Mantener la coherencia con la arquitectura del frontend**: si una decisión de este documento contradice [frontend.md](../../docs/arquitectura/frontend.md), se actualiza uno u otro para no dejar ambos desalineados.

## 14. Pendientes conocidos

- `Button`, `SectionHeader` y `Badge` no tienen componente propio: se aplican como recetas de clases (§7.1, §7.5 y §7.12). Extraerlos cuando haga falta cambiar su receta en más de un lugar.

---

## Referencias

- Ver [frontend.md](../../docs/arquitectura/frontend.md) para detalles sobre la arquitectura visual de alto nivel, rutas y accesibilidad de la SPA.
- Ver [README.md](../README.md) para detalles sobre el stack, responsabilidades y dependencias del servicio `frontend`.
