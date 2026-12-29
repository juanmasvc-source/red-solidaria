from pathlib import Path

from red_solidaria import _clave_guardada, create_app


def test_se_guarda_junto_a_la_base_de_datos(tmp_path, monkeypatch):
    monkeypatch.delenv("RED_SOLIDARIA_CLAVE_SECRETA", raising=False)
    app = create_app({"BASE_DE_DATOS": str(tmp_path / "x.sqlite")})
    assert (tmp_path / "clave_secreta").read_text() == app.config["SECRET_KEY"]


def test_dos_procesos_a_la_vez_usan_la_misma_clave(tmp_path, monkeypatch):
    # Los dos comprueban que no hay clave antes de que el otro la escriba.
    monkeypatch.setattr(Path, "exists", lambda ruta: False)
    primera, segunda = _clave_guardada(tmp_path), _clave_guardada(tmp_path)
    assert primera and primera == segunda
    assert [p.name for p in tmp_path.iterdir()] == ["clave_secreta"]
