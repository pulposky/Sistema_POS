"""Configuración del negocio (tabla pos_config) con caché en memoria."""

from database.bd import conectar

DEFECTOS = {
    "nombre_negocio": "Mi Negocio",
    "nit": "",
    "direccion": "",
    "telefono": "",
    "logo": "assets/logo_generico.png",
    "dias_vigencia_cotizacion": "15",
    # Diseño del ticket (Admin > Impresión)
    "ticket_mensaje": "Gracias por su compra",
    "ticket_pie": "",
    "ticket_logo": "0",
    "ticket_cortar": "0",
}

_cache = None


def _cargar():
    global _cache
    if _cache is None:
        conexion = conectar()
        if conexion is None:  # sin base: defectos, sin cachear para reintentar luego
            return dict(DEFECTOS)
        try:
            cursor = conexion.cursor()
            cursor.execute("SELECT clave, valor FROM pos_config")
            _cache = {**DEFECTOS, **{c: v for c, v in cursor.fetchall() if v is not None}}
        finally:
            conexion.close()
    return _cache


def obtener(clave, defecto=None):
    return _cargar().get(clave, defecto)


def todas():
    return dict(_cargar())


def guardar(valores):
    """Upsert de las claves dadas y refresca la caché."""
    global _cache
    conexion = conectar()
    try:
        cursor = conexion.cursor()
        for clave, valor in valores.items():
            cursor.execute(
                "INSERT INTO pos_config (clave, valor) VALUES (%s, %s) "
                "ON DUPLICATE KEY UPDATE valor = VALUES(valor)",
                (clave, valor),
            )
        conexion.commit()
    finally:
        conexion.close()
    _cache = None
    _cargar()
