<<<<<<< HEAD
# recommendation-service

Motor de recomendaciones híbrido con resultados precalculados. Las consultas son búsquedas directas, sin entrenamiento ni cálculo pesado por request.

## Stack

Python 3.12 + FastAPI, sobre `services/shared`. `scikit-learn` para contenido y `scikit-surprise` para colaborativo.

## Responsabilidad

- Construir el modelo de contenido: metadata soup, TF-IDF, similitud coseno y top-20 de similares.
- Construir el modelo colaborativo SVD/KNN y el baseline ponderado para usuarios sin historial.
- Precomputar top-50 por usuario y top-20 de similares por película.
- Persistir artefactos en el volumen `recommendation_data`.
- Refrescar de forma incremental los usuarios y películas afectados por nuevas interacciones.

## Endpoints internos

| Método | Ruta |
|---|---|
| GET | `/internal/recommendations?userId` |
| GET | `/internal/movies/{id}/similar` |
| GET | `/health` |

## Eventos

- Consume `catalog.cleaned` para la indexación inicial.
- Consume `interaction.created` para el refresco incremental.
- Publica `recommendations.ready` y `state.changed`.

## Datos

- Lee `movies` y `reviews`.
- Artefactos en el volumen `recommendation_data`.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/recommendations/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D8.
=======
# recommendation-service

Motor de recomendaciones híbrido con resultados precalculados. Las consultas son búsquedas directas, sin entrenamiento ni cálculo pesado por request.

## Stack

Lenguaje, framework y librerías de recomendación (contenido y colaborativo) a elección del desarrollador del servicio (empaquetado con su propio `Dockerfile`).

## Responsabilidad

- Construir el modelo de contenido: metadata soup, TF-IDF, similitud coseno y top-20 de similares.
- Construir el modelo colaborativo SVD/KNN y el baseline ponderado para usuarios sin historial.
- Precomputar top-50 por usuario y top-20 de similares por película.
- Persistir artefactos en el volumen `recommendation_data`.
- Refrescar de forma incremental los usuarios y películas afectados por nuevas interacciones.

## Endpoints internos

| Método | Ruta |
|---|---|
| GET | `/internal/recommendations?userId` |
| GET | `/internal/movies/{id}/similar` |
| GET | `/health` |

## Eventos

- Consume `catalog.cleaned` para la indexación inicial.
- Consume `interaction.created` para el refresco incremental.
- Publica `recommendations.ready` y `state.changed`.

## Datos

- Lee `movies` y `reviews`.
- Artefactos en el volumen `recommendation_data`.

## Documentación relacionada

- `openspec/changes/build-starflix-platform/specs/recommendations/spec.md`
- `openspec/changes/build-starflix-platform/design.md` — decisión D8.
>>>>>>> origin/main
