from datetime import date

from red_solidaria import db
from red_solidaria.emparejar import puntuar

HOY = date(2026, 12, 27)


def _puntuar(unidad_oferta, unidad_necesidad):
    comun = {"id": 1, "categoria": "alimentos", "cantidad": 60, "zona": "La Mariscal"}
    return puntuar({**comun, "unidad": unidad_oferta}, {**comun, "unidad": unidad_necesidad, "urgencia": "alta"}, HOY)


def test_unidades_distintas_no_prometen_cobertura():
    s = _puntuar("gramos", "kg")
    assert not any("Cubre" in m for m in s.motivos)
    assert "Las unidades no coinciden: revisa la cantidad" in s.motivos
    assert s.puntaje < _puntuar("kg", "kg").puntaje


def test_las_mayusculas_no_importan():
    assert "Cubre toda la cantidad pedida" in _puntuar("Kg", "kg ").motivos


def test_el_impacto_no_mezcla_unidades(app, navegador):
    n = navegador()
    n.registrar("d@ejemplo.ec")
    for cantidad, unidad in (("5", "kg"), ("2", "Kg"), ("300", "panes")):
        n.post("/ofertas/nueva", {"titulo": "Comida", "categoria": "alimentos", "cantidad": cantidad,
                                  "unidad": unidad, "zona": "La Mariscal"})
    with app.app_context():
        con = db.conectar()
        con.execute("UPDATE ofertas SET estado = 'entregada'")
        con.commit()
    assert "<td>3</td><td>300 panes, 7 kg</td>" in n.get("/").get_data(as_text=True)
