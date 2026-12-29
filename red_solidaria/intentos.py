"""Límite de intentos fallidos al entrar. Está en la base de datos para que lo compartan todos los workers."""

import secrets

from werkzeug.security import generate_password_hash

MAXIMO = 10
MINUTOS = 15

# Se compara contra este hash cuando el correo no existe, para tardar lo mismo que cuando sí existe.
HASH_FALSO = generate_password_hash(secrets.token_hex(16))


def bloqueado(con, correo: str) -> bool:
    fila = con.execute(
        "SELECT COUNT(*) FROM intentos_fallidos WHERE correo = ? AND creado_en > datetime('now', ?)",
        (correo[:200], f"-{MINUTOS} minutes"),
    ).fetchone()
    return fila[0] >= MAXIMO


def registrar(con, correo: str) -> None:
    con.execute("DELETE FROM intentos_fallidos WHERE creado_en <= datetime('now', ?)", (f"-{MINUTOS} minutes",))
    con.execute("INSERT INTO intentos_fallidos (correo) VALUES (?)", (correo[:200],))
    con.commit()


def olvidar(con, correo: str) -> None:
    con.execute("DELETE FROM intentos_fallidos WHERE correo = ?", (correo[:200],))
    con.commit()
