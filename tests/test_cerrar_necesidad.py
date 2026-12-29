import pytest

from red_solidaria import db


@pytest.fixture
def entregar(app, navegador, verificar):
    """Entrega una oferta reservada para una necesidad de 60 panes y devuelve cómo queda la necesidad."""

    def _entregar(cantidad, unidad="panes", veces=1, con_necesidad=True):
        donante, org = navegador(), navegador()
        donante.registrar("d@ejemplo.ec")
        org.registrar("o@ejemplo.ec", rol="organizacion")
        verificar("o@ejemplo.ec")
        comun = {"categoria": "alimentos", "zona": "La Mariscal"}
        org.post("/necesidades/nueva", {**comun, "titulo": "Desayunos", "cantidad": "60", "unidad": "panes", "urgencia": "alta"})
        donante.post("/ofertas/nueva", {**comun, "titulo": "Pan", "cantidad": str(cantidad), "unidad": unidad})
        org.post("/ofertas/1/reservar", {"necesidad_id": "1"} if con_necesidad else {})
        for _ in range(veces):
            donante.post("/ofertas/1/entregada")
        with app.app_context():
            return tuple(db.conectar().execute("SELECT estado, cantidad FROM necesidades").fetchone())

    return _entregar


def test_entrega_completa_cierra_la_necesidad(entregar):
    assert entregar(60) == ("cubierta", 60)


def test_entrega_parcial_descuenta_una_sola_vez(entregar):
    assert entregar(20, unidad="Panes", veces=2) == ("abierta", 40)


def test_unidades_distintas_no_se_restan(entregar):
    assert entregar(60, unidad="cajas") == ("abierta", 60)


def test_reserva_sin_necesidad_no_toca_nada(entregar):
    assert entregar(60, con_necesidad=False) == ("abierta", 60)
