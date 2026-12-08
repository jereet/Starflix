from datetime import datetime, timezone

import pytest

from app.pipeline.reviews_rules import (
    evaluate_review,
    is_junk_comment,
    is_no_opinion_comment,
    is_valid_user_id,
    normalize_review_date,
    normalize_review_rating,
    pick_surviving_vote,
    resolve_canonical,
)

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
MOVIE = "a" * 24


def _review(**fields) -> dict:
    base = {
        "_id": {"$oid": "b" * 24},
        "movie_id": {"$oid": MOVIE},
        "user_id": "usr_0001",
        "user_name": "Ana",
        "user_email": "ana@example.com",
        "rating": 4,
        "comment": "Great movie, loved it",
        "date": {"$date": "2024-01-01T00:00:00Z"},
    }
    base.update(fields)
    return base


@pytest.mark.parametrize("value", ["usr_0001", "usr_0999", "usr_1500", "usr_2000"])
def test_usuarios_validos(value):
    assert is_valid_user_id(value)


@pytest.mark.parametrize("value", ["", "usr_0000", "usr_2001", "usr_1", "user_0001", None])
def test_usuarios_invalidos(value):
    assert not is_valid_user_id(value)


@pytest.mark.parametrize("value", ["", "   ", "...", "none", "TEST", "1234", " asdf ", "ASDFGHJKL", 42])
def test_comentarios_basura(value):
    assert is_junk_comment(value)


@pytest.mark.parametrize("value", ["ok", "awful", "great movie", "n/a", "movie", "1234 stars", None])
def test_comentarios_cortos_reales_y_vaciados_no_son_basura(value):
    assert not is_junk_comment(value)


@pytest.mark.parametrize("value", ["ok", " OK ", "idk", "n/a", "N/A", "No Comment"])
def test_comentarios_sin_opinion(value):
    assert is_no_opinion_comment(value)


@pytest.mark.parametrize("value", ["okay movie", "good", "nice", "", None, "none"])
def test_comentarios_con_opinion_o_basura_no_son_sin_opinion(value):
    assert not is_no_opinion_comment(value)


def test_comentario_ausente_sigue_siendo_basura():
    raw = _review()
    del raw["comment"]
    evaluation = evaluate_review(raw, {MOVIE}, NOW)
    assert (evaluation.removal.anomaly_type, evaluation.removal.field) == ("spam_review", "comment")


@pytest.mark.parametrize(("rating", "after_rating"), [(4, 4), ("3", 3), (2.0, 2)])
def test_sin_opinion_con_rating_valido_se_clasifica(rating, after_rating):
    evaluation = evaluate_review(_review(comment=" N/A ", rating=rating), {MOVIE}, NOW)
    assert evaluation.removal is None
    spam = evaluation.changes[0]
    assert (spam.anomaly_type, spam.field, spam.before, spam.after) == ("spam_review", "comment", " N/A ", None)
    patch = evaluation.to_patch()
    assert patch["comment"] is None
    assert patch.get("rating", rating) == after_rating


@pytest.mark.parametrize("rating", [None, 999, "bad"])
def test_sin_opinion_sin_rating_recuperable_se_elimina(rating):
    evaluation = evaluate_review(_review(comment="idk", rating=rating), {MOVIE}, NOW)
    assert (evaluation.removal.anomaly_type, evaluation.removal.field) == ("spam_review", "comment")
    assert evaluation.changes == []


def test_sin_opinion_con_fecha_invalida_se_audita_solo_la_baja():
    evaluation = evaluate_review(_review(comment="ok", date="yesterday"), {MOVIE}, NOW)
    assert evaluation.removal.anomaly_type == "invalid_date"
    assert evaluation.to_patch() is None


def test_resena_ya_clasificada_no_cambia():
    evaluation = evaluate_review(_review(comment=None), {MOVIE}, NOW)
    assert evaluation.removal is None and evaluation.changes == []


def test_resenas_de_usuarios_no_se_clasifican():
    evaluation = evaluate_review(_review(comment="ok", source="user"), {MOVIE}, NOW)
    assert evaluation.removal is None and evaluation.changes == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1707057516000, "2024-02-04T14:38:36Z"),
        ("2026-02-18", "2026-02-18T00:00:00Z"),
        ("14/04/2026", "2026-04-14T00:00:00Z"),
        ("06/04/2024", "2024-04-06T00:00:00Z"),
    ],
)
def test_fechas_reconocibles_se_convierten(raw, expected):
    out = normalize_review_date(raw, NOW)
    assert (out.action, out.after_iso) == ("set", expected)


@pytest.mark.parametrize(
    "raw",
    ["yesterday", "circa 2023", {"$date": "2027-04-11T15:22:05Z"}, "2027-01-01", "31/02/2024", None],
)
def test_fechas_no_interpretables_o_futuras_eliminan(raw):
    assert normalize_review_date(raw, NOW).action == "remove"


def test_fecha_bson_pasada_no_se_toca():
    assert normalize_review_date({"$date": "2024-01-01T00:00:00Z"}, NOW).action == "ok"


