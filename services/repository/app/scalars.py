from datetime import datetime, timezone
import json
import re
from typing import Any, NewType

from bson import ObjectId, json_util
import strawberry

from app.errors import bad_user_input

VALID_USER_ID_PATTERN = r"^usr_(000[1-9]|00[1-9]\d|0[1-9]\d{2}|1\d{3}|2000)$"
_VALID_USER_ID_RE = re.compile(VALID_USER_ID_PATTERN)

MOVIE_YEAR_MIN = 1888


def current_utc_year() -> int:
    """Año en curso (UTC); es el máximo válido de `movies.year`.

    Se evalúa en cada llamada (no al importar) para que el rango acompañe el
    paso del tiempo sin reiniciar el servicio y para poder fijarlo en tests.
    """
    return datetime.now(timezone.utc).year


def serialize_extended_json(value: Any) -> Any:
    """Serializa documentos BSON a MongoDB Extended JSON (relaxed)."""
    return json.loads(json_util.dumps(value, json_options=json_util.RELAXED_JSON_OPTIONS))


def parse_extended_json(value: Any) -> Any:
    """Convierte valores JSON/Extended JSON entrantes en tipos BSON nativos."""
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        try:
            return json_util.loads(json.dumps(value))
        except Exception as exc:
            raise bad_user_input(f"ExtendedJSON inválido: {exc}") from exc
    if isinstance(value, str):
        try:
            return json_util.loads(value)
        except Exception as exc:
            raise bad_user_input(f"ExtendedJSON inválido: {exc}") from exc
    return value


ExtendedJSON = strawberry.scalar(
    NewType("ExtendedJSON", object),
    name="ExtendedJSON",
    description="MongoDB Extended JSON (relaxed) preservando tipos BSON ($oid, $date).",
    serialize=serialize_extended_json,
    parse_value=parse_extended_json,
)


def parse_object_id(value: str, field_name: str = "id") -> ObjectId:
    if not isinstance(value, str) or not ObjectId.is_valid(value):
        raise bad_user_input(f"El campo '{field_name}' debe ser un ObjectId hexadecimal válido.")
    return ObjectId(value)


def is_valid_user_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_VALID_USER_ID_RE.match(value))


def require_valid_user_id(value: str, field_name: str = "userId") -> str:
    if not is_valid_user_id(value):
        raise bad_user_input(
            f"El campo '{field_name}' debe pertenecer al rango válido usr_0001..usr_2000."
        )
    return value


def to_iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_iso_datetime(value: str, field_name: str = "date") -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise bad_user_input(f"El campo '{field_name}' debe ser una fecha ISO-8601 válida.")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise bad_user_input(f"El campo '{field_name}' no tiene formato ISO-8601 válido.") from exc
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
