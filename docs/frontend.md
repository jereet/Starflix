# Sistema de diseño del frontend

Documento de referencia para construir y revisar pantallas de Starflix sin inventar colores, medidas ni comportamientos. Describe el sistema **tal como está implementado** en `frontend/src` y las decisiones de diseño de `openspec/changes/build-starflix-platform/design.md` (D11). Cuando una receta corrige una desviación de accesibilidad del código actual, la deuda queda anotada en §14.

## 1. Principios

1. **Oscuro y cinematográfico**: el contenido manda; el fondo es casi negro y el acento violeta aparece solo en acciones y estados activos.
2. **Cuatro colores de marca**: `#1E1E1E`, `#732EE1`, `#D8D8D8` y `#656565`. Todo lo demás se deriva con mezclas, transparencias o colores semánticos de estado.
3. **Datos reales, no ficción**: no se inventan series, favoritos, calidad 4K, clasificaciones de edad, badges `NEW` ni posters. Si el dato no existe, no se muestra.
4. **Mobile-first y accesible**: foco visible, objetivos táctiles de 44 px, contraste AA, navegación por teclado y respeto por `prefers-reduced-motion`.

## 2. Fuente de verdad y mapa de archivos

| Archivo | Contenido |
|---|---|
| `frontend/src/index.css` | Tokens de color y tipografía (`@theme`), clases tipográficas, `.starflix-container`, fondo global. |
| `frontend/src/components/layout/AppShell.tsx` | Shell: header, `main` y footer. |
| `frontend/src/components/layout/Header.tsx` | Header sticky, navegación, pill de usuario y menú móvil. |
| `frontend/src/components/layout/Footer.tsx` | Footer de tres columnas y barra inferior. |
| `frontend/src/pages/*.tsx` | Composiciones de home, exploración, detalle, auditoría y 404. |
| `openspec/changes/build-starflix-platform/design.md` | Decisiones D11 (referencias, tokens, tipografía, layout, componentes, accesibilidad). |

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
| `10` | 40 | Gap del detalle y padding de página de auditoría. |
| `12` | 48 | `py` de sección móvil, `py` de página desktop. |
| `16` | 64 | `py` de sección desktop, hero móvil. |
| `24` | 96 | Hero desktop / 404. |

No se usan valores fuera de la escala salvo las medidas de componente documentadas en §5.4–§5.7 y los `clamp()` del contenedor y del título display.

### 5.2 Ritmo vertical

- Página: `py-8 md:py-12` (32/48 px). Auditoría: `py-10`.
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
| Footer | `border-t #656565/30`, `py-8 md:py-12`, `mt-auto`. |
| Página | `min-h-screen flex flex-col`. |

### 5.5 Hero y backdrop

- Altura mínima: `min-h-[min(82vh,760px)]`.
- Contenido alineado a la izquierda, ancho máximo `560px`.
- Padding vertical: `py-16 md:py-24`.
- Fondo: `#1E1E1E` con scrim vertical y glow radial `rgba(115,46,225,0.22)`–`0.25`.
- Orden: eyebrow → título display → fila de metadatos → sinopsis → CTAs.
- Backdrop de detalle: `h-[360px] md:h-[460px]`, glow radial de acento al 25 % y borde inferior `#656565/30`.

### 5.6 Grillas

| Grilla | Composición | Gap | Notas |
|---|---|---|---|
| Posters | `grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6` | `gap-6` (24 px) | Poster `aspect-[2/3]`, radio 12 px. |
| Tiles de género | `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4` | `gap-6` | Altura mínima 140 px. |
| Métricas de auditoría | `grid-cols-1 sm:grid-cols-3` | `gap-6` | Tarjetas `p-5`. |
| Detalle | `grid-cols-1 md:grid-cols-3` | `gap-10` | Contenido `md:col-span-2`, sidebar 1 columna. |
| Footer | `grid-cols-1 md:grid-cols-3` | `gap-8` | — |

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

> Los componentes todavía viven como recetas de clases dentro de las páginas. Al extraerlos a `frontend/src/components/`, deben conservar exactamente estas medidas y estados.

### 7.1 Button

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

### 7.2 Chip

```tsx
<button className="h-9 px-4 rounded-full text-xs font-semibold tracking-wide border bg-starflix-surface text-starflix-text-secondary border-starflix-border hover:border-starflix-accent hover:text-starflix-text transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent">
```

- Altura visual 36 px, radio pill, texto 12 px.
- Activo: `bg-starflix-accent text-starflix-text border-starflix-accent shadow-md`.
- Se usa para filtros de género y selector de idioma. No para navegación principal.
- Para uso táctil, el chip debe quedar dentro de un área de toque de 44 px (`min-h-11` en el contenedor o padding vertical adicional).

### 7.3 SearchField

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

### 7.4 PosterCard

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

### 7.5 SectionHeader