@pytest.mark.parametrize(
    ("raw", "action", "after"),
    [(4, "ok", None), (None, "ok", None), ("4", "set", 4), (999, "set", None), (-1, "set", None), (0, "set", None)],
)
def test_normalizacion_de_ratings(raw, action, after):
    out = normalize_review_rating(raw)
    assert out.action == action
    assert out.after == after


def test_precedencia_de_bajas():
    orphan = evaluate_review(_review(user_id=""), set(), NOW)
    assert orphan.removal.anomaly_type == "orphan_review"

    bad_user = evaluate_review(_review(user_id="usr_0000", comment="..."), {MOVIE}, NOW)
    assert (bad_user.removal.anomaly_type, bad_user.removal.field) == ("invalid_review_user", "user_id")

    junk = evaluate_review(_review(comment="none", date="yesterday"), {MOVIE}, NOW)
    assert (junk.removal.anomaly_type, junk.removal.field) == ("spam_review", "comment")

    bad_date = evaluate_review(_review(date="circa 2023"), {MOVIE}, NOW)
    assert bad_date.removal.anomaly_type == "invalid_date"
    assert bad_date.to_patch() is None


def test_resenas_de_usuarios_reales_no_se_purgan_por_comentario():
    evaluation = evaluate_review(_review(comment="", source="user"), {MOVIE}, NOW)
    assert evaluation.removal is None


def test_correcciones_combinadas_generan_un_parche():
    evaluation = evaluate_review(_review(date="06/04/2024", rating="5"), {MOVIE}, NOW)
    assert evaluation.removal is None
    assert evaluation.to_patch() == {
        "id": "b" * 24,
        "dateIso": "2024-04-06T00:00:00Z",
        "rating": 5,
    }
    assert [c.anomaly_type for c in evaluation.changes] == ["invalid_date", "invalid_review_rating"]


def test_rating_fuera_de_rango_queda_nulo_para_el_llm():
    evaluation = evaluate_review(_review(rating=999), {MOVIE}, NOW)
    assert evaluation.to_patch() == {"id": "b" * 24, "rating": None}
    assert evaluation.rating_after is None
    change = evaluation.changes[0]
    assert (change.anomaly_type, change.field, change.before, change.after) == (
        "invalid_review_rating", "rating", 999, None,
    )


DUPLICATE = "d" * 24


def test_resena_de_pelicula_duplicada_se_reasigna_a_la_canonica():
    evaluation = evaluate_review(
        _review(movie_id={"$oid": DUPLICATE}, rating="4"), {MOVIE}, NOW, {DUPLICATE: MOVIE}
    )
    assert evaluation.removal is None
    assert evaluation.movie_id == MOVIE
    assert evaluation.to_patch() == {"id": "b" * 24, "movieId": MOVIE, "rating": 4}
    reassigned = evaluation.changes[0]
    assert (reassigned.anomaly_type, reassigned.field, reassigned.before, reassigned.after) == (
        "duplicate_movie_review", "movie_id", DUPLICATE, MOVIE,
    )


def test_resena_reasignada_sigue_sujeta_a_las_demas_bajas():
    evaluation = evaluate_review(
        _review(movie_id={"$oid": DUPLICATE}, user_id="usr_0000"), {MOVIE}, NOW, {DUPLICATE: MOVIE}
    )
    assert evaluation.removal.anomaly_type == "invalid_review_user"
    assert evaluation.to_patch() is None


def test_canonica_inexistente_deja_la_resena_huerfana():
    evaluation = evaluate_review(
        _review(movie_id={"$oid": DUPLICATE}), {MOVIE}, NOW, {DUPLICATE: "e" * 24}
    )
    assert evaluation.removal.anomaly_type == "orphan_review"


def test_resolve_canonical_sigue_cadenas_y_corta_ciclos():
    chain = {"a": "b", "b": MOVIE}
    assert resolve_canonical("a", chain, {MOVIE}) == MOVIE
    assert resolve_canonical("a", {"a": "b", "b": "a"}, {MOVIE}) is None
    assert resolve_canonical(MOVIE, chain, {MOVIE}) is None


def test_voto_superviviente_prioriza_rating_fecha_comentario_e_id():
    con_rating = _review(rating=3, date={"$date": "2023-01-01T00:00:00Z"})
    nulo_reciente = {**_review(rating=None, date={"$date": "2024-06-01T00:00:00Z"}), "_id": {"$oid": "c" * 24}}
    assert pick_surviving_vote([con_rating, nulo_reciente]) is con_rating

    viejo = _review(date={"$date": "2023-01-01T00:00:00Z"})
    nuevo = {**_review(date={"$date": "2024-01-01T00:00:00Z"}), "_id": {"$oid": "1" * 24}}
    assert pick_surviving_vote([viejo, nuevo]) is nuevo

    corto = {**_review(comment="ok"), "_id": {"$oid": "f" * 24}}
    largo = _review(comment="A much longer and detailed comment")
    assert pick_surviving_vote([corto, largo]) is largo

    a = {**_review(), "_id": {"$oid": "1" * 24}}
    b = {**_review(), "_id": {"$oid": "2" * 24}}
    assert pick_surviving_vote([a, b]) is b
