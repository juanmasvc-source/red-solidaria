import pytest

from red_solidaria import db


@pytest.fixture
def escena(app, navegador, verificar):
    """Una organización sin verificar que ya entregó una donación y tiene otra disponible."""
    with app.app_context():
        db.crear_usuario("admin@ejemplo.ec", "clave-segura", "Admin", "admin", "La Mariscal", verificada=True)
    admin, donante, org = navegador(), navegador(), navegador()
    admin.entrar("admin@ejemplo.ec")
    donante.registrar("d@ejemplo.ec", rol="organizacion", nombre="Rosa Pérez")
    for titulo in ("Pan de Rosa", "Arroz de Rosa"):
        donante.post("/ofertas/nueva", {"titulo": titulo, "descripcion": "Llama a Rosa", "categoria": "alimentos",
                                        "cantidad": "5", "zona": "La Mariscal"})
    org.registrar("o@ejemplo.ec", rol="organizacion")
    verificar("o@ejemplo.ec")
    org.post("/ofertas/1/reservar")
    donante.post("/ofertas/1/entregada")
    return admin, donante, org


def _ofertas(app):
    with app.app_context():
        return [dict(f) for f in db.conectar().execute(
            "SELECT o.*, u.nombre AS donante FROM ofertas o JOIN usuarios u ON u.id = o.donante_id")]


def test_lo_entregado_no_se_elimina(app, escena):
    _, donante, _ = escena
    donante.post("/ofertas/1/eliminar")
    donante.post("/ofertas/2/eliminar")
    assert [o["id"] for o in _ofertas(app)] == [1]


@pytest.mark.parametrize("quien, ruta", [("donante", "/cuenta/eliminar"), ("admin", "/admin/organizaciones/2/rechazar")])
def test_borrar_la_cuenta_conserva_el_impacto_sin_datos_personales(app, escena, quien, ruta):
    admin, donante, org = escena
    {"admin": admin, "donante": donante}[quien].post(ruta)
    (oferta,) = _ofertas(app)
    assert (oferta["estado"], oferta["categoria"], oferta["cantidad"]) == ("entregada", "alimentos", 5)
    assert "Rosa" not in str(oferta)
    assert "<strong>1</strong><span>entregas hechas" in org.get("/").get_data(as_text=True)
    assert org.get("/panel").status_code == 200


def test_nadie_entra_con_la_cuenta_anonima(escena, navegador):
    _, donante, _ = escena
    donante.post("/cuenta/eliminar")
    assert navegador().entrar("cuenta-eliminada@invalid", "!").status_code == 400


def test_rechazar_no_toca_a_las_verificadas(app, escena, verificar):
    admin, _, _ = escena
    verificar("d@ejemplo.ec")
    admin.post("/admin/organizaciones/2/rechazar")
    assert {o["donante"] for o in _ofertas(app)} == {"Rosa Pérez"}