```tsx
<div className="mb-8">
  <h2 className="font-section-title text-starflix-text mb-2">Título</h2>
  <p className="text-sm text-starflix-text-secondary">Subtítulo opcional.</p>
</div>
```

Con enlace “Ver todo →” a la derecha, el enlace es fantasma y se alinea al baseline del título. En mobile, el enlace baja debajo del subtítulo.

### 7.6 GenreTile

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

### 7.7 MetricCard (auditoría)

```tsx
<div className="p-5 rounded-xl bg-starflix-surface border border-starflix-border">
  <span className="text-xs text-starflix-text-secondary uppercase font-semibold">Etiqueta</span>
  <p className="text-2xl font-bold text-starflix-text mt-1 tabular-nums">4.812</p>
  <div className="flex items-center gap-1 text-xs text-emerald-400 mt-2">
    <CheckCircle2 className="w-3.5 h-3.5" /> Detalle
  </div>
</div>
```

- Número en `2xl` (24 px), bold, `tabular-nums`.
- El acento se usa solo cuando la métrica es la principal (p. ej. inferencias LLM).
- El color de estado va en la línea de detalle, no en el número.

### 7.8 InfoCard (ficha técnica)

- `p-6 rounded-xl bg-starflix-surface border border-starflix-border`.
- Título `font-card-title text-sm uppercase font-bold`.
- Filas `text-xs` con `border-b border-starflix-muted/20`; etiqueta en `#D8D8D8` al 75 %, valor en `#D8D8D8`.
- En mobile se apila debajo del contenido principal.

### 7.9 UserMenu pill

- Pill `px-3 py-1.5 rounded-full bg-starflix-surface border border-starflix-border text-xs`.
- Avatar de 24 px con `bg-starflix-accent/30` e icono `User` de 14 px.
- Identificador `tabular-nums`; en mobile se oculta el texto (`hidden sm:inline`).
- Chevron de 14 px en `#656565`.
- Foco visible con anillo de 2 px en acento. El menú desplegable debe ser navegable por teclado y cerrarse con `Escape`.

### 7.10 Header

- Sticky, `z-50`, fondo `#1E1E1E`, altura 64/88 px.
- Nav desktop: enlaces `text-sm font-semibold`; activo con subrayado de 2 px en acento; inactivo al 75 %.
- Nav mobile: panel debajo del header, ítems `px-4 py-2.5 rounded text-sm font-semibold`; activo con fondo acento.
- Enlace “Saltar al contenido” visible solo con foco.
- Logo: cuadrado de 32 px con `bg-starflix-accent`, icono `Film` blanco y wordmark `Starflix` (la parte “flix” en acento).

### 7.11 Footer

- `border-t border-starflix-muted/30`, `py-8 md:py-12`.
- Logo del footer: cuadrado de 28 px (`w-7 h-7`), icono `Film` de 16 px y wordmark `text-xl`.
- Tres columnas en desktop: marca + descripción, navegación, estado de plataforma.
- Títulos de columna: `text-xs uppercase tracking-wider text-starflix-text-secondary font-semibold`.
- Enlaces: `text-xs text-starflix-text-secondary hover:text-starflix-text`.
- Barra inferior: `text-xs text-starflix-muted`, separada por `border-t border-starflix-muted/20`.

### 7.12 Hero, eyebrow y fila de metadatos

- Eyebrow: `font-eyebrow px-3 py-1 rounded bg-starflix-accent/20 border border-starflix-accent/40 text-starflix-text`, con icono de 14 px en acento.
- Título: `.font-display-title`.
- Metadatos: `.font-metadata text-xs md:text-sm`, separados por `•`; el rating va en acento con estrella de 12 px.
- Chip de año: `px-2 py-0.5 rounded bg-starflix-muted/30 border border-starflix-muted/40`.
- Sinopsis: `.font-body text-sm md:text-base text-starflix-text/80 line-clamp-3`.
- CTAs: primario “Ver ficha” y secundario “Explorar catálogo” (o “Ver reseñas” según el contexto).

### 7.13 Badge

- Solo cuando el dato existe: `NEW`, clasificación por edad, calidad o rating.
- Contorno o fondo de acento según el caso; altura y radio de chip.
- Prohibido inventar `NEW`, `4K`, `HDR` o clasificaciones si el dataset no los provee.

### 7.14 Carousel

- Controles anterior/siguiente de 44 px, indicador numérico y barras.
- Navegación por teclado; sin autoplay por defecto.
- Si se habilita autoplay: 8 s, se pausa al interactuar y se desactiva con `prefers-reduced-motion`.
- Controles en acento; el resto en tokens.

### 7.15 Feedback

