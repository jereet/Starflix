# Especificación de identidad de usuario

## Generales

Permitir que el visitante elija una identidad entre los usuarios existentes del catálogo (`usr_0001` a `usr_2000`, presentes desnormalizados en `reviews` o materializados en `users`) y realice acciones en su nombre, sin un sistema de autenticación.

## Requerimientos

### Requerimiento: Selector de usuario

El frontend DEBE ofrecer un selector que permita elegir uno de los usuarios `usr_0001` a `usr_2000` mediante lista desplegable o búsqueda.

#### Escenario: Listado de usuarios disponibles
- **CUANDO** el usuario abre el selector de identidad
- **ENTONCES** el sistema muestra los usuarios disponibles del catálogo
- **Y** permite buscarlos por identificador

#### Escenario: Selección de un usuario
- **CUANDO** el usuario elige un identificador válido
- **ENTONCES** el sistema lo establece como identidad activa
- **Y** actualiza las vistas dependientes del perfil, como las recomendaciones personalizadas

### Requerimiento: Persistencia de la identidad activa

La identidad seleccionada DEBE conservarse en el cliente entre recargas de la página y navegaciones dentro del frontend.

#### Escenario: Recarga de la página
- **CUANDO** el usuario recarga el frontend después de elegir una identidad
- **ENTONCES** el sistema mantiene al mismo usuario como identidad activa

#### Escenario: Sin identidad seleccionada
- **CUANDO** el usuario accede por primera vez sin identidad previa
- **ENTONCES** el sistema solicita elegir un usuario antes de emitir votos o ver recomendaciones personalizadas

### Requerimiento: Acciones atribuidas al usuario activo

Toda interacción emitida desde el frontend DEBE registrarse a nombre de la identidad activa.

#### Escenario: Emisión de un voto con identidad activa
- **CUANDO** el usuario envía una calificación y reseña con una identidad seleccionada
- **ENTONCES** la interacción se asocia al identificador de esa identidad

### Requerimiento: Rechazo de identidades inválidas

El sistema DEBE rechazar identificadores que no pertenezcan al conjunto válido `usr_0001` a `usr_2000` (incluyendo valores anómalos del dataset como `""` o `"usr_0000"`).

#### Escenario: Identificador fuera del conjunto
- **CUANDO** el frontend o un cliente envía una solicitud con un usuario inexistente o fuera de rango
- **ENTONCES** el sistema responde con un error `400` de solicitud inválida
- **Y** no registra ninguna interacción

---

## Referencias

- Ver [dataset.md](../datos/dataset.md) para detalles sobre los usuarios `usr_0001`–`usr_2000` desnormalizados en `reviews` y las anomalías `""` y `"usr_0000"`.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre la colección derivada/opcional `users`.
- Ver [frontend.md](../arquitectura/frontend.md) para detalles sobre el componente `UserMenu` y la persistencia en `localStorage`.
- Ver [notas-y-propuestas.md](../arquitectura/notas-y-propuestas.md) para detalles sobre propuestas futuras de usuarios dinámicos.
