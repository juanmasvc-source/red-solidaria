"""Páginas de la aplicación."""

from datetime import date, timedelta
from functools import wraps

from urllib.parse import quote

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from . import db, intentos
from .emparejar import sugerir
from .fechas import hoy_en_quito
from .zonas import CATEGORIAS, TIPOS_ORGANIZACION, URGENCIAS, ZONAS

bp = Blueprint("red", __name__)


@bp.before_app_request
def cargar_usuario():
    uid = session.get("uid")
    g.usuario = db.conectar().execute("SELECT * FROM usuarios WHERE id = ?", (uid,)).fetchone() if uid else None


def requiere(*roles, verificada=False):
    def decorador(vista):
        @wraps(vista)
        def envuelta(*args, **kwargs):
            if g.usuario is None:
                flash("Primero entra con tu cuenta.")
                return redirect(url_for("red.entrar", siguiente=request.path))
            if roles and g.usuario["rol"] not in roles:
                abort(403)
            if verificada and not g.usuario["verificada"]:
                flash("Tu organización todavía no está verificada. La administración la revisará pronto.")
                return redirect(url_for("red.panel"))
            return vista(*args, **kwargs)

        return envuelta

    return decorador


def _texto(campo: str, maximo: int = 200, requerido: bool = True) -> str:
    valor = (request.form.get(campo) or "").strip()
    if requerido and not valor:
        raise ValueError(f"Falta el campo «{campo}».")
    if len(valor) > maximo:
        raise ValueError(f"El campo «{campo}» es demasiado largo (máximo {maximo} caracteres).")
    return valor


def _opcion(campo: str, opciones) -> str:
    valor = request.form.get(campo, "")
    if valor not in opciones:
        raise ValueError(f"Elige una opción válida en «{campo}».")
    return valor


def _cantidad() -> int:
    try:
        valor = int(request.form.get("cantidad", ""))
    except ValueError:
        raise ValueError("La cantidad debe ser un número entero.") from None
    if not 1 <= valor <= 100000:
        raise ValueError("La cantidad debe estar entre 1 y 100000.")
    return valor


def _caduca() -> str | None:
    valor = (request.form.get("caduca") or "").strip()
    if not valor:
        return None
    try:
        fecha = date.fromisoformat(valor)
    except ValueError:
        raise ValueError("La fecha de caducidad no es válida.") from None
    if fecha < hoy_en_quito():
        raise ValueError("La fecha de caducidad ya pasó.")
    return fecha.isoformat()


@bp.app_template_global()
def enlace_whatsapp(texto: str, ruta: str) -> str:
    """Enlace para compartir por WhatsApp sin cuenta ni API: abre WhatsApp con el mensaje listo."""
    return "https://wa.me/?text=" + quote(f"{texto} {request.url_root.rstrip('/')}{ruta}")


def _por_rescatar(con):
    """Alimentos que caducan hoy o mañana, con la necesidad abierta que mejor les sirve."""
    hoy = hoy_en_quito()
    ofertas = [dict(f) for f in con.execute(
        "SELECT o.*, u.nombre AS donante FROM ofertas o JOIN usuarios u ON u.id = o.donante_id "
        "WHERE o.estado = 'disponible' AND o.caduca IS NOT NULL AND o.caduca BETWEEN ? AND ? "
        "ORDER BY o.caduca",
        (hoy.isoformat(), (hoy + timedelta(days=1)).isoformat()),
    )]
    abiertas = [dict(f) for f in con.execute(
        "SELECT n.*, u.nombre AS organizacion FROM necesidades n JOIN usuarios u ON u.id = n.organizacion_id "
        "WHERE n.estado = 'abierta' AND u.verificada = 1"
    )]
    resultado = []
    for oferta in ofertas:
        mejores = sugerir([oferta], abiertas, limite=1)
        destino = next((n for n in abiertas if mejores and n["id"] == mejores[0].necesidad_id), None)
        resultado.append({"oferta": oferta, "necesidad": destino, "sugerencia": mejores[0] if mejores else None})
    return resultado


