import pytest


@pytest.mark.parametrize("siguiente", [
    "//sitio-malo.com", "/%09/sitio-malo.com", "/%0A/sitio-malo.com", "/%0D/sitio-malo.com",
    "/%5Csitio-malo.com", "https://sitio-malo.com", "%09//sitio-malo.com",
])
def test_no_redirige_fuera_del_sitio(navegador, siguiente):
    navegador().registrar("ana@ejemplo.ec")
    r = navegador().post(f"/entrar?siguiente={siguiente}", {"correo": "ana@ejemplo.ec", "clave": "clave-segura"})
    assert r.headers["Location"] == "/panel"


def test_vuelve_a_la_pagina_interna(navegador):
    navegador().registrar("ana@ejemplo.ec")
    r = navegador().post("/entrar?siguiente=/ofertas/nueva", {"correo": "ana@ejemplo.ec", "clave": "clave-segura"})
    assert r.headers["Location"] == "/ofertas/nueva"
