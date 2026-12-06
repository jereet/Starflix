# Especificación de experiencias con IA

## Generales

Agregar valor a la experiencia (capacidades deseables) mediante un modelo de lenguaje que traduzca contenidos del catálogo y sostenga un asistente cinéfilo conversacional basado en los datos reales del sistema.

## Requerimientos

### Requerimiento: Traducción dinámica de contenidos

El sistema DEBE permitir traducir al español, o al idioma seleccionado, las sinopsis y reseñas recuperadas a través de `Repository`.

#### Escenario: Traducción de una sinopsis
- **CUANDO** el usuario solicita ver la sinopsis de una película en español
- **ENTONCES** el sistema devuelve el texto traducido
- **Y** conserva los nombres propios y el título original de la película

#### Escenario: Traducción de reseñas de la comunidad
- **CUANDO** el usuario solicita traducir las reseñas de una película
- **ENTONCES** el sistema devuelve los comentarios en el idioma elegido
- **Y** mantiene la calificación y los datos del autor sin alterarlos

### Requerimiento: Selección de idioma

El frontend DEBE permitir elegir el idioma de los contenidos traducidos entre una suite de idiomas soportados.

#### Escenario: Cambio de idioma
- **CUANDO** el usuario selecciona otro idioma disponible
- **ENTONCES** las traducciones posteriores se generan en ese idioma
- **Y** los textos que no requieran traducción permanecen sin cambios

### Requerimiento: Reutilización de traducciones

El sistema DEBE almacenar o cachear las traducciones generadas (vía `Repository`) para evitar llamadas repetidas al LLM sobre el mismo contenido y el mismo idioma.

#### Escenario: Segunda solicitud del mismo texto
- **CUANDO** se solicita una traducción ya generada previamente para el mismo texto e idioma
- **ENTONCES** el sistema devuelve la traducción almacenada
- **Y** no vuelve a invocar al proveedor de LLM

### Requerimiento: Asistente cinéfilo conversacional

El frontend DEBE ofrecer un chat donde el usuario pueda dialogar con un asistente que conoce el catálogo y justifica sus sugerencias.

#### Escenario: Consulta con criterios de búsqueda
- **CUANDO** el usuario pide una recomendación con criterios como género, época o características de la trama
- **ENTONCES** el asistente responde con películas del catálogo que cumplen esos criterios
- **Y** explica brevemente por qué las sugiere

#### Escenario: Consulta comparativa
- **CUANDO** el usuario pregunta qué tienen en común dos películas del catálogo
- **ENTONCES** el asistente responde usando la información disponible de ambas películas

### Requerimiento: Respuestas fundamentadas en el catálogo

El asistente NO DEBE inventar películas ni atributos que no existan en el catálogo. Cuando no encuentre una coincidencia, DEBE indicarlo explícitamente.

#### Escenario: Película fuera del catálogo
- **CUANDO** el usuario consulta por una película que no existe en la base
- **ENTONCES** el asistente informa que no está en el catálogo
- **Y** no presenta datos inventados como si fueran reales

### Requerimiento: Degradación ante fallas del proveedor de LLM

Si el proveedor de LLM no está disponible, las funciones de traducción y chat DEBEN fallar de forma controlada, informando al usuario y sin afectar el resto de la plataforma.

#### Escenario: LLM no disponible durante una traducción
- **CUANDO** el usuario solicita una traducción y el proveedor de LLM no responde
- **ENTONCES** el sistema muestra un mensaje de indisponibilidad temporal
- **Y** el catálogo, las reseñas y las recomendaciones siguen funcionando

#### Escenario: LLM no disponible durante el chat
- **CUANDO** el usuario envía un mensaje al asistente y el proveedor de LLM no responde
- **ENTONCES** el sistema informa que el asistente no está disponible en ese momento
- **Y** no deja la conversación bloqueada

---

## Referencias

- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre las responsabilidades de `AI Service` y la abstracción de proveedor LLM.
- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre los endpoints `/api/ai/translate` y `/api/ai/chat`.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre la colección `translations` de caché.
- Ver [frontend.md](../arquitectura/frontend.md) para detalles sobre el selector de idioma y el panel lateral de chat cinéfilo.
