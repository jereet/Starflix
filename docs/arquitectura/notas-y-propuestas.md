# Notas y propuestas

## Creación dinámica de usuarios
Por especificación del proyecto existen 2.000 usuarios (`usr_0001`–`usr_2000`) estáticos sin mecanismo de autenticación asociado.

Como extensión futura fuera del alcance obligatorio, el equipo propone:
* Creación dinámica de usuarios.
* Gestión de perfiles de usuario y sus reseñas con operaciones de modificación y eliminación mediante un microservicio adicional.

---

## Referencias

- Ver [identidad-usuario.md](../specs/identidad-usuario.md) para detalles sobre el alcance vigente del selector de usuarios.
- Ver [modelo-datos.md](../datos/modelo-datos.md) para detalles sobre el almacenamiento de identidades en `reviews` y `users`.