def _impacto(con) -> list[dict]:
    """Entregas por categoría. Las cantidades van por unidad: sumar kg con panes no significa nada."""
    categorias = {}
    for f in con.execute(
        "SELECT categoria, LOWER(unidad) AS unidad, COUNT(*) AS entregas, SUM(cantidad) AS cantidad FROM ofertas "
        "WHERE estado = 'entregada' GROUP BY categoria, LOWER(unidad) ORDER BY SUM(cantidad) DESC"
    ):
        fila = categorias.setdefault(f["categoria"], {"categoria": f["categoria"], "entregas": 0, "cantidades": []})
        fila["entregas"] += f["entregas"]
        fila["cantidades"].append(f"{f['cantidad']} {f['unidad']}")
    return sorted(categorias.values(), key=lambda fila: -fila["entregas"])


# ---------- Páginas públicas ----------

@bp.get("/")
def inicio():
    con = db.conectar()
    impacto = _impacto(con)
    totales = con.execute(
        "SELECT (SELECT COUNT(*) FROM ofertas WHERE estado = 'disponible') AS disponibles,"
        " (SELECT COUNT(*) FROM necesidades WHERE estado = 'abierta') AS abiertas,"
        " (SELECT COUNT(*) FROM ofertas WHERE estado = 'entregada') AS entregadas,"
        " (SELECT COUNT(*) FROM usuarios WHERE rol = 'organizacion' AND verificada = 1) AS organizaciones"
    ).fetchone()
    return render_template("inicio.html", impacto=impacto, totales=totales, rescatar=_por_rescatar(con))


@bp.get("/ofertas")
def ofertas():
    filtros = ["o.estado = 'disponible'", "(o.caduca IS NULL OR o.caduca >= ?)"]
    valores = [hoy_en_quito().isoformat()]
    if request.args.get("categoria") in CATEGORIAS:
        filtros.append("o.categoria = ?")
        valores.append(request.args["categoria"])
    if request.args.get("zona") in ZONAS:
        filtros.append("o.zona = ?")
        valores.append(request.args["zona"])
    filas = db.conectar().execute(
        "SELECT o.*, u.nombre AS donante FROM ofertas o JOIN usuarios u ON u.id = o.donante_id "
        f"WHERE {' AND '.join(filtros)} ORDER BY o.caduca IS NULL, o.caduca, o.creada_en DESC",
        valores,
    ).fetchall()
    return render_template("ofertas.html", ofertas=filas)


@bp.get("/necesidades")
def necesidades():
    filtros, valores = ["n.estado = 'abierta'", "u.verificada = 1"], []
    if request.args.get("categoria") in CATEGORIAS:
        filtros.append("n.categoria = ?")
        valores.append(request.args["categoria"])
    if request.args.get("zona") in ZONAS:
        filtros.append("n.zona = ?")
        valores.append(request.args["zona"])
    filas = db.conectar().execute(
        "SELECT n.*, u.nombre AS organizacion, u.tipo_organizacion FROM necesidades n "
        f"JOIN usuarios u ON u.id = n.organizacion_id WHERE {' AND '.join(filtros)} "
        "ORDER BY CASE n.urgencia WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, n.creada_en DESC",
        valores,
    ).fetchall()
    return render_template("necesidades.html", necesidades=filas)


# ---------- API pública (sin correos ni datos de contacto) ----------

CAMPOS_PUBLICOS_OFERTA = ("id", "titulo", "descripcion", "categoria", "cantidad", "unidad", "zona", "caduca", "creada_en")
CAMPOS_PUBLICOS_NECESIDAD = ("id", "titulo", "descripcion", "categoria", "cantidad", "unidad", "zona", "urgencia", "creada_en")


