# Contrato GraphQL de `repository`

Contrato interno expuesto por el microservicio **`repository`** en `backend_net` (puerto `8000`, sin exposición al host).

---

## 1. Endpoints HTTP

| Método y Ruta | Propósito | Respuesta |
|---|---|---|
| `POST /internal/graphql` | Endpoint único GraphQL (`Query` y `Mutation`) | JSON estándar `{ "data": ..., "errors": [...] }` |
| `GET /health` | Verificación de salud contra MongoDB (`ping`) | `200 {"status": "ok", "database": "connected"}` o `503 {"error": {"code": "DATABASE_UNAVAILABLE", "message": "..."}}` |

---

## 2. Códigos de error (`errors[].extensions.code`)

| Código | Significado | Cuándo ocurre |
|---|---|---|
| `BAD_USER_INPUT` | Parámetros o formato inválidos | `ObjectId` mal formado, `page < 1`, `limit` fuera de rango, `rating` fuera de `1..5`, `userId` fuera de `usr_0001..usr_2000`, fecha ISO inválida o lote que excede `MAX_BULK_SIZE`. |
| `NOT_FOUND` | Recurso requerido inexistente | Por ejemplo, `upsertReview` sobre un `movieId` inexistente en `movies`. |
| `CONFLICT` | Conflicto de unicidad / estado | `ensurePostCurationIndexes` cuando existen pares `(user_id, movie_id)` duplicados en `reviews`. |
| `DATABASE_UNAVAILABLE` | Falla de conectividad o comando en MongoDB | MongoDB no disponible o error `PyMongoError` subyacente. |

---

## 3. Ejemplos de consumo por microservicio

### `catalog-service` (listado paginado del catálogo)
```graphql
query CatalogPage($page: Int!, $limit: Int!, $q: String, $genre: String) {
  movies(page: $page, limit: $limit, q: $q, genre: $genre) {
    items {
      id
      title
      year
      runtime
      genres
      poster
      imdb { rating votes }
    }
    page
    limit
    total
    totalPages
    hasNextPage
    hasPrevPage
  }
}
```

### `catalog-service` (reseñas positivas de un usuario para la home)
```graphql
query UserReviews($userId: ID!, $minRating: Int!, $limit: Int!) {
  reviewsByUser(userId: $userId, minRating: $minRating, limit: $limit) {
    id
    movieId
    movieTitle
    rating
    date
  }
}
```

- Filtra `rating >= minRating` (acepta enteros válidos y strings numéricos del dataset sin curar), ordena por `rating` desc, luego `date` desc y `_id` desc, y descarta reseñas cuya película no existe en `movies` (huérfanas o en cuarentena).
- `movieTitle` se resuelve con un `$lookup` a `movies` proyectando solo `title`.
- Valida `userId` (`usr_0001`–`usr_2000`), `minRating` (1–5) y `limit` (1–100); fuera de rango devuelve `BAD_USER_INPUT`.

### `interaction-service` (validación previa de película y usuario en 1 sola petición HTTP)
```graphql
query ValidateInteraction($movieId: ID!, $userId: ID!) {
  movie(id: $movieId) { id }
  user(id: $userId) { id displayName }
}
```

### `interaction-service` (voto vigente de un usuario sobre una película)
```graphql
query UserReview($userId: ID!, $movieId: ID!) {
  review(userId: $userId, movieId: $movieId) {
    id
    movieId
    userId
    userName
    rating
    comment
    date
    source
  }
}
```

`review` devuelve `null` si el usuario no tiene reseña para esa película. Si antes de la curación existen votos duplicados del par `(user_id, movie_id)`, devuelve el más reciente (por `date` y luego `_id`). Un `userId` fuera de `usr_0001..usr_2000` o un `movieId` que no es `ObjectId` responde `BAD_USER_INPUT`.

`movie(id)` lee solo la colección `movies`: una película movida a `movies_quarantine` (por ejemplo, un duplicado) devuelve `null`.

