"""Permisos por usuario del POS: el administrador tiene todo; el facturador solo lo que se le dio."""

from utils.roles import es_administrador

CATALOGO = {
    "vender": "Vender",
    "vender_sin_stock": "Vender sin stock",
    "editar_productos": "Editar productos",
    "remisiones": "Remisiones",
    "anular_editar": "Anular y editar facturas",
    "descuentos": "Descuentos",
    "entradas_compras": "Entradas y compras",
    "ver_cierres": "Ver cierres de caja",
    "credito": "Ventas a crédito",
    "reimprimir": "Reimprimir",
    "ver_costos": "Ver costos",
    "pedidos_web": "Pedidos web",
}

# Sección del menú -> permiso que la abre sin clave de admin ("admin" sigue siendo solo de administradores)
SECCION_PERMISO = {"remisiones": "remisiones", "compras": "entradas_compras",
                   "entradas": "entradas_compras", "pedidos_web": "pedidos_web"}


def tiene(usuario: dict, permiso: str) -> bool:
    return (es_administrador(usuario.get("rol")) or permiso == "vender"
            or permiso in (usuario.get("permisos") or {}))


def tope_descuento(usuario: dict) -> float | None:
    """None = sin tope (administrador); si no, el tope en % del permiso descuentos (0.0 si no lo tiene)."""
    if es_administrador(usuario.get("rol")):
        return None
    return (usuario.get("permisos") or {}).get("descuentos") or 0.0