def _json_publico(filas, campos, extra):
    respuesta = jsonify([{**{c: f[c] for c in campos}, **{k: f[k] for k in extra}} for f in filas])
    respuesta.headers["Access-Control-Allow-Origin"] = "*"
    return respuesta


@bp.get("/api/ofertas")
def api_ofertas():
    """Donaciones disponibles, para que otras apps, bots o mapas las muestren."""
    filas = db.conectar().execute(
        "SELECT o.*, u.nombre AS donante FROM ofertas o JOIN usuarios u ON u.id = o.donante_id "
        "WHERE o.estado = 'disponible' AND (o.caduca IS NULL OR o.caduca >= ?) ORDER BY o.creada_en DESC",
        (hoy_en_quito().isoformat(),),
    ).fetchall()
    return _json_publico(filas, CAMPOS_PUBLICOS_OFERTA, ("donante",))


@bp.get("/api/necesidades")
def api_necesidades():
    filas = db.conectar().execute(
        "SELECT n.*, u.nombre AS organizacion FROM necesidades n JOIN usuarios u ON u.id = n.organizacion_id "
        "WHERE n.estado = 'abierta' AND u.verificada = 1 ORDER BY n.creada_en DESC"
    ).fetchall()
    return _json_publico(filas, CAMPOS_PUBLICOS_NECESIDAD, ("organizacion",))


@bp.get("/privacidad")
def privacidad():
    return render_template("privacidad.html")


# ---------- Cuentas ----------

@bp.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "POST":
        try:
            rol = _opcion("rol", ("donante", "organizacion"))
            nombre = _texto("nombre", 120)
            correo = _texto("correo", 200).lower()
            if "@" not in correo or "." not in correo.split("@")[-1]:
                raise ValueError("El correo no es válido.")
            clave = request.form.get("clave", "")
            if len(clave) < 8:
                raise ValueError("La contraseña debe tener al menos 8 caracteres.")
            zona = _opcion("zona", ZONAS)
            tipo = _opcion("tipo_organizacion", TIPOS_ORGANIZACION) if rol == "organizacion" else None
            if request.form.get("acepto") != "si":
                raise ValueError("Debes aceptar la política de privacidad para crear la cuenta.")
            if db.conectar().execute("SELECT 1 FROM usuarios WHERE correo = ?", (correo,)).fetchone():
                raise ValueError("Ya existe una cuenta con ese correo.")
        except ValueError as error:
            flash(str(error))
            return render_template("registro.html", datos=request.form), 400
        uid = db.crear_usuario(correo, clave, nombre, rol, zona, tipo)
        session.clear()
        session["uid"] = uid
        if rol == "organizacion":
            flash("Cuenta creada. La administración verificará tu organización antes de que puedas publicar necesidades.")
        else:
            flash("Cuenta creada. Ya puedes publicar lo que quieres donar.")
        return redirect(url_for("red.panel"))
    return render_template("registro.html", datos={})


def _es_ruta_interna(ruta: str) -> bool:
    """Los navegadores y urlsplit ignoran tabuladores y saltos: «/<tab>/sitio.com» acaba siendo «//sitio.com»."""
    return ruta.startswith("/") and not ruta.startswith(("//", "/\\")) and ruta.isprintable()


@bp.route("/entrar", methods=["GET", "POST"])
def entrar():
    if request.method == "POST":
        correo = (request.form.get("correo") or "").strip().lower()
        con = db.conectar()
        if intentos.bloqueado(con, correo):
            flash(f"Demasiados intentos fallidos. Espera {intentos.MINUTOS} minutos y vuelve a probar.")
            return render_template("entrar.html"), 429
        usuario = con.execute("SELECT * FROM usuarios WHERE correo = ?", (correo,)).fetchone()
        clave_hash = usuario["clave_hash"] if usuario else intentos.HASH_FALSO
        if not check_password_hash(clave_hash, request.form.get("clave", "")) or usuario is None:
            intentos.registrar(con, correo)
            flash("Correo o contraseña incorrectos.")
            return render_template("entrar.html"), 400
        intentos.olvidar(con, correo)
        session.clear()
        session["uid"] = usuario["id"]
        siguiente = request.args.get("siguiente", "")
        return redirect(siguiente if _es_ruta_interna(siguiente) else url_for("red.panel"))
    return render_template("entrar.html")


