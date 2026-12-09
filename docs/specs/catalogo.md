# Especificación del catálogo

## Generales

Permitir que cualquier visitante explore, busque, filtre y consulte el catálogo cinematográfico y las reseñas históricas de la comunidad (accedidas vía `Repository`), incluso mientras la curación de datos está en curso.

## Requerimientos

### Requerimiento: Exploración paginada del catálogo

El sistema DEBE exponer una vista paginada de películas con poster, título y metadatos básicos para la navegación del catálogo.

#### Escenario: Primera página del catálogo
- **CUANDO** el frontend solicita la primera página del catálogo
- **ENTONCES** el sistema devuelve una lista acotada de películas con su poster y datos básicos
- **Y** informa si existen más páginas

#### Escenario: Página sin resultados
- **CUANDO** se solicita una página posterior al último elemento disponible
- **ENTONCES** el sistema devuelve una lista vacía sin error

### Requerimiento: Búsqueda por título

El sistema DEBE permitir buscar películas por título con coincidencia parcial y sin distinguir mayúsculas de minúsculas.

#### Escenario: Coincidencia parcial
- **CUANDO** el usuario busca un fragmento del título de una película existente
- **ENTONCES** el sistema devuelve las películas cuyos títulos contienen ese fragmento
- **Y** ordena los resultados de forma estable y comprensible

#### Escenario: Búsqueda sin coincidencias
- **CUANDO** el usuario busca un texto que no coincide con ningún título
- **ENTONCES** el sistema devuelve una lista vacía e indica que no hubo resultados

### Requerimiento: Filtrado por género

El sistema DEBE permitir filtrar el catálogo por uno o más géneros normalizados.

#### Escenario: Filtro por un género
- **CUANDO** el usuario selecciona el género Drama
- **ENTONCES** el sistema devuelve únicamente películas que incluyen Drama entre sus géneros

#### Escenario: Combinación de filtro y búsqueda
- **CUANDO** el usuario aplica un género y un texto de búsqueda a la vez
- **ENTONCES** el sistema devuelve solo las películas que cumplen ambas condiciones

### Requerimiento: Detalle completo de una película

El sistema DEBE exponer la ficha de una película con sinopsis corta y extendida, reparto, director, géneros, año, duración y calificación.

#### Escenario: Consulta de una película existente
- **CUANDO** el usuario abre la ficha de una película
- **ENTONCES** el sistema devuelve todos los campos disponibles de la película
- **Y** incluye `plot` y `fullplot` cuando existan

#### Escenario: Película inexistente
- **CUANDO** el usuario solicita una película cuyo identificador no existe
- **ENTONCES** el sistema responde con un error `404` de recurso no encontrado

### Requerimiento: Reseñas históricas por película

El sistema DEBE listar las reseñas y calificaciones históricas asociadas a una película, de forma navegable y ordenada.

#### Escenario: Película con reseñas
- **CUANDO** el usuario consulta las reseñas de una película que tiene interacciones registradas
- **ENTONCES** el sistema devuelve las reseñas con usuario, calificación, comentario y fecha
- **Y** las presenta en orden cronológico descendente y paginadas

#### Escenario: Película sin reseñas
- **CUANDO** el usuario consulta las reseñas de una película sin interacciones
- **ENTONCES** el sistema devuelve una lista vacía sin error

### Requerimiento: Catálogo legible durante la curación

Durante el arranque en frío, el catálogo DEBE seguir disponible en modo lectura, mostrando posters, descripciones y reseñas existentes aunque los datos aún no estén saneados.

#### Escenario: Exploración durante la curación
- **CUANDO** el usuario navega el catálogo mientras el agente de limpieza está trabajando
- **ENTONCES** `catalog-service` entrega las películas, descripciones y reseñas vigentes en la base de datos con su interfaz habitual, sin acoplarse al estado de curación
- **Y** el frontend advierte que las interacciones y recomendaciones se están habilitando a partir de las respuestas `423` de esos servicios

### Requerimiento: Consistencia de los datos devueltos

El sistema DEBE devolver los campos del catálogo con tipos estables y predecibles una vez saneados: años y duraciones numéricos, géneros como lista y fechas en formato ISO cuando corresponda.

#### Escenario: Película con datos normalizados
- **CUANDO** se consulta una película ya saneada
- **ENTONCES** el año y la duración se devuelven como números
- **Y** los géneros se devuelven como lista de cadenas
- **Y** las fechas se devuelven en formato ISO

---

## Referencias

- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre los endpoints `/api/movies` y `/api/movies/{id}/reviews`.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre el esquema de las colecciones `movies` y `reviews`.
- Ver [frontend.md](../arquitectura/frontend.md) para detalles sobre las vistas `/`, `/movies` y `/movies/:id`.
- Ver [curacion.md](curacion.md) para detalles sobre la normalización de tipos de los datos del catálogo.
