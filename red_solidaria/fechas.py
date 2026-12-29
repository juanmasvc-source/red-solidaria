"""La fecha de hoy en Quito, sin depender de la zona horaria del servidor."""

from datetime import date, datetime, timedelta, timezone

# Ecuador continental no cambia de hora en el año, así que basta un desfase fijo.
QUITO = timezone(timedelta(hours=-5))


def hoy_en_quito() -> date:
    return datetime.now(QUITO).date()