@bp.post("/salir")
def salir():
    session.clear()
    return redirect(url_for("red.inicio"))


@bp.post("/cuenta/eliminar")
@requiere()
def eliminar_cuenta():
    """Derecho de eliminación (LOPDP, Art. 15): borra la cuenta y lo que publicó."""
    con = db.conectar()
    uid = g.usuario["id"]
    # Lo que esta cuenta tenía reservado vuelve a estar disponible para otras organizaciones.
    con.execute("UPDATE ofertas SET estado = 'disponible', reservada_por = NULL, necesidad_id = NULL "
                "WHERE reservada_por = ? AND estado = 'reservada'", (uid,))
    db.conservar_entregas(uid)
    con.execute("DELETE FROM usuarios WHERE id = ?", (uid,))
    con.commit()
    session.clear()
    flash("Tu cuenta y tus publicaciones se eliminaron.")
    return redirect(url_for("red.inicio"))


@bp.get("/cuenta/mis-datos")
@requiere()
def mis_datos():
    """Derecho de acceso y portabilidad (LOPDP, Arts. 13 y 17): tus datos en JSON."""
    con = db.conectar()
    uid = g.usuario["id"]
    usuario = {k: g.usuario[k] for k in g.usuario.keys() if k != "clave_hash"}
    datos = {
        "cuenta": usuario,
        "ofertas": [dict(f) for f in con.execute("SELECT * FROM ofertas WHERE donante_id = ?", (uid,))],
        "necesidades": [dict(f) for f in con.execute("SELECT * FROM necesidades WHERE organizacion_id = ?", (uid,))],
    }
    return datos, 200, {"Content-Disposition": "attachment; filename=mis-datos-red-solidaria.json"}


# ---------- Panel ----------

@bp.get("/panel")
@requiere()
def panel():
    con = db.conectar()
    uid = g.usuario["id"]
    mis_ofertas = con.execute(
        "SELECT o.*, u.nombre AS org_nombre, u.correo AS org_correo FROM ofertas o "
        "LEFT JOIN usuarios u ON u.id = o.reservada_por WHERE o.donante_id = ? ORDER BY o.creada_en DESC",
        (uid,),
    ).fetchall()
    mis_necesidades = con.execute(
        "SELECT * FROM necesidades WHERE organizacion_id = ? ORDER BY creada_en DESC", (uid,)
    ).fetchall()
    reservas = con.execute(
        "SELECT o.*, u.nombre AS donante, u.correo AS donante_correo FROM ofertas o "
        "JOIN usuarios u ON u.id = o.donante_id WHERE o.reservada_por = ? ORDER BY o.estado, o.creada_en DESC",
        (uid,),
    ).fetchall()
    avisos = con.execute("SELECT texto FROM avisos WHERE usuario_id = ? ORDER BY id DESC", (uid,)).fetchall()
    return render_template(
        "panel.html", mis_ofertas=mis_ofertas, mis_necesidades=mis_necesidades, reservas=reservas, avisos=avisos
    )


@bp.post("/avisos/borrar")
@requiere()
def avisos_borrar():
    con = db.conectar()
    con.execute("DELETE FROM avisos WHERE usuario_id = ?", (g.usuario["id"],))
    con.commit()
    return redirect(url_for("red.panel"))


# ---------- Ofertas (donantes) ----------

