# Especificación de ingesta de interacciones

## Generales

Recibir votos y reseñas en una sola acción y persistirlos de forma asincrónica a través de RabbitMQ (cola `interactions`), absorbiendo ráfagas sin bloquear al usuario ni escribir directamente en la base de datos desde el cliente.

## Requerimientos

### Requerimiento: Emisión unificada de voto y reseña

El frontend DEBE permitir calificar una película de 1 a 5 estrellas y escribir un comentario en una misma acción.

#### Escenario: Envío de una interacción completa
- **CUANDO** el usuario elige una calificación y escribe un comentario
- **ENTONCES** el sistema recibe ambos datos como una única interacción
- **Y** confirma la recepción (`202 Accepted`) al usuario sin esperar la persistencia definitiva

#### Escenario: Comentario opcional
- **CUANDO** el usuario envía solo una calificación sin comentario
- **ENTONCES** el sistema acepta la interacción y registra la reseña sin texto

### Requerimiento: Publicación asincrónica en RabbitMQ

El Interaction Service DEBE publicar cada interacción válida como un mensaje persistente en la cola `interactions` de RabbitMQ y responder al cliente sin escribir directamente en `Repository`.

#### Escenario: Ráfaga de interacciones
- **CUANDO** llegan muchas interacciones en un período corto
- **ENTONCES** el servicio las publica en la cola y responde a cada solicitud de forma rápida
- **Y** el frontend no queda bloqueado esperando la escritura en la base

#### Escenario: Confirmación de encolado
- **CUANDO** una interacción válida se publica correctamente
- **ENTONCES** el sistema responde con una confirmación de aceptación
- **Y** la interacción todavía no aparece necesariamente en el catálogo

### Requerimiento: Persistencia desacoplada por el Interaction Worker

Un proceso consumidor independiente DEBE tomar los mensajes de la cola `interactions` y persistirlos de forma segura en la colección de reseñas mediante `Repository`.

#### Escenario: Consumo normal de la cola
- **CUANDO** el Interaction Worker recibe un mensaje de interacción
- **ENTONCES** lo valida y lo persiste a través de `Repository`
- **Y** confirma el procesamiento (`ack` manual) para que el mensaje no se reprocese

#### Escenario: Interacción persistida visible
- **CUANDO** el Worker terminó de persistir una interacción
- **ENTONCES** la nueva reseña aparece en la ficha de la película y en el historial del usuario

### Requerimiento: Idempotencia y resolución de duplicados

El sistema DEBE evitar que un mismo usuario acumule votos duplicados sobre la misma película, resolviendo la colisión de forma determinista mediante `upsert` por `(user_id, movie_id)`.

#### Escenario: Segundo voto del mismo usuario
- **CUANDO** un usuario vuelve a calificar una película que ya calificó
- **ENTONCES** el sistema actualiza su voto existente en lugar de crear un registro duplicado
- **Y** el historial muestra una única calificación vigente por usuario y película

#### Escenario: Reintento de un mensaje ya procesado
- **CUANDO** el Worker recibe nuevamente un mensaje que ya había persistido
- **ENTONCES** el resultado final no cambia y no se generan duplicados

### Requerimiento: Validación de interacciones

El sistema DEBE rechazar interacciones con calificaciones fuera del rango 1 a 5, usuarios inexistentes o películas inexistentes, sin publicarlas en la cola.

#### Escenario: Calificación inválida
- **CUANDO** llega una interacción con calificación 0 o 6
- **ENTONCES** el sistema responde con un error `400` de solicitud inválida
- **Y** no se publica ningún mensaje

#### Escenario: Película inexistente
- **CUANDO** llega una interacción para una película que no existe
- **ENTONCES** el sistema la rechaza y no la persiste

### Requerimiento: Resiliencia ante fallas transitorias

Si la persistencia falla por una causa transitoria, el Interaction Worker NO DEBE perder la interacción y DEBE reintentar el procesamiento sin confirmar el mensaje hasta que se persista correctamente.

#### Escenario: Persistencia temporalmente no disponible
- **CUANDO** el Worker no puede escribir a través de `Repository`
- **ENTONCES** reintenta el mensaje según la política configurada sin confirmar el `ack` prematuramente

### Requerimiento: Pausa durante la curación

Mientras el catálogo no esté saneado, el sistema DEBE rechazar o pausar la emisión de nuevas interacciones (`423`) e informar el motivo.

#### Escenario: Intento de voto durante el arranque en frío
- **CUANDO** el usuario intenta enviar un voto antes de que la curación finalice
- **ENTONCES** el sistema rechaza la interacción indicando que aún no está disponible
- **Y** el frontend muestra que la emisión de reseñas está temporalmente deshabilitada

#### Escenario: Reanudación tras la curación
- **CUANDO** el sistema confirma que el catálogo está curado
- **ENTONCES** la emisión de nuevas interacciones se habilita automáticamente

---

## Referencias

- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre `POST /api/interactions`, la cola `interactions` en RabbitMQ y la semántica de ingesta asincrónica.
- Ver [componentes.md](../arquitectura/componentes.md) para detalles sobre `Interaction Service`, `Interaction Worker` y `Repository`.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre la colección `reviews` y el índice único `(user_id, movie_id)`.
- Ver [ciclo-vida.md](ciclo-vida.md) para detalles sobre la pausa de interacciones durante la curación.
