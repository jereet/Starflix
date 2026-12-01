#!/usr/bin/env node
/**
 * Carga los fixtures reducidos en una instancia MongoDB temporal (contenedor
 * efímero) y verifica conteos y tipos BSON básicos.
 *
 * Uso:
 *   node tests/fixtures/verify-load.mjs
 *   MONGO_IMAGE=mongo:6 node tests/fixtures/verify-load.mjs
 *
 * Requiere Docker en ejecución. No modifica la base del proyecto: usa una
 * base y un contenedor propios que se eliminan al finalizar.
 */
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const fixtureDir = resolve(dirname(fileURLToPath(import.meta.url)));
const image = process.env.MONGO_IMAGE || 'mongo:7';
const container = `starflix-fixtures-${process.pid}`;
const dbName = `starflix_fixtures_${process.pid}`;
const collections = {
  movies: 'movies.json',
  reviews: 'reviews.json',
  users: 'users.json',
};

function run(command, args) {
  return execFileSync(command, args, {
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  }).trim();
}

function docker(args) {
  return run('docker', args);
}

function mongosh(js) {
  return docker(['exec', container, 'mongosh', '--quiet', '--eval', js, dbName]);
}

function parseJsonOutput(text) {
  const line = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.startsWith('{'))
    .at(-1);
  if (!line) throw new Error(`Salida de mongosh no contiene JSON:\n${text}`);
  return JSON.parse(line);
}