@bp.route("/ofertas/nueva", methods=["GET", "POST"])
@requiere("donante", "organizacion", "admin")
def oferta_nueva():
    if request.method == "POST":
        try:
            datos = (
                g.usuario["id"], _texto("titulo", 120), _texto("descripcion", 1000, requerido=False),
                _opcion("categoria", CATEGORIAS), _cantidad(), _texto("unidad", 30, requerido=False) or "unidades",
                _opcion("zona", ZONAS), _caduca(),
            )
        except ValueError as error:
            flash(str(error))
            return render_template("oferta_nueva.html", datos=request.form), 400
        con = db.conectar()
        con.execute(
            "INSERT INTO ofertas (donante_id, titulo, descripcion, categoria, cantidad, unidad, zona, caduca)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            datos,
        )
        con.commit()
        flash("Oferta publicada. Te avisaremos en tu panel cuando una organización la reserve.")
        return redirect(url_for("red.panel"))
    return render_template("oferta_nueva.html", datos={"zona": g.usuario["zona"]})


def _oferta_propia(oferta_id: int):
    oferta = db.conectar().execute("SELECT * FROM ofertas WHERE id = ?", (oferta_id,)).fetchone()
    if oferta is None:
        abort(404)
    if oferta["donante_id"] != g.usuario["id"]:
        abort(403)
    return oferta


def _descontar_de_la_necesidad(con, oferta_id: int) -> None:
    """Resta lo entregado de la necesidad para la que se reservó, o la cierra si ya quedó cubierta."""
    fila = con.execute(
        "SELECT n.id, n.cantidad AS pedida, n.unidad AS unidad_pedida, o.cantidad AS entregada, o.unidad "
        "FROM ofertas o JOIN necesidades n ON n.id = o.necesidad_id WHERE o.id = ? AND n.estado = 'abierta'",
        (oferta_id,),
    ).fetchone()
    # Con unidades distintas (cajas y kg) no se puede restar: la organización la cierra a mano.
    if fila is None or fila["unidad"].lower() != fila["unidad_pedida"].lower():
        return
    if fila["entregada"] >= fila["pedida"]:
        con.execute("UPDATE necesidades SET estado = 'cubierta' WHERE id = ?", (fila["id"],))
    else:
        con.execute("UPDATE necesidades SET cantidad = cantidad - ? WHERE id = ?", (fila["entregada"], fila["id"]))


@bp.post("/ofertas/<int:oferta_id>/entregada")
@requiere()
def oferta_entregada(oferta_id):
    _oferta_propia(oferta_id)
    con = db.conectar()
    # El "estado = 'reservada'" evita que un doble clic descuente dos veces de la necesidad.
    cur = con.execute(
        "UPDATE ofertas SET estado = 'entregada', entregada_en = datetime('now') WHERE id = ? AND estado = 'reservada'",
        (oferta_id,),
    )
    if cur.rowcount == 0:
        flash("Solo puedes marcar como entregada una oferta reservada.")
        return redirect(url_for("red.panel"))
    _descontar_de_la_necesidad(con, oferta_id)
    con.commit()
    flash("¡Gracias! La entrega quedó registrada.")
    return redirect(url_for("red.panel"))


@bp.post("/ofertas/<int:oferta_id>/eliminar")
@requiere()
def oferta_eliminar(oferta_id):
    _oferta_propia(oferta_id)
    con = db.conectar()
    cur = con.execute("DELETE FROM ofertas WHERE id = ? AND estado != 'entregada'", (oferta_id,))
    con.commit()
    flash("Oferta eliminada." if cur.rowcount else "Una donación entregada no se puede eliminar.")
    return redirect(url_for("red.panel"))


# ---------- Necesidades y reservas (organizaciones) ----------

