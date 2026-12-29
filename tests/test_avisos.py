import pytest

from red_solidaria import db

AVISO = "La donación «Pan» que reservaste se eliminó"


@pytest.fixture
def escena(app, navegador, verificar):
    """Una organización sin verificar donó algo que otra, verificada, ya reservó."""
    with app.app_context():
        db.crear_usuario("admin@ejemplo.ec", "clave-segura", "Admin", "admin", "La Mariscal", verificada=True)
    admin, donante, org = navegador(), navegador(), navegador()
    admin.entrar("admin@ejemplo.ec")
    donante.registrar("d@ejemplo.ec", rol="organizacion")
    donante.post("/ofertas/nueva", {"titulo": "Pan", "categoria": "alimentos", "cantidad": "5", "zona": "La Mariscal"})
    org.registrar("o@ejemplo.ec", rol="organizacion")
    verificar("o@ejemplo.ec")
    return admin, donante, org


@pytest.mark.parametrize("quien, ruta", [
    ("admin", "/admin/organizaciones/2/rechazar"), ("donante", "/cuenta/eliminar"), ("donante", "/ofertas/1/eliminar"),
])
def test_avisa_a_quien_reservo(escena, quien, ruta):
    admin, donante, org = escena
    org.post("/ofertas/1/reservar")
    {"admin": admin, "donante": donante}[quien].post(ruta)
    assert AVISO in org.get("/panel").get_data(as_text=True)
    org.post("/avisos/borrar")
    assert AVISO not in org.get("/panel").get_data(as_text=True)


def test_sin_reserva_no_hay_aviso(app, escena):
    _, donante, _ = escena
    donante.post("/ofertas/1/eliminar")
    with app.app_context():
        assert db.conectar().execute("SELECT COUNT(*) FROM avisos").fetchone()[0] == 0
