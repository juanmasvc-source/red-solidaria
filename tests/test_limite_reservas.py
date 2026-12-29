import pytest

from red_solidaria import db
from red_solidaria.rutas import MAX_RESERVAS_ACTIVAS


@pytest.fixture
def al_limite(navegador, verificar):
    donante, org = navegador(), navegador()
    donante.registrar("d@ejemplo.ec")
    for _ in range(MAX_RESERVAS_ACTIVAS + 1):
        donante.post("/ofertas/nueva", {"titulo": "Pan", "categoria": "alimentos", "cantidad": "5", "zona": "La Mariscal"})
    org.registrar("o@ejemplo.ec", rol="organizacion")
    verificar("o@ejemplo.ec")
    for i in range(1, MAX_RESERVAS_ACTIVAS + 1):
        org.post(f"/ofertas/{i}/reservar")
    return donante, org


def _estado_ultima(app):
    with app.app_context():
        return db.conectar().execute("SELECT estado FROM ofertas ORDER BY id DESC").fetchone()[0]


def test_no_se_pasa_del_limite(app, al_limite):
    _, org = al_limite
    org.post(f"/ofertas/{MAX_RESERVAS_ACTIVAS + 1}/reservar")
    assert _estado_ultima(app) == "disponible"
    assert "Recoge o libera alguna" in org.get("/panel").get_data(as_text=True)


@pytest.mark.parametrize("accion", ["liberar", "entregada"])
def test_liberar_o_recibir_deja_reservar_otra(app, al_limite, accion):
    donante, org = al_limite
    donante.post(f"/ofertas/1/{accion}")
    org.post(f"/ofertas/{MAX_RESERVAS_ACTIVAS + 1}/reservar")
    assert _estado_ultima(app) == "reservada"
