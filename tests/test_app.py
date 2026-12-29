import json

from red_solidaria import db


def test_inicio_y_paginas_publicas(cliente):
    for url in ("/", "/ofertas", "/necesidades", "/privacidad", "/registro", "/entrar"):
        assert cliente.get(url).status_code == 200


def test_post_sin_csrf_se_rechaza(cliente):
    assert cliente.post("/entrar", data={"correo": "a@b.ec", "clave": "x"}).status_code == 400


def test_registro_pide_aceptar_privacidad(navegador):
    n = navegador()
    r = n.post("/registro", {"rol": "donante", "nombre": "Ana", "correo": "ana@ejemplo.ec",
                             "clave": "clave-segura", "zona": "La Mariscal"})
    assert r.status_code == 400
    assert "política de privacidad" in r.get_data(as_text=True)


def test_contrasena_guardada_con_hash(app, navegador):
    navegador().registrar("ana@ejemplo.ec")
    with app.app_context():
        fila = db.conectar().execute("SELECT clave_hash FROM usuarios").fetchone()
    assert "clave-segura" not in fila["clave_hash"]


def test_correo_repetido(navegador):
    navegador().registrar("ana@ejemplo.ec")
    assert navegador().registrar("ANA@ejemplo.ec").status_code == 400


def test_entrar_con_clave_incorrecta(navegador):
    navegador().registrar("ana@ejemplo.ec")
    assert navegador().entrar("ana@ejemplo.ec", "mala").status_code == 400
    assert navegador().entrar("ana@ejemplo.ec").status_code == 302


def test_redireccion_abierta_bloqueada(navegador):
    navegador().registrar("ana@ejemplo.ec")
    n = navegador()
    r = n.post("/entrar?siguiente=//sitio-malo.com", {"correo": "ana@ejemplo.ec", "clave": "clave-segura"})
    assert r.headers["Location"] == "/panel"


def _publicar_oferta(n, **kw):
    datos = {"titulo": "Pan del día", "categoria": "alimentos", "cantidad": "40", "unidad": "panes",
             "zona": "La Mariscal", "caduca": ""}
    datos.update(kw)
    return n.post("/ofertas/nueva", datos)


def test_flujo_completo_donacion(app, navegador, verificar):
    donante = navegador()
    donante.registrar("panaderia@ejemplo.ec")
    assert _publicar_oferta(donante).status_code == 302
    assert "Pan del día" in donante.get("/ofertas").get_data(as_text=True)

    org = navegador()
    org.registrar("comedor@ejemplo.ec", rol="organizacion", zona="Manuela Sáenz (Centro)", nombre="Comedor")
    # Sin verificar no puede publicar necesidades.
    assert org.get("/necesidades/nueva").status_code == 302
    verificar("comedor@ejemplo.ec")

    r = org.post("/necesidades/nueva", {"titulo": "Pan para el desayuno", "categoria": "alimentos", "cantidad": "60",
                                        "zona": "Manuela Sáenz (Centro)", "urgencia": "alta"})
    assert r.status_code == 302
    html = org.get("/sugerencias").get_data(as_text=True)
    assert "Pan del día" in html and "coincidencia" in html

    with app.app_context():
        oferta_id = db.conectar().execute("SELECT id FROM ofertas").fetchone()["id"]
    org.post(f"/ofertas/{oferta_id}/reservar")
    # El correo del donante solo lo ve la organización que reservó.
    assert "panaderia@ejemplo.ec" in org.get("/panel").get_data(as_text=True)
    assert "panaderia@ejemplo.ec" not in navegador().get("/ofertas").get_data(as_text=True)
    assert "comedor@ejemplo.ec" in donante.get("/panel").get_data(as_text=True)
    assert "Pan del día" not in navegador().get("/ofertas").get_data(as_text=True)

    donante.post(f"/ofertas/{oferta_id}/entregada")
    with app.app_context():
        assert db.conectar().execute("SELECT estado FROM ofertas").fetchone()["estado"] == "entregada"
    assert "entregas hechas" in navegador().get("/").get_data(as_text=True)


def test_no_se_reserva_dos_veces(app, navegador, verificar):
    donante = navegador()
    donante.registrar("d@ejemplo.ec")
    _publicar_oferta(donante)
    org1, org2 = navegador(), navegador()
    org1.registrar("o1@ejemplo.ec", rol="organizacion")
    org2.registrar("o2@ejemplo.ec", rol="organizacion")
    verificar("o1@ejemplo.ec")
    verificar("o2@ejemplo.ec")
    org1.post("/ofertas/1/reservar")
    org2.post("/ofertas/1/reservar")
    with app.app_context():
        fila = db.conectar().execute("SELECT reservada_por FROM ofertas WHERE id = 1").fetchone()
        o1 = db.conectar().execute("SELECT id FROM usuarios WHERE correo = 'o1@ejemplo.ec'").fetchone()
    assert fila["reservada_por"] == o1["id"]


def test_solo_el_dueno_cambia_su_oferta(navegador):
    a, b = navegador(), navegador()
    a.registrar("a@ejemplo.ec")
    b.registrar("b@ejemplo.ec")
    _publicar_oferta(a)
    assert b.post("/ofertas/1/eliminar").status_code == 403
    assert b.post("/ofertas/1/entregada").status_code == 403


def test_validaciones_de_oferta(navegador):
    n = navegador()
    n.registrar("a@ejemplo.ec")
    assert _publicar_oferta(n, cantidad="0").status_code == 400
    assert _publicar_oferta(n, categoria="armas").status_code == 400
    assert _publicar_oferta(n, caduca="2000-01-01").status_code == 400
    assert _publicar_oferta(n, zona="Marte").status_code == 400


