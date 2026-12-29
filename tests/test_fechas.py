from datetime import date, datetime, timezone

import pytest

from red_solidaria import fechas


@pytest.fixture
def noche_en_quito(monkeypatch):
    """Son las 20:00 del 27 en Quito, que en UTC ya es la 01:00 del 28."""

    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 28, 1, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(fechas, "datetime", Reloj)


def _publicar(n, titulo, caduca):
    return n.post("/ofertas/nueva", {"titulo": titulo, "categoria": "alimentos", "cantidad": "40",
                                     "zona": "La Mariscal", "caduca": caduca})


def test_hoy_es_la_fecha_de_quito(noche_en_quito):
    assert fechas.hoy_en_quito() == date(2026, 12, 27)


def test_lo_que_caduca_hoy_se_ve_toda_la_noche(noche_en_quito, navegador):
    n = navegador()
    n.registrar("pan@ejemplo.ec")
    assert _publicar(n, "Pan de hoy", "2026-12-27").status_code == 302
    for url in ("/ofertas", "/api/ofertas"):
        assert "Pan de hoy" in n.get(url).get_data(as_text=True)
    assert "Pan de hoy" in n.get("/").get_data(as_text=True)


def test_lo_de_ayer_se_rechaza(noche_en_quito, navegador):
    n = navegador()
    n.registrar("pan@ejemplo.ec")
    assert _publicar(n, "Pan de ayer", "2026-12-26").status_code == 400
