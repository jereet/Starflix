# Restricciones de deploy

## Generales

Desplegar la plataforma completa con un único comando, usando infraestructura oficial contenerizada, redes aisladas y persistencia de datos entre reinicios.

## Requerimientos

### Requerimiento: Arranque con un único comando

El sistema completo DEBE levantarse con `docker compose up --build` desde un clon limpio del repositorio, sin migraciones, configuraciones de colas ni llamadas manuales de inicialización.

#### Escenario: Primer arranque desde un clon limpio
- **CUANDO** un evaluador clona el repositorio y ejecuta `docker compose up --build`
- **ENTONCES** todos los contenedores necesarios se construyen y levantan sin intervención manual
- **Y** el frontend queda accesible por HTTP al finalizar la inicialización

#### Escenario: Falla de un servicio dependiente
- **CUANDO** MongoDB o RabbitMQ todavía no aceptan conexiones durante el arranque
- **ENTONCES** los servicios dependientes reintentan conectarse en lugar de terminar definitivamente

### Requerimiento: Infraestructura oficial contenerizada

MongoDB y RabbitMQ DEBEN ejecutarse como contenedores definidos en `docker-compose.yml` usando sus imágenes oficiales de Docker Hub. NO DEBE utilizarse ninguna instancia externa ni instalada fuera del compose.

#### Escenario: Verificación de imágenes oficiales
- **CUANDO** se inspecciona `docker-compose.yml`
- **ENTONCES** las definiciones de MongoDB y RabbitMQ referencian imágenes oficiales
- **Y** no existe configuración que apunte a un host externo para esos servicios

### Requerimiento: Persistencia mediante volúmenes

Los datos de MongoDB DEBEN residir en un volumen de Docker para sobrevivir a la destrucción y recreación de los contenedores.

#### Escenario: Datos conservados tras reinicio
- **CUANDO** se ejecuta `docker compose down` sin eliminar volúmenes y luego `docker compose up`
- **ENTONCES** las películas, reseñas y registros de auditoría previos siguen disponibles

#### Escenario: Reinicio desde cero
- **CUANDO** se ejecuta `docker compose down -v` y luego `docker compose up --build`
- **ENTONCES** el sistema se comporta como un arranque en frío e inicializa el dataset semilla

### Requerimiento: Aislamiento de red del frontend

El contenedor del frontend NO DEBE tener conectividad de red con MongoDB ni poder resolver su nombre de host. Todo acceso a datos DEBE estar mediado por el API Gateway y los servicios backend.

#### Escenario: Intento de resolución directa desde el frontend
- **CUANDO** se ejecuta una consulta o resolución de nombre hacia el host de MongoDB desde el contenedor del frontend
- **ENTONCES** la operación falla por no existir conectividad ni resolución de nombre
- **Y** las funcionalidades del frontend siguen operativas a través del API Gateway

### Requerimiento: Inicialización automática del dataset

El contenedor de MongoDB DEBE cargar el dataset semilla provisto por la cátedra mediante scripts en `/docker-entrypoint-initdb.d/`, ejecutándolos solo cuando el volumen de datos está vacío.

#### Escenario: Carga inicial del dataset
- **CUANDO** MongoDB arranca sobre un volumen vacío
- **ENTONCES** las colecciones de películas y reseñas (con las identidades de usuario desnormalizadas) quedan pobladas con el dataset semilla
- **Y** los scripts de inicialización no vuelven a ejecutarse en arranques posteriores

### Requerimiento: Configuración por variables de entorno

La configuración de conexiones, credenciales y parámetros de los servicios DEBE provenir de variables de entorno o archivos de configuración del compose, sin credenciales productivas embebidas en el código.

#### Escenario: Cambio de configuración sin recompilar
- **CUANDO** se modifican las variables de entorno de un servicio en `docker-compose.yml`
- **ENTONCES** el servicio adopta la nueva configuración al recrearse el contenedor
- **Y** no es necesario modificar el código fuente

### Requerimiento: Verificación de salud de los servicios

Cada servicio DEBE exponer un mecanismo de verificación de salud (`GET /health` + `healthcheck` del compose) que refleje la salud de su proceso y de sus dependencias de infraestructura. La disponibilidad funcional (curación o indexación en curso) NO se expresa en el healthcheck sino en las respuestas `423` con `Retry-After` de los servicios condicionados.

#### Escenario: Proceso no saludable
- **CUANDO** un servicio no puede atender solicitudes o perdió una dependencia de infraestructura crítica
- **ENTONCES** su estado de salud se reporta como no saludable
- **Y** el compose puede distinguirlo de un servicio sano

#### Escenario: Servicio sano con funcionalidad bloqueada
- **CUANDO** un servicio sano todavía espera la curación o la indexación
- **ENTONCES** su healthcheck se reporta saludable
- **Y** sus endpoints condicionados responden `423` con `Retry-After`

---

## Referencias

- Ver [infraestructura.md](../arquitectura/infraestructura.md) para detalles sobre servicios del compose, redes aisladas y volúmenes.
- Ver [dataset.md](../datos/dataset.md) para detalles sobre los archivos semilla y el script `mongo-init.sh`.
- Ver [inicializacion-mongodb.md](../datos/inicializacion-mongodb.md) para detalles sobre el montaje del dataset semilla y los modos de arranque de MongoDB.
- Ver [ciclo-vida.md](ciclo-vida.md) para detalles sobre la secuencia de arranque en frío y arranque en caliente.
