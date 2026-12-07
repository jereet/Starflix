#!/bin/bash
set -euo pipefail

DB_NAME="${MONGO_INITDB_DATABASE:-peliculas-proyectos}"
INIT_DIR="/docker-entrypoint-initdb.d"
SEED_MARKER="/data/db/.starflix-seed-done"

echo "========================================="
echo "Inicializando Base de Datos ${DB_NAME}"
echo "========================================="

echo "Importando coleccion movies..."
gunzip -c "${INIT_DIR}/movies.json.gz" | mongoimport --db "${DB_NAME}" --collection movies

echo "Importando coleccion reviews..."
gunzip -c "${INIT_DIR}/reviews.json.gz" | mongoimport --db "${DB_NAME}" --collection reviews

echo "Creando indices iniciales..."
mongosh --quiet "${DB_NAME}" --eval '
    db.movies.createIndex({ title: 1 });
    db.movies.createIndex({ year: 1 });
    db.reviews.createIndex({ movie_id: 1 });
    db.reviews.createIndex({ user_id: 1 });
    db.reviews.createIndex({ movie_id: 1, user_id: 1 });
'

touch "${SEED_MARKER}"
echo "Inicializacion completada con exito."