function sleep(ms) {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

// 1. Validar los archivos antes de tocar Docker.
const expected = {};
for (const [name, file] of Object.entries(collections)) {
  const lines = readFileSync(join(fixtureDir, file), 'utf8')
    .split(/\r?\n/)
    .filter((line) => line.trim());
  const ids = new Set();
  for (const [index, line] of lines.entries()) {
    let doc;
    try {
      doc = JSON.parse(line);
    } catch (error) {
      throw new Error(`${file}:${index + 1} no es JSON válido: ${error.message}`);
    }
    const id = doc._id?.$oid ?? doc._id;
    if (id === undefined) throw new Error(`${file}:${index + 1} no tiene _id`);
    if (ids.has(id)) throw new Error(`${file} repite _id ${id}`);
    ids.add(id);
  }
  expected[name] = lines.length;
}

// 2. Arrancar el contenedor temporal.
try {
  docker(['info', '--format', '{{.ServerVersion}}']);
} catch {
  console.error('Docker no está disponible. Iniciá Docker Desktop y reintentá.');
  process.exit(1);
}

let started = false;
function cleanup() {
  if (!started) return;
  try {
    mongosh('db.dropDatabase()');
  } catch {
    /* el contenedor puede haberse detenido */
  }
  try {
    docker(['rm', '-f', container]);
  } catch {
    /* ya eliminado */
  }
}
process.on('exit', cleanup);
process.on('SIGINT', () => {
  cleanup();
  process.exit(130);
});

console.log(`Iniciando MongoDB temporal (${image})...`);
docker(['run', '-d', '--rm', '--name', container, image]);
started = true;

try {
  const deadline = Date.now() + 90_000;
  let ready = false;
  while (Date.now() < deadline) {
    try {
      const ping = docker([
        'exec',
        container,
        'mongosh',
        '--quiet',
        '--eval',
        'db.runCommand({ping: 1}).ok',
      ]);
      if (ping.includes('1')) {
        ready = true;
        break;
      }
    } catch {
      /* todavía arrancando */
    }
    sleep(1000);
  }
  if (!ready) throw new Error('MongoDB no respondió en 90 segundos.');

  docker(['cp', join(fixtureDir, '.'), `${container}:/fixtures`]);

  // 3. Importar cada colección como JSON Lines (formato nativo de mongoimport).
  for (const [name, file] of Object.entries(collections)) {
    docker([
      'exec',
      container,
      'mongoimport',
      '--db',
      dbName,
      '--collection',
      name,
      '--file',
      `/fixtures/${file}`,
      '--drop',
    ]);
  }

  // 4. Verificar que todos los documentos cargaron.
  const counts = parseJsonOutput(
    mongosh(`JSON.stringify({
      movies: db.movies.countDocuments({}),
      reviews: db.reviews.countDocuments({}),
      users: db.users.countDocuments({}),
    })`),
  );

  const failures = [];
  const expect = (condition, message) => {
    if (!condition) failures.push(message);
  };
  for (const [name, count] of Object.entries(expected)) {
    expect(counts[name] === count, `${name}: esperados ${count}, cargados ${counts[name]}`);
  }

  // 5. Verificar tipos BSON y anomalías intencionales de los fixtures.
  const shape = parseJsonOutput(
    mongosh(`const movie = db.movies.findOne({_id: ObjectId("64f000000000000000000001")});
      const review = db.reviews.findOne({_id: ObjectId("64f100000000000000000001")});
      const user = db.users.findOne({_id: "usr_0001"});
      JSON.stringify({
        movieIdIsObjectId: movie._id._bsontype === "ObjectId",
        movieReleasedIsDate: movie.released instanceof Date,
        movieGenresIsArray: Array.isArray(movie.genres),
        movieImdbIsObject: typeof movie.imdb === "object",
        reviewMovieIdIsObjectId: review.movie_id._bsontype === "ObjectId",
        reviewDateIsDate: review.date instanceof Date,
        reviewRatingIsNumber: typeof review.rating === "number",
        userIdIsString: typeof user._id === "string",
        userDisplayNameIsString: typeof user.displayName === "string",
        duplicateVotes: db.reviews.countDocuments({
          user_id: "usr_0001",
          movie_id: ObjectId("64f000000000000000000001"),
        }),
        orphanReviews: db.reviews.countDocuments({
          movie_id: ObjectId("64f999999999999999999999"),
        }),
        invalidRatings: db.reviews.countDocuments({ rating: { $gt: 5 } }),
        nullRatings: db.reviews.countDocuments({ rating: null }),
        emptyUserIds: db.reviews.countDocuments({ user_id: "" }),
        outOfRangeUserIds: db.reviews.countDocuments({ user_id: "usr_0000" }),
        stringGenres: db.movies.countDocuments({
          $expr: { $eq: [{ $type: "$genres" }, "string"] },
        }),
        stringYears: db.movies.countDocuments({
          $expr: { $eq: [{ $type: "$year" }, "string"] },
        }),
        stringRuntimes: db.movies.countDocuments({
          $expr: { $eq: [{ $type: "$runtime" }, "string"] },
        }),
        series: db.movies.countDocuments({ type: "series" }),
      })`),
  );

  expect(shape.movieIdIsObjectId, 'movies._id debe ser ObjectId');
  expect(shape.movieReleasedIsDate, 'movies.released debe ser Date');
  expect(shape.movieGenresIsArray, 'movies.genres debe ser array');
  expect(shape.movieImdbIsObject, 'movies.imdb debe ser objeto');
  expect(shape.reviewMovieIdIsObjectId, 'reviews.movie_id debe ser ObjectId');
  expect(shape.reviewDateIsDate, 'reviews.date debe ser Date en el documento canónico');
  expect(shape.reviewRatingIsNumber, 'reviews.rating debe ser numérico en el documento canónico');
  expect(shape.userIdIsString, 'users._id debe ser string');
  expect(shape.userDisplayNameIsString, 'users.displayName debe ser string');
  expect(shape.duplicateVotes === 2, `se esperaban 2 votos duplicados, hay ${shape.duplicateVotes}`);
  expect(shape.orphanReviews === 1, `se esperaba 1 reseña huérfana, hay ${shape.orphanReviews}`);
  expect(shape.invalidRatings === 2, `se esperaban 2 ratings fuera de rango, hay ${shape.invalidRatings}`);
  expect(shape.nullRatings === 2, `se esperaban 2 ratings nulos, hay ${shape.nullRatings}`);
  expect(shape.emptyUserIds === 1, `se esperaba 1 user_id vacío, hay ${shape.emptyUserIds}`);
  expect(shape.outOfRangeUserIds === 1, `se esperaba 1 user_id usr_0000, hay ${shape.outOfRangeUserIds}`);
  expect(shape.stringGenres === 1, `se esperaba 1 genres string, hay ${shape.stringGenres}`);
  expect(shape.stringYears === 2, `se esperaban 2 years string, hay ${shape.stringYears}`);
  expect(shape.stringRuntimes === 2, `se esperaban 2 runtimes string, hay ${shape.stringRuntimes}`);
  expect(shape.series === 1, `se esperaba 1 serie, hay ${shape.series}`);

  // 6. Crear los índices del script de inicialización y comprobarlos.
  mongosh(`
    db.movies.createIndex({ title: 1 });
    db.movies.createIndex({ year: 1 });
    db.reviews.createIndex({ movie_id: 1 });
    db.reviews.createIndex({ user_id: 1 });
    db.reviews.createIndex({ movie_id: 1, user_id: 1 });
  `);
  const indexes = parseJsonOutput(
    mongosh(`JSON.stringify({
      movies: db.movies.getIndexes().map((index) => index.name),
      reviews: db.reviews.getIndexes().map((index) => index.name),
    })`),
  );
  expect(indexes.movies.includes('title_1'), 'falta el índice movies.title_1');
  expect(indexes.movies.includes('year_1'), 'falta el índice movies.year_1');
  expect(indexes.reviews.includes('movie_id_1'), 'falta el índice reviews.movie_id_1');
  expect(indexes.reviews.includes('user_id_1'), 'falta el índice reviews.user_id_1');
  expect(indexes.reviews.includes('movie_id_1_user_id_1'), 'falta el índice compuesto de reviews');

  if (failures.length) {
    throw new Error(`Verificación fallida:\n- ${failures.join('\n- ')}`);
  }

  console.log('OK: fixtures cargados en la base temporal', dbName);
  console.log('   ', JSON.stringify(counts));
  console.log('    tipos BSON y anomalías intencionales verificados');
  console.log('    índices base verificados');
} finally {
  cleanup();
  started = false;
}
