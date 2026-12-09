# Especificación de curación de datos

## Generales

Diagnosticar y sanear las anomalías del dataset cinematográfico mediante `Cleaning Service` (accediendo a los datos vía `Repository` y `Repository MCP`), aplicando reglas determinísticas y, para ambigüedades semánticas, inferencia con un modelo de lenguaje, registrando cada corrección para su auditoría.

## Requerimientos

### Requerimiento: Deduplicación de películas

El agente DEBE detectar películas redundantes y conservar una única versión canónica por película, resguardando los duplicados en cuarentena (`movies_quarantine`) para auditoría.

#### Escenario: Películas duplicadas
- **CUANDO** dos o más documentos representan la misma película
- **ENTONCES** el agente conserva un documento canónico
- **Y** mueve los duplicados a cuarentena
- **Y** registra la decisión en la auditoría

#### Escenario: Reseñas de una película duplicada
- **CUANDO** una reseña referencia una película movida a cuarentena por duplicada
- **ENTONCES** el agente la reasigna a la película canónica y registra la reasignación en la auditoría
- **Y** si con la reasignación el usuario queda con dos votos sobre la canónica, se consolidan como votos duplicados

### Requerimiento: Normalización de años

El agente DEBE convertir los años corruptos o almacenados como texto a un valor numérico válido.

#### Escenario: Año como cadena numérica
- **CUANDO** el año de una película está almacenado como `"1994"`
- **ENTONCES** el agente lo convierte al número `1994`

#### Escenario: Año con caracteres espurios
- **CUANDO** el año contiene caracteres adicionales, como `"2015è"`
- **ENTONCES** el agente extrae el año válido y lo guarda como número
- **Y** registra el valor original y el corregido

### Requerimiento: Normalización de duraciones

El agente DEBE convertir las duraciones a un número de minutos positivo, descartando formatos textuales y valores inválidos.

#### Escenario: Duración con unidad
- **CUANDO** la duración está almacenada como `"120 min"`
- **ENTONCES** el agente la convierte al número `120`

#### Escenario: Duración negativa
- **CUANDO** la duración es negativa o no representa una cantidad válida de minutos
- **ENTONCES** el agente la corrige o la marca como no disponible
- **Y** registra la anomalía en la auditoría

### Requerimiento: Homogeneización de géneros

El agente DEBE convertir los géneros delimitados por texto en una lista de cadenas normalizadas.

#### Escenario: Géneros como cadena delimitada
- **CUANDO** los géneros están almacenados como `"Action, Drama"`
- **ENTONCES** el agente los convierte en la lista `["Action", "Drama"]`
- **Y** elimina espacios y duplicados internos

### Requerimiento: Normalización de calificaciones y títulos

El agente DEBE normalizar las calificaciones de IMDb al rango esperado y eliminar espacios espurios al inicio y al final de los títulos.

#### Escenario: Rating de IMDb fuera de rango
- **CUANDO** una calificación de IMDb es negativa o supera el máximo admitido
- **ENTONCES** el agente la corrige o la marca como no disponible
- **Y** registra la corrección

#### Escenario: Título con espacios espurios
- **CUANDO** un título tiene espacios al inicio, al final o repetidos
- **ENTONCES** el agente lo guarda con un único espaciado consistente

### Requerimiento: Purga de comentarios basura

El agente DEBE detectar comentarios vacíos o sin contenido útil en el dataset semilla, como `"..."`, `""`, `"none"`, `"test"`, `"1234"`, `"asdf"` o `"asdfghjkl"`, y eliminarlos registrando la baja en auditoría. Los comentarios sin opinión (`"ok"`, `"idk"`, `"n/a"`, `"no comment"`) se clasifican: se conserva el voto si su calificación es válida y se vacía el comentario.

#### Escenario: Comentario sin contenido
- **CUANDO** una reseña del dataset semilla contiene solo texto vacío o una cadena de relleno conocida
- **ENTONCES** el agente la elimina y registra la decisión en la auditoría
- **Y** no se contabiliza como una reseña válida del catálogo

#### Escenario: Comentario sin opinión con calificación válida
- **CUANDO** una reseña del dataset semilla tiene una calificación válida y un comentario sin opinión, como `"ok"`, `"idk"`, `"n/a"` o `"no comment"`
- **ENTONCES** el agente conserva el voto y vacía el comentario
- **Y** registra en la auditoría el texto original como corrección del comentario
- **Y** una nueva ejecución de la curación no elimina la reseña ya clasificada

#### Escenario: Comentario sin opinión sin calificación recuperable
- **CUANDO** una reseña del dataset semilla tiene un comentario sin opinión y su calificación es nula o no puede recuperarse
- **ENTONCES** el agente la elimina y registra la baja en la auditoría
- **Y** no consulta al LLM para inferir la calificación

### Requerimiento: Normalización de fechas

El agente DEBE convertir las fechas almacenadas como cadenas dispares o valores numéricos epoch a un tipo de fecha ISO consistente.

#### Escenario: Fecha en formato no uniforme
- **CUANDO** una fecha de reseña está almacenada como texto o epoch en un formato reconocible pero distinto al estándar
- **ENTONCES** el agente la convierte a una fecha ISO
- **Y** registra el valor original y el normalizado

#### Escenario: Fecha no interpretable
- **CUANDO** una fecha no puede interpretarse de forma confiable
- **ENTONCES** el agente la marca como inválida y la registra para auditoría
- **Y** no inventa una fecha

### Requerimiento: Eliminación de reseñas huérfanas