@bp.route("/necesidades/nueva", methods=["GET", "POST"])
@requiere("organizacion", verificada=True)
def necesidad_nueva():
    if request.method == "POST":
        try:
            datos = (
                g.usuario["id"], _texto("titulo", 120), _texto("descripcion", 1000, requerido=False),
                _opcion("categoria", CATEGORIAS), _cantidad(), _texto("unidad", 30, requerido=False) or "unidades",
                _opcion("zona", ZONAS), _opcion("urgencia", URGENCIAS),
            )
        except ValueError as error:
            flash(str(error))
            return render_template("necesidad_nueva.html", datos=request.form), 400
        con = db.conectar()
        con.execute(
            "INSERT INTO necesidades (organizacion_id, titulo, descripcion, categoria, cantidad, unidad, zona, urgencia)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            datos,
        )
        con.commit()
        flash("Necesidad publicada. Mira las sugerencias de donaciones que le sirven.")
        return redirect(url_for("red.sugerencias"))
    return render_template("necesidad_nueva.html", datos={"zona": g.usuario["zona"], "urgencia": "media"})


@bp.post("/necesidades/<int:necesidad_id>/cubierta")
@requiere("organizacion", verificada=True)
def necesidad_cubierta(necesidad_id):
    con = db.conectar()
    cur = con.execute(
        "UPDATE necesidades SET estado = 'cubierta' WHERE id = ? AND organizacion_id = ?",
        (necesidad_id, g.usuario["id"]),
    )
    if cur.rowcount == 0:
        abort(404)
    con.commit()
    flash("Necesidad marcada como cubierta.")
    return redirect(url_for("red.panel"))


@bp.get("/sugerencias")
@requiere("organizacion", verificada=True)
def sugerencias():
    con = db.conectar()
    mis = [dict(f) for f in con.execute(
        "SELECT * FROM necesidades WHERE organizacion_id = ? AND estado = 'abierta'", (g.usuario["id"],)
    )]
    disponibles = [dict(f) for f in con.execute(
        "SELECT o.*, u.nombre AS donante FROM ofertas o JOIN usuarios u ON u.id = o.donante_id "
        "WHERE o.estado = 'disponible' AND o.donante_id != ?", (g.usuario["id"],)
    )]
    por_id_oferta = {o["id"]: o for o in disponibles}
    por_id_necesidad = {n["id"]: n for n in mis}
    lista = [
        (s, por_id_oferta[s.oferta_id], por_id_necesidad[s.necesidad_id])
        for s in sugerir(disponibles, mis)
    ]
    return render_template("sugerencias.html", sugerencias=lista, necesidades=mis)


# Evita que una sola organización acapare las donaciones (y los correos de quienes donan).
MAX_RESERVAS_ACTIVAS = 5


@bp.post("/ofertas/<int:oferta_id>/reservar")
@requiere("organizacion", verificada=True)
def reservar(oferta_id):
    con = db.conectar()
    necesidad_id = request.form.get("necesidad_id", type=int)
    if necesidad_id is not None and not con.execute(
        "SELECT 1 FROM necesidades WHERE id = ? AND organizacion_id = ?", (necesidad_id, g.usuario["id"])
    ).fetchone():
        abort(400)
    # El UPDATE con "estado = 'disponible'" evita que dos organizaciones reserven lo mismo. El límite va
    # en la misma consulta para que no se pueda superar con varias peticiones a la vez.
    activas = "SELECT COUNT(*) FROM ofertas WHERE reservada_por = ? AND estado = 'reservada'"
    cur = con.execute(
        "UPDATE ofertas SET estado = 'reservada', reservada_por = ?, necesidad_id = ? "
        f"WHERE id = ? AND estado = 'disponible' AND donante_id != ? AND ({activas}) < ?",
        (g.usuario["id"], necesidad_id, oferta_id, g.usuario["id"], g.usuario["id"], MAX_RESERVAS_ACTIVAS),
    )
    con.commit()
    if cur.rowcount:
        flash("Reservada. En tu panel ves el correo del donante para coordinar la entrega.")
    elif con.execute(activas, (g.usuario["id"],)).fetchone()[0] >= MAX_RESERVAS_ACTIVAS:
        flash(f"Ya tienes {MAX_RESERVAS_ACTIVAS} reservas por recoger. Recoge o libera alguna antes de reservar otra.")
    else:
        flash("Esa oferta ya no está disponible.")
    return redirect(url_for("red.panel"))


