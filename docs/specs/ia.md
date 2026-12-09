# Especificación de experiencias con IA

## Generales

Agregar valor a la experiencia mediante un modelo de lenguaje (Gemini 3.5 Flash-Lite vía la API de Gemini) que traduzca dinámicamente las sinopsis y reseñas del catálogo al idioma elegido por el usuario, con caché persistida mediante `Repository`.

**Fuera de alcance de la entrega:** el asistente cinéfilo conversacional (chat, RF-16). No existe `POST /api/ai/chat` ni la interfaz ofrece un chat.

## Requerimientos

### Requerimiento: Traducción dinámica de contenidos

El sistema DEBE permitir traducir al español, o al idioma seleccionado, las sinopsis y reseñas recuperadas a través de `Repository`.

#### Escenario: Traducción de una sinopsis
- **CUANDO** el usuario elige un idioma en la ficha de una película
- **ENTONCES** el sistema devuelve la sinopsis traducida a ese idioma
- **Y** conserva los nombres propios y el título original de la película

#### Escenario: Traducción de reseñas de la comunidad
- **CUANDO** el usuario elige un idioma en la ficha de una película con reseñas visibles
- **ENTONCES** el sistema traduce los comentarios visibles en una sola solicitud por lote
- **Y** devuelve las traducciones en el mismo orden que los textos enviados
- **Y** mantiene la calificación, la fecha y los datos del autor sin alterarlos

### Requerimiento: Selección de idioma

El frontend DEBE permitir elegir el idioma de los contenidos traducidos entre la suite soportada: español, inglés, portugués, francés, alemán e italiano (`es`, `en`, `pt`, `fr`, `de`, `it`).

#### Escenario: Cambio de idioma
- **CUANDO** el usuario selecciona otro idioma disponible en el desplegable de la ficha
- **ENTONCES** la sinopsis y las reseñas visibles se traducen a ese idioma
- **Y** los textos que ya están en el idioma destino permanecen sin cambios

#### Escenario: Idioma no soportado
- **CUANDO** se solicita una traducción a un idioma fuera de la suite soportada
- **ENTONCES** el sistema responde `400 BAD_USER_INPUT` indicando los idiomas disponibles
- **Y** no invoca al proveedor de LLM

### Requerimiento: Reutilización de traducciones

El sistema DEBE almacenar las traducciones generadas en la colección `translations` (vía `Repository`) para evitar llamadas repetidas al LLM sobre el mismo contenido y el mismo idioma.

#### Escenario: Segunda solicitud del mismo texto
- **CUANDO** se solicita una traducción ya generada previamente para el mismo texto e idioma
- **ENTONCES** el sistema devuelve la traducción almacenada con `cached: true`
- **Y** no vuelve a invocar al proveedor de LLM

#### Escenario: Lote con traducciones parcialmente almacenadas
- **CUANDO** se solicita un lote de reseñas del que solo algunas ya fueron traducidas a ese idioma
- **ENTONCES** el sistema envía al LLM únicamente los textos faltantes
- **Y** persiste solo las traducciones nuevas

#### Escenario: `Repository` no disponible para la caché
- **CUANDO** `Repository` falla al leer o guardar la caché de traducciones
- **ENTONCES** el sistema traduce con el LLM y devuelve el resultado igualmente
- **Y** solo se pierde el almacenamiento de esa traducción

### Requerimiento: Degradación ante fallas del proveedor de LLM

Si el proveedor de LLM no está disponible, la traducción DEBE fallar de forma controlada, informando al usuario y sin afectar el resto de la plataforma.

#### Escenario: LLM no disponible durante una traducción
- **CUANDO** el usuario solicita una traducción y el proveedor de LLM no responde o agota los reintentos ante `429`/`5xx`
- **ENTONCES** `ai-service` responde `503 LLM_UNAVAILABLE` con `Retry-After: 10`
- **Y** la interfaz conserva el texto original y muestra un aviso de indisponibilidad temporal
- **Y** el catálogo, las reseñas y las recomendaciones siguen funcionando

#### Escenario: Vence el timeout del Gateway
- **CUANDO** `ai-service` no responde dentro de los 30 s de `AI_UPSTREAM_TIMEOUT_MS`
- **ENTONCES** `api-gateway` responde `503 UPSTREAM_UNAVAILABLE`
- **Y** la interfaz conserva el texto original y muestra un aviso

#### Escenario: Sin clave de API
- **CUANDO** `GEMINI_API_KEY` no está configurada
- **ENTONCES** la traducción responde `503 LLM_UNAVAILABLE` sin reintentos
- **Y** `GET /health` de `ai-service` sigue respondiendo `200` con `llm.status: "unconfigured"`

---

## Referencias

- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre las responsabilidades de `AI Service`.
- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre el contrato de `POST /api/ai/translate` y sus errores.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre la colección `translations` de caché.
- Ver [frontend.md](../arquitectura/frontend.md) para detalles sobre el selector de idioma de la ficha de película.
- Ver [ai-service](../../services/ai-service/README.md) para detalles sobre la implementación, los reintentos y la caché.