### `interaction-worker` (persistencia idempotente por `(user_id, movie_id)`)
```graphql
mutation PersistInteraction($input: UpsertReviewInput!) {
  upsertReview(input: $input) {
    id
    movieId
    userId
    userName
    rating
    comment
    date
    source
  }
}
```

### `recommendation-service` (barrido por cursor con proyección mínima)
```graphql
query ExportRatingsBatch($afterId: ID, $limit: Int!) {
  reviewsCursor(afterId: $afterId, limit: $limit, onlyRated: true) {
    items {
      id
      movieId
      userId
      rating
    }
    nextCursor
    hasMore
  }
}
```

### `cleaning-service` (lectura cruda en Extended JSON, curación en lote, cuarentena y auditoría)
```graphql
query RawMoviesBatch($afterId: ID, $limit: Int!) {
  rawMoviesBatch(afterId: $afterId, limit: $limit) {
    items { id raw }
    nextCursor
    hasMore
  }
}
```

```graphql
mutation CurateAndAudit(
  $patches: [MovieCurationPatchInput!]!
  $logs: [AuditLogInput!]!
) {
  bulkCurateMovies(patches: $patches) {
    matchedCount
    modifiedCount
  }
  insertAuditLogs(entries: $logs) {
    upsertedCount
    modifiedCount
  }
}
```

**Taxonomía de auditoría (`AuditAnomalyType`).** Cada tipo nombra una única causa; la acción aplicada se lee en `status` de cada entrada:

| Tipo | Significado | `status` habitual |
|---|---|---|
| `spam_review` | Reseña con comentario basura o sin opinión evaluable. | `removed` |
| `invalid_review_user` | Reseña con `user_id` fuera de `usr_0001..usr_2000`. | `removed` |
| `invalid_review_rating` | Rating de reseña convertido (texto → entero) o anulado para inferirlo con el LLM. | `fixed` |
| `duplicate_movie_review` | Reseña de una película duplicada reasignada a la canónica (`field: movie_id`). | `fixed` |
| `invalid_date` | Fecha de reseña convertida o reseña eliminada por fecha no interpretable o futura. | `fixed` / `removed` |

`auditSummary.byType` trae el total por tipo (todas las claves del enum, con `0` si no hay registros) y `auditSummary.byTypeAndStatus` el desglose por acción, por ejemplo `{"invalid_date": {"fixed": 850, "removed": 60}, "duplicate_movie": {}}`; los tipos sin registros llevan un objeto vacío.

**Reasignación de reseñas.** `bulkCurateReviews` acepta `movieId` en `ReviewCurationPatchInput` para mover una reseña a otra película (lo usa `cleaning-service` con las reseñas de películas en cuarentena). El destino debe existir en `movies`; si alguno no existe responde `NOT_FOUND` y no aplica el lote. `movieId: null` responde `BAD_USER_INPUT`.

### `ai-service` (caché de traducciones en lote)
```graphql
query GetCachedTranslations($ids: [ID!]!) {
  translations(ids: $ids) {
    id
    sourceHash
    language
    translated
    model
  }
}
```

---

## 4. Schema SDL Completo

