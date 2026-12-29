"""Emparejamiento entre ofertas de donantes y necesidades de organizaciones.

Es una función pura: recibe ofertas y necesidades y devuelve sugerencias ordenadas, sin tocar la
base de datos. Así es fácil de probar y de mejorar.
"""

from dataclasses import dataclass
from datetime import date

from .fechas import hoy_en_quito
from .zonas import distancia_km

PESO_URGENCIA = {"alta": 1.0, "media": 0.6, "baja": 0.3}
DISTANCIA_MAXIMA_KM = 30.0


@dataclass(frozen=True)
class Sugerencia:
    oferta_id: int
    necesidad_id: int
    puntaje: float
    distancia_km: float
    motivos: tuple[str, ...]


def _unidad(publicacion: dict) -> str:
    return (publicacion.get("unidad") or "unidades").strip().lower()


def puntuar(oferta: dict, necesidad: dict, hoy: date | None = None) -> Sugerencia | None:
    """Devuelve una sugerencia si la oferta sirve para la necesidad, o None si no sirve."""
    hoy = hoy or hoy_en_quito()
    if oferta["categoria"] != necesidad["categoria"]:
        return None
    if oferta.get("estado", "disponible") != "disponible" or necesidad.get("estado", "abierta") != "abierta":
        return None
    caduca = oferta.get("caduca")
    if isinstance(caduca, str) and caduca:
        caduca = date.fromisoformat(caduca)
    if caduca and caduca < hoy:
        return None

    km = distancia_km(oferta["zona"], necesidad["zona"])
    p_distancia = max(0.0, 1 - km / DISTANCIA_MAXIMA_KM)
    p_urgencia = PESO_URGENCIA.get(necesidad.get("urgencia", "media"), 0.6)
    dias = (caduca - hoy).days if caduca else None
    p_caducidad = 1.0 if dias is not None and dias <= 2 else 0.5
    cantidad_necesaria = max(1, int(necesidad.get("cantidad") or 1))
    # 60 gramos no cubren 60 kg: con unidades distintas la cobertura no se sabe y vale lo intermedio.
    misma_unidad = _unidad(oferta) == _unidad(necesidad)
    p_cobertura = min(1.0, int(oferta.get("cantidad") or 1) / cantidad_necesaria) if misma_unidad else 0.5

    puntaje = 0.35 * p_distancia + 0.25 * p_urgencia + 0.2 * p_caducidad + 0.2 * p_cobertura

    motivos = []
    motivos.append("Misma zona" if km == 0 else f"A unos {km:.0f} km")
    if necesidad.get("urgencia") == "alta":
        motivos.append("Necesidad urgente")
    if dias is not None and dias <= 2:
        motivos.append("Caduca pronto: evita que se desperdicie")
    if not misma_unidad:
        motivos.append("Las unidades no coinciden: revisa la cantidad")
    elif p_cobertura >= 1:
        motivos.append("Cubre toda la cantidad pedida")
    else:
        motivos.append(f"Cubre el {p_cobertura:.0%} de lo pedido")
    return Sugerencia(oferta["id"], necesidad["id"], round(puntaje, 3), round(km, 1), tuple(motivos))


def sugerir(ofertas: list[dict], necesidades: list[dict], hoy: date | None = None, limite: int = 20) -> list[Sugerencia]:
    """Todas las parejas posibles, de la mejor a la peor."""
    sugerencias = [
        s for o in ofertas for n in necesidades if (s := puntuar(o, n, hoy)) is not None
    ]
    sugerencias.sort(key=lambda s: (-s.puntaje, s.distancia_km, s.oferta_id))
    return sugerencias[:limite]
