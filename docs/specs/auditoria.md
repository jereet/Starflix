# Especificación de visualización de auditoría

## Generales

Permitir que los evaluadores inspeccionen el resultado de la curación mediante una ruta oculta con métricas consolidadas y el detalle de cada registro corregido o inferido.

## Requerimientos

### Requerimiento: Ruta oculta de auditoría

El frontend DEBE exponer una vista de auditoría accesible directamente por la URL `/audit`, sin enlace en la navegación pública.

#### Escenario: Acceso directo a la ruta
- **CUANDO** un evaluador navega directamente a `/audit`
- **ENTONCES** el sistema muestra la vista de auditoría

#### Escenario: Navegación pública
- **CUANDO** un visitante recorre la barra de navegación o el menú principal
- **ENTONCES** no encuentra un enlace visible hacia `/audit`

### Requerimiento: Métricas macro de la curación

La vista de auditoría DEBE mostrar un tablero con los totales consolidados de anomalías detectadas y saneadas por tipo.

#### Escenario: Tablero con el proceso finalizado
- **CUANDO** el evaluador abre `/audit` después de completada la curación
- **ENTONCES** ve los totales de cada tipo de anomalía registrado: películas deduplicadas, reseñas reasignadas a la película canónica, títulos con espacios espurios, años normalizados, duraciones normalizadas, géneros corregidos, ratings de IMDb ajustados, comentarios basura descartados, reseñas con usuario inválido eliminadas, fechas de reseñas convertidas o descartadas, calificaciones de reseñas convertidas o anuladas, reseñas huérfanas eliminadas, votos consolidados y calificaciones imputadas por el LLM
- **Y** en los tipos que mezclan acciones distingue cuántos registros se corrigieron y cuántos se eliminaron

#### Escenario: Tablero durante la curación
- **CUANDO** el evaluador abre `/audit` mientras la curación está en curso
- **ENTONCES** ve las métricas parciales acumuladas hasta ese momento
- **Y** el sistema indica que el proceso todavía no finalizó

### Requerimiento: Detalle de registros modificados

La vista de auditoría DEBE permitir explorar los registros individuales corregidos o depurados, mostrando el valor original, el valor resultante y el motivo de la corrección.

#### Escenario: Inspección de una corrección
- **CUANDO** el evaluador selecciona un registro de la auditoría
- **ENTONCES** ve el valor original y el valor corregido
- **Y** ve el motivo registrado por el agente

#### Escenario: Inspección de una inferencia del LLM
- **CUANDO** el evaluador selecciona una calificación inferida por el LLM
- **ENTONCES** ve el comentario original, la calificación inferida y la justificación del modelo

### Requerimiento: Navegación y filtrado del detalle

El detalle de auditoría DEBE poder filtrarse por tipo de anomalía y recorrerse de forma paginada.

#### Escenario: Filtro por tipo de anomalía
- **CUANDO** el evaluador selecciona un tipo de anomalía
- **ENTONCES** el detalle muestra solo los registros de ese tipo

#### Escenario: Conjunto grande de registros
- **CUANDO** el detalle contiene más registros que los visibles en una página
- **ENTONCES** el evaluador puede avanzar y retroceder entre páginas

### Requerimiento: Consulta de auditoría mediada por el Gateway y Repository

El frontend DEBE obtener las métricas y el detalle de auditoría a través del API Gateway, sin acceder directamente a la base de datos.

#### Escenario: Carga de la vista de auditoría
- **CUANDO** el evaluador abre `/audit`
- **ENTONCES** el frontend solicita las métricas y el detalle al API Gateway
- **Y** el Gateway las obtiene del Cleaning Service (que consulta los registros mediante `Repository`)

### Requerimiento: Disponibilidad de la auditoría

La vista de auditoría DEBE estar disponible tanto durante como después del proceso de curación, sin requerir autenticación adicional.

#### Escenario: Auditoría antes de la primera curación
- **CUANDO** el evaluador abre `/audit` antes de que el agente haya registrado datos
- **ENTONCES** la vista responde con métricas en cero y un mensaje que indica que aún no hay registros

---

## Referencias

- Ver [curacion.md](curacion.md) para detalles sobre las anomalías corregidas e inferencias registradas en auditoría.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre el esquema de la colección `audit_logs`.
- Ver [frontend.md](../arquitectura/frontend.md) para detalles sobre el diseño visual y responsive de la ruta `/audit`.
- Ver [contratos.md](../arquitectura/contratos.md) para detalles sobre los endpoints `/api/audit/summary` y `/api/audit/entries`.
