"""Datos de ejemplo inventados, para probar la aplicación en local."""

from datetime import timedelta

from . import db
from .fechas import hoy_en_quito

CLAVE_DEMO = "demo12345"


def cargar() -> None:
    con = db.conectar()
    if con.execute("SELECT 1 FROM usuarios WHERE correo = 'panaderia@demo.test'").fetchone():
        return
    panaderia = db.crear_usuario("panaderia@demo.test", CLAVE_DEMO, "Panadería La Esquina (demo)", "donante", "La Mariscal")
    empresa = db.crear_usuario("empresa@demo.test", CLAVE_DEMO, "Textiles del Norte (demo)", "donante", "La Delicia")
    comedor = db.crear_usuario("comedor@demo.test", CLAVE_DEMO, "Comedor Comunitario San Roque (demo)", "organizacion",
                               "Manuela Sáenz (Centro)", "comedor", verificada=True)
    albergue = db.crear_usuario("albergue@demo.test", CLAVE_DEMO, "Albergue Esperanza (demo)", "organizacion",
                                "Eugenio Espejo (Norte)", "albergue", verificada=True)
    db.crear_usuario("fundacion@demo.test", CLAVE_DEMO, "Fundación Nueva (demo, sin verificar)", "organizacion",
                     "Quitumbe", "fundacion")
    db.crear_usuario("admin@demo.test", CLAVE_DEMO, "Administración (demo)", "admin", "La Mariscal", verificada=True)
    manana = (hoy_en_quito() + timedelta(days=1)).isoformat()
    con.executemany(
        "INSERT INTO ofertas (donante_id, titulo, descripcion, categoria, cantidad, unidad, zona, caduca) VALUES (?,?,?,?,?,?,?,?)",
        [
            (panaderia, "Pan del día", "Pan que no se vendió hoy, en buen estado.", "alimentos", 40, "panes", "La Mariscal", manana),
            (empresa, "Chompas de invierno", "Chompas nuevas de tallas S a L.", "ropa", 25, "prendas", "La Delicia", None),
            (empresa, "Cobijas", "Cobijas de polar.", "vivienda", 30, "cobijas", "La Delicia", None),
        ],
    )
    con.executemany(
        "INSERT INTO necesidades (organizacion_id, titulo, descripcion, categoria, cantidad, unidad, zona, urgencia) VALUES (?,?,?,?,?,?,?,?)",
        [
            (comedor, "Pan para el desayuno", "Servimos desayuno a 60 personas cada día.", "alimentos", 60, "panes", "Manuela Sáenz (Centro)", "alta"),
            (albergue, "Cobijas para las noches frías", "", "vivienda", 20, "cobijas", "Eugenio Espejo (Norte)", "alta"),
            (albergue, "Ropa abrigada", "", "ropa", 30, "prendas", "Eugenio Espejo (Norte)", "media"),
        ],
    )
    con.commit()