El agente DEBE eliminar las reseñas cuyo `movie_id` no corresponda a ninguna película existente ni a un duplicado con película canónica.

#### Escenario: Reseña sin película asociada
- **CUANDO** una reseña referencia un `movie_id` inexistente en la colección de películas
- **ENTONCES** el agente la elimina
- **Y** registra la eliminación en la auditoría

### Requerimiento: Resolución de votos duplicados

El agente DEBE resolver las colisiones de votos de un mismo usuario sobre una misma película, dejando una única calificación vigente.

#### Escenario: Votos repetidos del mismo usuario
- **CUANDO** existen varios votos del mismo usuario para la misma película
- **ENTONCES** el agente conserva una única calificación según una regla determinista
- **Y** registra cuántos votos se consolidaron

### Requerimiento: Inferencia semántica de calificaciones con LLM

El sistema DEBE usar un modelo de lenguaje (sin herramientas: el orquestador de `Cleaning Service` lee los lotes y aplica las decisiones validadas mediante `Repository MCP`) para inferir una calificación entera de 1 a 5 en reseñas sobrevivientes cuyo rating es nulo, eliminando aquellas que no puedan asociarse a una calificación válida.

#### Escenario: Reseña con rating nulo y texto evaluable
- **CUANDO** una reseña tiene `rating: null` y un comentario con contenido de opinión evaluable
- **ENTONCES** el agente envía el texto al LLM
- **Y** registra la calificación entera inferida (1 a 5) en la reseña
- **Y** guarda la justificación emitida por el modelo en la auditoría

#### Escenario: Reseña con rating nulo sin opinión evaluable
- **CUANDO** una reseña sobreviviente tiene `rating: null` y su comentario no permite inferir una calificación
- **ENTONCES** el agente no inventa una calificación
- **Y** elimina la reseña y registra la baja en la auditoría

### Requerimiento: Validación de la inferencia del LLM

El agente DEBE validar la respuesta del LLM antes de persistirla, aceptando únicamente calificaciones enteras dentro del rango 1 a 5.

#### Escenario: Respuesta válida del LLM
- **CUANDO** el LLM devuelve una calificación entera entre 1 y 5
- **ENTONCES** el agente la acepta y la persiste

#### Escenario: Respuesta inválida del LLM
- **CUANDO** el LLM devuelve un valor fuera de rango, no entero o no interpretable
- **ENTONCES** el agente rechaza el resultado y reintenta la inferencia hasta el límite configurado
- **Y** si agotados los reintentos no obtiene una calificación entera válida entre 1 y 5, elimina la reseña y registra la eliminación en la auditoría

### Requerimiento: Estado degradado ante indisponibilidad del LLM

El agente ejecuta primero las etapas de saneamiento determinístico idempotente mientras el estado de curación es `running`. Si al alcanzar la etapa de inferencia semántica el proveedor de LLM no está disponible tras agotar los reintentos de conexión, el agente NO DEBE marcar la curación como `done` ni publicar `catalog.cleaned`, y DEBE pasar el estado de curación a `degraded`.

#### Escenario: LLM no disponible tras el saneamiento determinístico
- **CUANDO** el agente completó las etapas determinísticas idempotentes y no logra comunicarse con el proveedor de LLM tras los reintentos configurados
- **ENTONCES** detiene la transición a `done` sin publicar `catalog.cleaned`
- **Y** registra el estado de curación como `degraded`, manteniendo las recomendaciones y nuevas interacciones deshabilitadas hasta que la etapa del LLM pueda completarse

### Requerimiento: Registro de auditoría de cada corrección

El agente DEBE registrar cada anomalía detectada y cada corrección o baja aplicada con tipo de anomalía, colección, identificador del registro, valor original, valor resultante, motivo y resultado del LLM cuando corresponda.

#### Escenario: Corrección determinística auditada
- **CUANDO** el agente corrige o depura una anomalía
- **ENTONCES** crea un registro de auditoría con el antes y el después
- **Y** incluye el motivo de la decisión

#### Escenario: Inferencia auditada
- **CUANDO** el agente infiere una calificación con el LLM
- **ENTONCES** el registro de auditoría incluye la calificación inferida y la justificación del modelo

### Requerimiento: Idempotencia entre arranques y notificación

El agente DEBE detectar que el catálogo ya alcanzó el estado saneado (`done`), NO DEBE repetir el proceso pesado de limpieza en arranques posteriores sobre datos ya curados, y DEBE publicar `catalog.cleaned` en RabbitMQ al finalizar exitosamente la curación.

#### Escenario: Arranque sobre datos ya curados
- **CUANDO** el agente inicia y el catálogo ya está marcado como saneado (`done`)
- **ENTONCES** omite la limpieza completa
- **Y** confirma el estado curado para permitir el arranque rápido del resto del sistema

#### Escenario: Reinicio tras curación incompleta
- **CUANDO** el agente inicia y la curación previa no alcanzó el estado `done` (por interrupción o estado `degraded`)
- **ENTONCES** ejecuta nuevamente el proceso de curación de forma idempotente hasta completarlo y publicar `catalog.cleaned`

---

## Referencias

- Ver [dataset.md](../datos/dataset.md) para detalles sobre los conteos y tipos exactos de anomalías en el dataset semilla.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre `movies_quarantine`, `audit_logs` y las colecciones operativas.
- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre el rol de `Cleaning Service` y `Repository MCP`.
- Ver [auditoria.md](auditoria.md) para detalles sobre la visualización de los resultados de curación en `/audit`.
