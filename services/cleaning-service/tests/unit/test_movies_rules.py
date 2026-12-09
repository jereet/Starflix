import pytest

from app.pipeline import movies_rules

from app.pipeline.movies_rules import (
    duplicate_key,
    pick_canonical,
    evaluate_movie,
    extract_date_year,
    normalize_genres,
    normalize_imdb_rating,
    normalize_imdb_votes,
    normalize_runtime,
    normalize_title,
    normalize_year,
)


def test_titulo_con_espacios_espurios():
    out = normalize_title("  The   Matrix ")
    assert (out.action, out.after) == ("set", "The Matrix")
    assert normalize_title("The Matrix").action == "ok"


@pytest.mark.parametrize(
    ("raw", "released", "expected"),
    [
        ("1994", None, 1994),
        ("2015è", None, 2015),
        ("circa 1999", None, 1999),
        (-2015, None, 2015),
        (-2015, 2014, 2014),
        (5000, None, None),
        ("2006è2007", 2007, 2007),
        ("sin año", 1980, 1980),
        ("sin año", None, None),
        (1994.0, None, 1994),
    ],
)
def test_normalizacion_de_anios(raw, released, expected):
    out = normalize_year(raw, released)
    assert out.action == "set"
    assert out.after == expected
    assert out.reason


def test_anio_valido_o_nulo_no_se_toca():
    assert normalize_year(1994, None).action == "ok"
    assert normalize_year(None, 1994).action == "ok"


def test_anio_maximo_es_el_anio_en_curso(monkeypatch):
    # Se fija el "año en curso" para no depender de la fecha real.
    monkeypatch.setattr(movies_rules, "current_year", lambda: 2026)
    assert normalize_year(2026, None).action == "ok"
    assert normalize_year(2027, None).after is None
    assert normalize_year("2026è2027", None).after == 2026
    assert movies_rules.year_candidates("1999 / 2027 / 2003") == (1999, 2003)


def test_anio_con_varios_candidatos_sin_evidencia_se_delega_al_llm():
    out = normalize_year("2006è2007", None)
    assert out.action == "defer"
    assert out.candidates == (2006, 2007)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("120", 120),
        ("120 min", 120),
        ("2h 4m", 124),
        ("1h", 60),
        ("95 minutes", 95),
        (-180, 180),
        (1256, None),
        (0, None),
        ("abc", None),
        (101.6, 102),
    ],
)
def test_normalizacion_de_duraciones(raw, expected):
    out = normalize_runtime(raw)
    assert (out.action, out.after) == ("set", expected)


def test_duracion_valida_no_se_toca():
    assert normalize_runtime(120).action == "ok"
    assert normalize_runtime(None).action == "ok"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Action, Drama", ["Action", "Drama"]),
        ("Drama / Thriller", ["Drama", "Thriller"]),
        ("Comedy|Drama|Comedy", ["Comedy", "Drama"]),
        ([" Action", "Action", "Drama "], ["Action", "Drama"]),
        ("", None),
    ],
)
def test_homogeneizacion_de_generos(raw, expected):
    out = normalize_genres(raw)
    assert (out.action, out.after) == ("set", expected)


def test_generos_validos_no_se_tocan():
    assert normalize_genres(["Action", "Drama"]).action == "ok"


def test_rating_imdb():
    assert normalize_imdb_rating(7.2).action == "ok"
    assert normalize_imdb_rating(7).action == "ok"
    out = normalize_imdb_rating("7.2")
    assert (out.action, out.after) == ("set", 7.2)
    assert normalize_imdb_rating("").after is None
    assert normalize_imdb_rating(84).after == 8.4
    assert normalize_imdb_rating("60").after == 6.0
    assert normalize_imdb_rating(14.5).after == 1.4
    assert normalize_imdb_rating(-1).after is None
    assert normalize_imdb_rating(450).after is None


def test_votos_imdb():
    assert normalize_imdb_votes(1208).action == "ok"
    assert normalize_imdb_votes("1,208").after == 1208
    assert normalize_imdb_votes("").after is None
    assert normalize_imdb_votes(-3).after is None


def test_anio_de_fecha_extended_json():
    assert extract_date_year({"$date": "1982-06-25T00:00:00Z"}) == 1982
    assert extract_date_year({"$date": {"$numberLong": "-2208988800000"}}) == 1900
    assert extract_date_year(None) is None


def test_evaluacion_completa_construye_parche_y_delegados():
    raw = {
        "_id": {"$oid": "573a13a4f29313caabd10527"},
        "title": " Blade  Runner ",
        "year": "1982",
        "runtime": "117 min",
        "genres": "Sci-Fi, Thriller",
        "released": {"$date": "1982-06-25T00:00:00Z"},
        "imdb": {"rating": 81, "votes": "412,000", "id": 83658},
    }
    evaluation = evaluate_movie(raw)
    assert evaluation.movie_id == "573a13a4f29313caabd10527"
    assert evaluation.label == "Blade Runner"
    assert evaluation.deferred == []
    assert evaluation.to_patch() == {
        "id": "573a13a4f29313caabd10527",
        "title": "Blade Runner",
        "year": 1982,
        "runtime": 117,
        "genres": ["Sci-Fi", "Thriller"],
        "imdb": {"rating": 8.1, "votes": 412000},
    }
    types = {change.field: change.anomaly_type for change in evaluation.changes}
    assert types["imdb.votes"] == "invalid_imdb_rating"
    assert types["title"] == "title_whitespace"


def test_documento_limpio_no_genera_parche():
    raw = {
        "_id": {"$oid": "a" * 24},
        "title": "Heat",
        "year": 1995,
        "runtime": 170,
        "genres": ["Action"],
        "imdb": {"rating": 8.2, "votes": 500000},
    }
    evaluation = evaluate_movie(raw)
    assert evaluation.to_patch() is None
    assert evaluation.deferred == []


def test_canonica_prioriza_completitud_votos_e_id():
    pobre = {"_id": {"$oid": "0" * 23 + "1"}, "title": "Heat", "year": 1995}
    completa = {
        "_id": {"$oid": "0" * 23 + "2"},
        "title": "heat ",
        "year": 1995,
        "plot": "x",
        "fullplot": "y",
        "imdb": {"votes": 10},
    }
    igual_mas_votos = {**completa, "_id": {"$oid": "0" * 23 + "3"}, "imdb": {"votes": 99}}
    assert pick_canonical([pobre, completa])["_id"]["$oid"].endswith("2")
    assert pick_canonical([completa, igual_mas_votos])["_id"]["$oid"].endswith("3")
    empate = {**completa, "_id": {"$oid": "0" * 23 + "4"}}
    assert pick_canonical([empate, completa])["_id"]["$oid"].endswith("2")


def test_clave_de_duplicado_normaliza_titulo():
    assert duplicate_key({"title": "  The  Matrix ", "year": 1999}) == ("the matrix", 1999)
    assert duplicate_key({"title": "", "year": 1999}) is None
