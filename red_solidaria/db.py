"""Base de datos SQLite. No necesita servidor ni cuenta: es un archivo."""

import sqlite3

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correo TEXT UNIQUE NOT NULL,
    clave_hash TEXT NOT NULL,
    nombre TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('donante', 'organizacion', 'admin')),
    tipo_organizacion TEXT,
    zona TEXT NOT NULL,
    verificada INTEGER NOT NULL DEFAULT 0,
    acepto_privacidad_en TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS intentos_fallidos (
    correo TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ofertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    donante_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo TEXT NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    unidad TEXT NOT NULL DEFAULT 'unidades',
    zona TEXT NOT NULL,
    caduca TEXT,
    estado TEXT NOT NULL DEFAULT 'disponible' CHECK (estado IN ('disponible', 'reservada', 'entregada')),
    reservada_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    necesidad_id INTEGER REFERENCES necesidades(id) ON DELETE SET NULL,
    creada_en TEXT NOT NULL DEFAULT (datetime('now')),
    entregada_en TEXT
);

CREATE TABLE IF NOT EXISTS necesidades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organizacion_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo TEXT NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    unidad TEXT NOT NULL DEFAULT 'unidades',
    zona TEXT NOT NULL,
    urgencia TEXT NOT NULL DEFAULT 'media' CHECK (urgencia IN ('alta', 'media', 'baja')),
    estado TEXT NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta', 'cubierta')),
    creada_en TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS avisos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    texto TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Es un disparador y no código en cada ruta porque también debe actuar cuando la oferta se borra en
-- cascada, al eliminar una cuenta o rechazar a una organización.
CREATE TRIGGER IF NOT EXISTS avisar_reserva_perdida BEFORE DELETE ON ofertas
WHEN OLD.estado = 'reservada' AND OLD.reservada_por IS NOT NULL
BEGIN
    INSERT INTO avisos (usuario_id, texto)
    VALUES (OLD.reservada_por, 'La donación «' || OLD.titulo || '» que reservaste se eliminó. Ya no cuentes con ella.');
END;
"""


def conectar() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["BASE_DE_DATOS"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def cerrar(_error=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def crear_tablas() -> None:
    conectar().executescript(ESQUEMA)


def crear_usuario(correo, clave, nombre, rol, zona, tipo_organizacion=None, verificada=False) -> int:
    db = conectar()
    cur = db.execute(
        "INSERT INTO usuarios (correo, clave_hash, nombre, rol, tipo_organizacion, zona, verificada,"
        " acepto_privacidad_en) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        (correo.strip().lower(), generate_password_hash(clave), nombre.strip(), rol, tipo_organizacion,
         zona, int(verificada)),
    )
    db.commit()
    return cur.lastrowid


def conservar_entregas(uid: int) -> None:
    """Antes de borrar una cuenta, pasa sus entregas a una cuenta anónima para no perder el impacto.

    Se borra el texto que escribió la persona: solo quedan categoría, cantidad, unidad, zona y fechas.
    """
    db = conectar()
    if not db.execute("SELECT 1 FROM ofertas WHERE donante_id = ? AND estado = 'entregada'", (uid,)).fetchone():
        return
    # El correo no tiene un dominio válido y «!» no es un hash: nadie puede registrarla ni entrar con ella.
    db.execute(
        "INSERT OR IGNORE INTO usuarios (correo, clave_hash, nombre, rol, zona, acepto_privacidad_en)"
        " VALUES ('cuenta-eliminada@invalid', '!', 'Cuenta eliminada', 'donante', 'La Mariscal', datetime('now'))"
    )
    db.execute(
        "UPDATE ofertas SET titulo = 'Donación entregada', descripcion = '',"
        " donante_id = (SELECT id FROM usuarios WHERE correo = 'cuenta-eliminada@invalid')"
        " WHERE donante_id = ? AND estado = 'entregada'",
        (uid,),
    )


def registrar_comandos(app) -> None:
    app.teardown_appcontext(cerrar)

    @app.cli.command("crear-tablas")
    def comando_crear_tablas():
        """Crea las tablas de la base de datos."""
        crear_tablas()
        click.echo("Tablas creadas.")

    @app.cli.command("crear-admin")
    @click.option("--correo", prompt=True)
    @click.option("--nombre", prompt=True, default="Administración")
    @click.password_option("--clave")
    def comando_crear_admin(correo, nombre, clave):
        """Crea la cuenta que verifica a las organizaciones."""
        crear_tablas()
        crear_usuario(correo, clave, nombre, "admin", "La Mariscal", verificada=True)
        click.echo(f"Administrador {correo} creado.")

    @app.cli.command("datos-demo")
    def comando_datos_demo():
        """Carga datos de ejemplo (inventados) para probar la aplicación."""
        from .demo import cargar

        crear_tablas()
        cargar()
        click.echo("Datos de ejemplo cargados. Usuarios con clave 'demo12345'.")
