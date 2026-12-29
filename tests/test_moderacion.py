import pytest

from red_solidaria import db


@pytest.fixture
def escena(app, navegador, verificar):
    """Una donación reservada por una organización verificada que también publicó una necesidad."""
    with app.app_context():
        db.crear_usuario("admin@ejemplo.ec", "clave-segura", "Admin", "admin", "La Mariscal", verificada=True)
    admin, donante, org = navegador(), navegador(), navegador()
    admin.entrar("admin@ejemplo.ec")
    donante.registrar("d@ejemplo.ec")
    donante.post("/ofertas/nueva", {"titulo": "Pan", "categoria": "alimentos", "cantidad": "5", "zona": "La Mariscal"})
    org.registrar("org@ejemplo.ec", rol="organizacion", nombre="Fundación X")
    verificar("org@ejemplo.ec")
    org.post("/necesidades/nueva", {"titulo": "Desayunos", "categoria": "alimentos", "cantidad": "5",
                                    "zona": "La Mariscal", "urgencia": "alta"})
    org.post("/ofertas/1/reservar")
    return admin, donante, org


def _uno(app, sql):
    with app.app_context():
        return db.conectar().execute(sql).fetchone()[0]


def test_revocar_oculta_necesidades_y_libera_reservas(app, escena):
    admin, _, org = escena
    uid = _uno(app, "SELECT id FROM usuarios WHERE correo = 'org@ejemplo.ec'")
    assert "Quitar verificación" in admin.get("/admin").get_data(as_text=True)
    assert admin.post(f"/admin/organizaciones/{uid}/revocar").status_code == 302
    assert "Desayunos" not in admin.get("/necesidades").get_data(as_text=True)
    assert _uno(app, "SELECT estado FROM ofertas") == "disponible"
    assert org.get("/sugerencias").status_code == 302
    assert admin.post(f"/admin/organizaciones/{uid}/revocar").status_code == 404


def test_admin_elimina_publicaciones(app, escena):
    admin, _, _ = escena
    assert "/admin/necesidades/1/eliminar" in admin.get("/necesidades").get_data(as_text=True)
    assert admin.post("/admin/ofertas/1/eliminar").status_code == 302
    assert admin.post("/admin/necesidades/1/eliminar").status_code == 302
    assert _uno(app, "SELECT (SELECT COUNT(*) FROM ofertas) + (SELECT COUNT(*) FROM necesidades)") == 0


def test_lo_entregado_no_se_elimina(escena):
    admin, donante, _ = escena
    donante.post("/ofertas/1/entregada")
    assert admin.post("/admin/ofertas/1/eliminar").status_code == 404


def test_solo_la_administracion_modera(escena):
    _, donante, org = escena
    for n in (donante, org):
        for url in ("/admin/organizaciones/3/revocar", "/admin/ofertas/1/eliminar", "/admin/necesidades/1/eliminar"):
            assert n.post(url).status_code == 403
        assert "/admin/" not in n.get("/necesidades").get_data(as_text=True)