```graphql
type AuditAnomalyCount {
  anomalyType: AuditAnomalyType!
  count: Int!
}

enum AuditAnomalyType {
  duplicate_movie
  invalid_year
  invalid_runtime
  invalid_genres
  invalid_imdb_rating
  title_whitespace
  spam_review
  invalid_review_user
  invalid_review_rating
  duplicate_movie_review
  invalid_date
  orphan_review
  duplicate_vote
  llm_rating_inference
}

enum AuditCollection {
  movies
  reviews
}

type AuditEntry {
  id: ID!
  runId: String!
  anomalyType: AuditAnomalyType!
  collection: AuditCollection!
  documentId: String!
  documentLabel: String
  field: String!
  before: ExtendedJSON
  after: ExtendedJSON
  reason: String!
  llm: AuditLlmDetails
  status: AuditEntryStatus!
  createdAt: String!
}

type AuditEntryPage {
  items: [AuditEntry!]!
  page: Int!
  limit: Int!
  total: Int!
  totalPages: Int!
  hasNextPage: Boolean!
  hasPrevPage: Boolean!
}

enum AuditEntryStatus {
  fixed
  quarantined
  removed
  inferred
  pending
}

type AuditLlmDetails {
  model: String!
  justification: String!
  confidence: Float
  sourceComment: String
}

input AuditLlmDetailsInput {
  model: String!
  justification: String!
  confidence: Float = null
  sourceComment: String = null
}

input AuditLogInput {
  runId: String!
  anomalyType: AuditAnomalyType!
  collection: AuditCollection!
  documentId: String!
  field: String!
  reason: String!
  status: AuditEntryStatus!
  idempotencyKey: String = null
  documentLabel: String = null
  before: ExtendedJSON = null
  after: ExtendedJSON = null
  llm: AuditLlmDetailsInput = null
  createdAt: String = null
}

type AuditSummary {
  runId: String
  curationStatus: CurationStatus!
  totalRecords: Int!
  counts: [AuditAnomalyCount!]!
  byType: ExtendedJSON!
  byTypeAndStatus: ExtendedJSON!
  updatedAt: String
}

type BulkWriteResult {
  matchedCount: Int!
  modifiedCount: Int!
  upsertedCount: Int!
  deletedCount: Int!
}

enum CurationStatus {
  pending
  running
  done
  degraded
}

"""MongoDB Extended JSON (relaxed) preservando tipos BSON ($oid, $date)."""
scalar ExtendedJSON

type IndexSetupResult {
  createdIndexes: [String!]!
}

type MaterializeUsersResult {
  materializedCount: Int!
}

type Movie {
  id: ID!
  title: String!
  year: Int
  runtime: Int
  genres: [String!]!
  directors: [String!]!
  cast: [String!]!
  writers: [String!]!
  languages: [String!]!
  countries: [String!]!
  plot: String
  fullplot: String
  poster: String
  imdb: MovieImdb
  awards: MovieAwards
  metacritic: Int
  rated: String
  released: String
  type: String
}

type MovieAwards {
  wins: Int
  nominations: Int
  text: String
}

input MovieCurationPatchInput {
  id: ID!
  title: String
  year: Int
  runtime: Int
  genres: [String!]
  imdb: MovieImdbPatchInput
  unsetFields: [String!]
}

type MovieCursorBatch {
  items: [Movie!]!
  nextCursor: ID
  hasMore: Boolean!
}

type MovieImdb {
  rating: Float
  votes: Int
  id: Int
}

input MovieImdbPatchInput {
  rating: Float
  votes: Int
}

type MoviePage {
  items: [Movie!]!
  page: Int!
  limit: Int!
  total: Int!
  totalPages: Int!
  hasNextPage: Boolean!
  hasPrevPage: Boolean!
}

enum MovieSort {
  title_asc
  year_desc
  id_asc
}

type Mutation {
  bulkCurateMovies(patches: [MovieCurationPatchInput!]!): BulkWriteResult!
  quarantineMovies(items: [QuarantineMovieInput!]!): QuarantineResult!
  materializeUsers: MaterializeUsersResult!
  upsertReview(input: UpsertReviewInput!): Review!
  bulkCurateReviews(patches: [ReviewCurationPatchInput!] = null, deleteIds: [ID!] = null): BulkWriteResult!
  updateCurationState(input: UpdateCurationStateInput!): SystemState!
  insertAuditLogs(entries: [AuditLogInput!]!): BulkWriteResult!
  saveTranslations(entries: [TranslationInput!]!): BulkWriteResult!
  ensurePostCurationIndexes: IndexSetupResult!
}

input QuarantineMovieInput {
  id: ID!
  reason: String!
  canonicalMovieId: ID = null
  runId: String = null
}

type QuarantineResult {
  quarantinedCount: Int!
  deletedCount: Int!
  missingIds: [ID!]!
}

type Query {
  movies(page: Int! = 1, limit: Int! = 12, q: String = null, genre: String = null, genres: [String!] = null, sortBy: MovieSort! = title_asc): MoviePage!
  moviesCursor(afterId: ID = null, limit: Int! = 1000): MovieCursorBatch!
  movie(id: ID!): Movie
  moviesByIds(ids: [ID!]!): [Movie!]!
  genres: [String!]!
  rawMoviesBatch(afterId: ID = null, limit: Int! = 1000, filter: ExtendedJSON = null): RawDocumentBatch!
  rawMovie(id: ID!): RawDocument
  reviewsByMovie(movieId: ID!, page: Int! = 1, limit: Int! = 5): ReviewPage!
  review(userId: ID!, movieId: ID!): Review
  reviewsByUser(userId: ID!, minRating: Int! = 1, limit: Int! = 10): [UserReview!]!
  reviewsCursor(afterId: ID = null, limit: Int! = 2000, onlyRated: Boolean! = true): ReviewCursorBatch!
  rawReviewsBatch(afterId: ID = null, limit: Int! = 2000, filter: ExtendedJSON = null): RawDocumentBatch!
  users(q: String = null, limit: Int! = 50): UsersResult!
  user(id: ID!): User
  systemState: SystemState!
  auditSummary(runId: String = null): AuditSummary!
  auditEntries(anomalyType: AuditAnomalyType = null, runId: String = null, page: Int! = 1, limit: Int! = 20): AuditEntryPage!
  quarantinedMovies(page: Int! = 1, limit: Int! = 20): RawDocumentPage!
  translations(ids: [ID!]!): [TranslationEntry!]!
}

type RawDocument {
  id: ID!
  raw: ExtendedJSON!
}

type RawDocumentBatch {
  items: [RawDocument!]!
  nextCursor: ID
  hasMore: Boolean!
}

type RawDocumentPage {
  items: [RawDocument!]!
  page: Int!
  limit: Int!
  total: Int!
  totalPages: Int!
  hasNextPage: Boolean!
  hasPrevPage: Boolean!
}

type Review {
  id: ID!
  movieId: ID!
  userId: String!
  userName: String
  userEmail: String
  rating: Int
  comment: String!
  date: String
  source: String
}

input ReviewCurationPatchInput {
  id: ID!
  movieId: ID
  rating: Int
  comment: String
  dateIso: String
  userName: String
  userEmail: String
}

type ReviewCursorBatch {
  items: [Review!]!
  nextCursor: ID
  hasMore: Boolean!
}

type ReviewPage {
  items: [Review!]!
  page: Int!
  limit: Int!
  total: Int!
  totalPages: Int!
  hasNextPage: Boolean!
  hasPrevPage: Boolean!
}

type SystemCurationState {
  status: CurationStatus!
  startedAt: String
  finishedAt: String
  metrics: ExtendedJSON
}

type SystemState {
  curation: SystemCurationState!
  dataVersion: String
  updatedAt: String
}

type TranslationEntry {
  id: ID!
  sourceHash: String!
  language: String!
  translated: String!
  model: String!
  createdAt: String!
}

input TranslationInput {
  id: ID!
  sourceHash: String!
  language: String!
  translated: String!
  model: String!
}

input UpdateCurationStateInput {
  status: CurationStatus!
  startedAt: String
  finishedAt: String
  metrics: ExtendedJSON
  dataVersion: String
}

input UpsertReviewInput {
  movieId: ID!
  userId: String!
  rating: Int!
  comment: String! = ""
  userName: String = null
  userEmail: String = null
}

type User {
  id: ID!
  displayName: String!
  email: String
}

type UserReview {
  id: ID!
  movieId: ID!
  userId: String!
  userName: String
  userEmail: String
  rating: Int
  comment: String!
  date: String
  source: String
  movieTitle: String!
}

type UsersResult {
  items: [User!]!
  total: Int!
}
```