@bp.post("/ofertas/<int:oferta_id>/liberar")
@requiere()
def liberar(oferta_id):
    """La organización que reservó, o el donante, deja la oferta disponible otra vez."""
    con = db.conectar()
    cur = con.execute(
        "UPDATE ofertas SET estado = 'disponible', reservada_por = NULL, necesidad_id = NULL "
        "WHERE id = ? AND estado = 'reservada' AND (reservada_por = ? OR donante_id = ?)",
        (oferta_id, g.usuario["id"], g.usuario["id"]),
    )
    con.commit()
    flash("La oferta volvió a estar disponible." if cur.rowcount else "No se pudo liberar esa oferta.")
    return redirect(url_for("red.panel"))


# ---------- Administración ----------

@bp.get("/admin")
@requiere("admin")
def admin():
    pendientes = db.conectar().execute(
        "SELECT * FROM usuarios WHERE rol = 'organizacion' AND verificada = 0 ORDER BY creado_en"
    ).fetchall()
    verificadas = db.conectar().execute(
        "SELECT * FROM usuarios WHERE rol = 'organizacion' AND verificada = 1 ORDER BY nombre"
    ).fetchall()
    return render_template("admin.html", pendientes=pendientes, verificadas=verificadas)


@bp.post("/admin/organizaciones/<int:uid>/verificar")
@requiere("admin")
def verificar(uid):
    con = db.conectar()
    con.execute("UPDATE usuarios SET verificada = 1 WHERE id = ? AND rol = 'organizacion'", (uid,))
    con.commit()
    flash("Organización verificada.")
    return redirect(url_for("red.admin"))


@bp.post("/admin/organizaciones/<int:uid>/revocar")
@requiere("admin")
def revocar(uid):
    """Quita la verificación: sus necesidades dejan de verse y lo que tenía reservado queda libre."""
    con = db.conectar()
    cur = con.execute("UPDATE usuarios SET verificada = 0 WHERE id = ? AND rol = 'organizacion' AND verificada = 1", (uid,))
    if cur.rowcount == 0:
        abort(404)
    con.execute("UPDATE ofertas SET estado = 'disponible', reservada_por = NULL, necesidad_id = NULL "
                "WHERE reservada_por = ? AND estado = 'reservada'", (uid,))
    con.commit()
    flash("Verificación retirada.")
    return redirect(url_for("red.admin"))


@bp.post("/admin/ofertas/<int:oferta_id>/eliminar")
@requiere("admin")
def admin_oferta_eliminar(oferta_id):
    con = db.conectar()
    # Las entregadas se conservan: son el historial de impacto.
    if con.execute("DELETE FROM ofertas WHERE id = ? AND estado != 'entregada'", (oferta_id,)).rowcount == 0:
        abort(404)
    con.commit()
    flash("Donación eliminada.")
    return redirect(url_for("red.ofertas"))


@bp.post("/admin/necesidades/<int:necesidad_id>/eliminar")
@requiere("admin")
def admin_necesidad_eliminar(necesidad_id):
    con = db.conectar()
    if con.execute("DELETE FROM necesidades WHERE id = ?", (necesidad_id,)).rowcount == 0:
        abort(404)
    con.commit()
    flash("Necesidad eliminada.")
    return redirect(url_for("red.necesidades"))


@bp.post("/admin/organizaciones/<int:uid>/rechazar")
@requiere("admin")
def rechazar(uid):
    con = db.conectar()
    pendiente = "id = ? AND rol = 'organizacion' AND verificada = 0"
    if con.execute(f"SELECT 1 FROM usuarios WHERE {pendiente}", (uid,)).fetchone():
        db.conservar_entregas(uid)
    con.execute(f"DELETE FROM usuarios WHERE {pendiente}", (uid,))
    con.commit()
    flash("Solicitud rechazada y eliminada.")
    return redirect(url_for("red.admin"))