| Componente | Receta | Estado |
|---|---|---|
| `Skeleton` | Bloque `bg-starflix-surface animate-pulse rounded-xl` con las dimensiones del contenido final. | Especificado; implementar al conectar datos. |
| `EmptyState` | Icono 32–48 px en `#656565`, título `.font-section-title`, texto secundario y CTA. | Especificado. |
| `ErrorState` | Igual que vacío + botón “Reintentar” y mensaje del error. | Especificado. |
| `StatusBanner` | Barra `bg-starflix-surface border border-starflix-border`, texto secundario, `aria-live="polite"`. | Especificado. |
| `ReviewForm` | Card `bg-starflix-surface`, rating 1–5, textarea, botón primario y estado pendiente/confirmación. | Especificado. |
| `ChatPanel` | Panel lateral con burbujas, historial, input y estados de carga/error. | Especificado. |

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
| System status | Banner con `aria-live="polite"`. | Informa curación/indexación; al completar, habilita acciones sin recargar. |
| Reduced motion | Sin autoplay, sin escalas ni transiciones largas. | Respetar `prefers-reduced-motion`. |

## 9. Accesibilidad

- Landmarks semánticos: `header`, `nav`, `main`, `footer`; enlace “Saltar al contenido”.
- Foco visible en acento; navegación completa por teclado.
- Objetivos táctiles de al menos 44 px. Los botones miden 48 px; los chips de 36 px se envuelven en un área de toque de 44 px.
- Contraste AA para texto informativo. `#656565` solo en bordes, iconos secundarios, placeholders y deshabilitados; nunca en párrafos ni metadatos.
- `alt` descriptivo en posters y backdrops; `aria-label` en iconos y controles de carrusel.
- `aria-live` para el estado del sistema y confirmaciones asincrónicas.
- Sin desborde horizontal desde 320 px.
- `prefers-reduced-motion` para carruseles, hover y transiciones.

## 10. Assets e imágenes

- Posters y backdrops salen de `movies.poster`; no se inventan URLs.
- `loading="lazy"`, `decoding="async"` y dimensiones explícitas para evitar saltos de layout.
- Relación de poster 2:3; backdrop libre con scrim.
- Si falta la imagen o falla la carga, placeholder de marca con el título.
- Iconos con `lucide-react`: 12–16 px inline, 20–24 px en controles, 32–48 px en estados vacíos.
- Tipografía empaquetada; sin CDN en tiempo de ejecución.
- Las imágenes de `docs/imgs_ejemplo/` **no** se incluyen en el bundle ni se sirven como assets de la aplicación.

## 11. Criterios de adaptación de `docs/imgs_ejemplo/`

Referencias: `docs/imgs_ejemplo/inicio.png`, `docs/imgs_ejemplo/movies.png` y `docs/imgs_ejemplo/banner.png`.

> Si el checkout no incluye las imágenes, los criterios de esta sección siguen siendo la fuente de verdad. Agregarlas a `docs/imgs_ejemplo/` no requiere cambios de código.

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
| Hero con carrusel | Hero estático en la implementación actual; carrusel especificado para cuando haya datos | No autoplay sin contenido real; el carrusel se habilita con el riel de destacados. |
| Footer de la referencia | Footer de tres columnas con navegación, estado y nota legal | Simplicidad y alcance del producto. |
| Pantalla de auditoría | Sin referencia directa; reutiliza el mismo lenguaje visual | La auditoría es una vista interna del sistema. |

## 12. Cómo construir una pantalla nueva

1. **Elegir la ruta y el shell**: toda pantalla pública vive dentro de `AppShell` (`Header` + `main` + `Footer`). La auditoría no se enlaza en la navegación principal del header; puede aparecer como enlace terciario en el footer.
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
- **Mantener la coherencia con D11**: si una decisión de este documento contradice `design.md`, se actualiza el documento de diseño o este archivo, pero no se dejan ambos desalineados.

## 14. Pendientes conocidos

- Las páginas usan clases arbitrarias (`bg-[#732EE1]`) en lugar de las utilidades semánticas; migrar al tocar cada archivo.
- Las etiquetas de `MetricCard`, `InfoCard` y `Footer` usan `#656565`; migrar a `text-starflix-text-secondary` para cumplir AA.
- Algunas vistas sobreescriben tamaños de `.font-page-title`, `.font-section-title` y `.font-display-title` (`text-2xl`, `text-3xl`, `text-5xl`, `text-7xl`); para pantallas nuevas usar la escala de §4.2 y corregir al tocar cada vista.
- El botón hamburguesa (40 px) y el pill de usuario (36 px) no alcanzan el área táctil de 44 px; ampliarla sin cambiar su altura visual.
- `Header` usa `animate-fadeIn`, que no está definido en `index.css`; definir la animación o reemplazarla por una transición documentada.
- `Button`, `Chip`, `PosterCard`, `SectionHeader`, `Skeleton`, `EmptyState`, `ErrorState`, `StatusBanner`, `ReviewForm` y `ChatPanel` aún no están extraídos como componentes reutilizables.
- El carrusel del hero y el riel de recomendaciones están especificados, pero la home actual es estática.
- Si las imágenes de `docs/imgs_ejemplo/` no están presentes en el checkout, agregarlas no cambia el código; los criterios de §11 siguen vigentes.
