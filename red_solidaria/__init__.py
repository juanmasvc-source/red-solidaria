"""Red Solidaria: conecta los recursos que sobran con las organizaciones que los necesitan."""

import os
import secrets
import tempfile
from pathlib import Path

from flask import Flask, abort, request, session

from . import db, zonas


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(
        BASE_DE_DATOS=os.environ.get("RED_SOLIDARIA_BD") or str(Path(app.instance_path) / "red_solidaria.sqlite"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("RED_SOLIDARIA_HTTPS") == "1",
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if config:
        app.config.update(config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    if not app.config.get("SECRET_KEY"):
        # Junto a la base de datos: en Docker esa carpeta es el volumen y sobrevive al contenedor.
        carpeta = Path(app.config["BASE_DE_DATOS"]).resolve().parent
        app.config["SECRET_KEY"] = os.environ.get("RED_SOLIDARIA_CLAVE_SECRETA") or _clave_guardada(carpeta)

    db.registrar_comandos(app)
    with app.app_context():
        db.crear_tablas()

    @app.before_request
    def proteger_formularios():
        """Protección CSRF: cada formulario lleva un token de la sesión."""
        if request.method == "POST":
            token = session.get("csrf")
            if not token or request.form.get("csrf") != token:
                abort(400, "El formulario venció. Vuelve a cargar la página.")

    @app.context_processor
    def variables_de_plantilla():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return {
            "csrf": session["csrf"],
            "ZONAS": zonas.ZONAS,
            "CATEGORIAS": zonas.CATEGORIAS,
            "URGENCIAS": zonas.URGENCIAS,
            "TIPOS_ORGANIZACION": zonas.TIPOS_ORGANIZACION,
        }

    from .rutas import bp

    app.register_blueprint(bp)
    return app


def _clave_guardada(carpeta: str | Path) -> str:
    """Crea una sola vez la clave que firma las sesiones y la reutiliza en cada arranque."""
    ruta = Path(carpeta) / "clave_secreta"
    if not ruta.exists():
        # Se escribe entera en un archivo temporal (mkstemp lo crea con permisos 0600) y se publica con
        # un enlace, que falla si otro proceso llegó antes. Así todos los workers leen la misma clave.
        descriptor, temporal = tempfile.mkstemp(dir=carpeta)
        try:
            with os.fdopen(descriptor, "w") as archivo:
                archivo.write(secrets.token_hex(32))
            os.link(temporal, ruta)
        except FileExistsError:
            pass
        finally:
            os.unlink(temporal)
    return ruta.read_text().strip()
