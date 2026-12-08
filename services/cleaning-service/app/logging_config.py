import logging


def configure_logging(level_name: str) -> None:
    """Configura el logging de texto plano compartido por la API y el pipeline de curación."""
    normalized = "WARNING" if level_name.lower() == "warn" else level_name.upper()
    logging.basicConfig(
        level=getattr(logging, normalized, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    # httpx registra cada request en INFO; durante la curación son miles de llamadas.
    logging.getLogger("httpx").setLevel(logging.WARNING)
