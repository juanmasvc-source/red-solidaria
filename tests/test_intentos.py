import pytest

from red_solidaria import db, intentos, rutas


@pytest.fixture(autouse=True)
def pocos_intentos(monkeypatch):
    monkeypatch.setattr(intentos, "MAXIMO", 3)


def _fallar(n, correo, veces):
    return [n.entrar(correo, "mala").status_code for _ in range(veces)]


def test_bloquea_tras_varios_fallos_y_solo_esa_cuenta(navegador):
    navegador().registrar("ana@ejemplo.ec")
    navegador().registrar("luis@ejemplo.ec")
    assert _fallar(navegador(), "ana@ejemplo.ec", 4) == [400, 400, 400, 429]
    assert navegador().entrar("ana@ejemplo.ec").status_code == 429
    assert navegador().entrar("luis@ejemplo.ec").status_code == 302


def test_el_bloqueo_vence(app, navegador):
    navegador().registrar("ana@ejemplo.ec")
    _fallar(navegador(), "ana@ejemplo.ec", 3)
    with app.app_context():
        con = db.conectar()
        con.execute("UPDATE intentos_fallidos SET creado_en = datetime('now', '-16 minutes')")
        con.commit()
    assert navegador().entrar("ana@ejemplo.ec").status_code == 302


def test_entrar_bien_reinicia_la_cuenta(navegador):
    navegador().registrar("ana@ejemplo.ec")
    for _ in range(2):
        assert _fallar(navegador(), "ana@ejemplo.ec", 2) == [400, 400]
        assert navegador().entrar("ana@ejemplo.ec").status_code == 302


def test_no_delata_si_el_correo_existe(navegador, monkeypatch):
    comparaciones = []
    original = rutas.check_password_hash
    monkeypatch.setattr(rutas, "check_password_hash", lambda *a: comparaciones.append(a) or original(*a))
    assert _fallar(navegador(), "nadie@ejemplo.ec", 4) == [400, 400, 400, 429]
    assert len(comparaciones) == 3
