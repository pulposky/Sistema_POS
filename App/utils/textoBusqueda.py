"""Texto de búsqueda de productos: normalizar (sin tildes ni mayúsculas) y ordenar resultados."""

import unicodedata

MAXIMO = 50


def normalizar(texto: str) -> str:
    """Sin tildes, en minúsculas y con los espacios colapsados."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c))
    return " ".join(sin_tildes.casefold().split())


def ordenar(productos: list[dict], consulta: str) -> list[dict]:
    """Filtra los que tienen todas las palabras en nombre, código o categoría y los ordena:
    código exacto, nombres que empiezan con la consulta y el resto alfabético. Máximo 50."""
    consulta = normalizar(consulta)
    palabras = consulta.split()
    if not palabras:
        return []
    candidatos = []
    for p in productos:
        nombre, codigo = normalizar(p.get("nombre")), normalizar(p.get("codigo"))
        todo = f"{nombre} {codigo} {normalizar(p.get('categoria'))}"
        if all(w in todo for w in palabras):
            rango = 0 if codigo == consulta else 1 if nombre.startswith(consulta) else 2
            candidatos.append((rango, nombre, p))
    candidatos.sort(key=lambda c: (c[0], c[1]))
    return [p for _, _, p in candidatos[:MAXIMO]]
