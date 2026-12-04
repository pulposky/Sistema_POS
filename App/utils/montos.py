"""Lectura de montos en pesos."""

import math
import re


def leer_monto(texto) -> float | None:
    """Monto en pesos: el punto o la coma separan miles ("100.000", "100,000" y "100000" son cien mil);
    otro uso de la coma o el punto es decimal ("1,5"). None si no es un número."""
    texto = str(texto or "").strip()
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", texto):
        texto = re.sub(r"[.,]", "", texto)
    try:
        n = float(texto.replace(",", "."))
    except ValueError:
        return None
    return n if math.isfinite(n) else None


def leer_cantidad(texto) -> float | None:
    """Cantidad o stock ("2.5" y "2,5" valen). None si no es un número o si es ambigua:
    "2.500" puede ser 2500 unidades o 2,5 kilos, y adivinar dañaría el inventario."""
    texto = str(texto or "").strip()
    if re.fullmatch(r"-?\d{1,3}([.,]\d{3})+", texto):
        return None
    try:
        n = float(texto.replace(",", "."))
    except ValueError:
        return None
    return n if math.isfinite(n) else None