def test_xss_escapado(navegador):
    n = navegador()
    n.registrar("a@ejemplo.ec")
    _publicar_oferta(n, titulo="<script>alert(1)</script>")
    html = n.get("/ofertas").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html


def test_admin_verifica_organizaciones(app, navegador):
    with app.app_context():
        db.crear_usuario("admin@ejemplo.ec", "clave-segura", "Admin", "admin", "La Mariscal", verificada=True)
    org = navegador()
    org.registrar("org@ejemplo.ec", rol="organizacion", nombre="Fundación X")
    assert org.get("/admin").status_code == 403
    admin = navegador()
    admin.entrar("admin@ejemplo.ec")
    assert "Fundación X" in admin.get("/admin").get_data(as_text=True)
    with app.app_context():
        uid = db.conectar().execute("SELECT id FROM usuarios WHERE correo = 'org@ejemplo.ec'").fetchone()["id"]
    admin.post(f"/admin/organizaciones/{uid}/verificar")
    assert org.get("/necesidades/nueva").status_code == 200


def test_descargar_y_eliminar_mis_datos(app, navegador, verificar):
    donante = navegador()
    donante.registrar("d@ejemplo.ec")
    _publicar_oferta(donante)
    org = navegador()
    org.registrar("o@ejemplo.ec", rol="organizacion")
    verificar("o@ejemplo.ec")
    org.post("/ofertas/1/reservar")

    datos = json.loads(org.get("/cuenta/mis-datos").get_data(as_text=True))
    assert datos["cuenta"]["correo"] == "o@ejemplo.ec"
    assert "clave_hash" not in datos["cuenta"]

    # Al borrar la organización, la donación reservada vuelve a estar disponible.
    org.post("/cuenta/eliminar")
    with app.app_context():
        con = db.conectar()
        assert con.execute("SELECT COUNT(*) FROM usuarios WHERE correo = 'o@ejemplo.ec'").fetchone()[0] == 0
        assert con.execute("SELECT estado FROM ofertas WHERE id = 1").fetchone()["estado"] == "disponible"

    donante.post("/cuenta/eliminar")
    with app.app_context():
        assert db.conectar().execute("SELECT COUNT(*) FROM ofertas").fetchone()[0] == 0


def test_datos_demo(app):
    runner = app.test_cli_runner()
    resultado = runner.invoke(args=["datos-demo"])
    assert "cargados" in resultado.output
    with app.app_context():
        assert db.conectar().execute("SELECT COUNT(*) FROM ofertas").fetchone()[0] == 3
    runner.invoke(args=["datos-demo"])  # dos veces no duplica
    with app.app_context():
        assert db.conectar().execute("SELECT COUNT(*) FROM ofertas").fetchone()[0] == 3


def test_clave_secreta_estable(tmp_path):
    from red_solidaria import create_app

    config = {"TESTING": True, "BASE_DE_DATOS": str(tmp_path / "x.sqlite")}
    a = create_app(dict(config, SECRET_KEY=None))
    b = create_app(dict(config, SECRET_KEY=None))
    assert a.config["SECRET_KEY"] and a.config["SECRET_KEY"] == b.config["SECRET_KEY"]


def test_rescate_de_comida_que_caduca(app, navegador, verificar):
    from datetime import timedelta

    from red_solidaria.fechas import hoy_en_quito

    donante = navegador()
    donante.registrar("pan@ejemplo.ec")
    manana = (hoy_en_quito() + timedelta(days=1)).isoformat()
    _publicar_oferta(donante, titulo="Pan de hoy", caduca=manana)
    _publicar_oferta(donante, titulo="Arroz", caduca=(hoy_en_quito() + timedelta(days=30)).isoformat())
    org = navegador()
    org.registrar("comedor@ejemplo.ec", rol="organizacion", nombre="Comedor Centro")
    verificar("comedor@ejemplo.ec")
    org.post("/necesidades/nueva", {"titulo": "Desayunos", "categoria": "alimentos", "cantidad": "50",
                                    "zona": "La Mariscal", "urgencia": "alta"})
    html = navegador().get("/").get_data(as_text=True)
    assert "Por rescatar" in html
    assert "Pan de hoy" in html and "Comedor Centro" in html
    assert "Arroz" not in html.split("Por rescatar")[1].split("</section>")[0]
    assert "https://wa.me/?text=" in html


def test_compartir_por_whatsapp(navegador):
    n = navegador()
    n.registrar("a@ejemplo.ec")
    _publicar_oferta(n, titulo="Chompas")
    html = n.get("/ofertas").get_data(as_text=True)
    assert "https://wa.me/?text=Donaci%C3%B3n%20disponible" in html
    assert "Chompas" in html


def test_api_publica_sin_correos(app, navegador, verificar):
    import json

    d = navegador()
    d.registrar("secreto@ejemplo.ec", nombre="Panadería")
    _publicar_oferta(d)
    r = navegador().get("/api/ofertas")
    assert r.headers["Access-Control-Allow-Origin"] == "*"
    datos = json.loads(r.get_data(as_text=True))
    assert datos[0]["titulo"] == "Pan del día" and datos[0]["donante"] == "Panadería"
    assert "secreto@ejemplo.ec" not in r.get_data(as_text=True)
    assert json.loads(navegador().get("/api/necesidades").get_data(as_text=True)) == []
