"""Configuración del negocio (tabla pos_config) con caché en memoria."""

import time

from database.bd import conectar

DEFECTOS = {
    "nombre_negocio": "Mi Negocio",
    "nit": "",
    "direccion": "",
    "telefono": "",
    "logo": "assets/logo_generico.png",
    "dias_vigencia_cotizacion": "15",
    "eslogan": "",
    "ciudad": "",
    "whatsapp": "",
    "correo": "",
    "red_social": "",
    "color_marca": "",  # vacío = el azul de siempre
    "login_bienvenida": "",
    "metodo_pago_inicial": "Transferencia",
    "umbral_stock_bajo": "5",
    # Diseño del ticket (Admin > Impresión)
    "ticket_mensaje": "Gracias por su compra",
    "ticket_pie": "",
    "ticket_logo": "0",
    "ticket_cortar": "0",
}

_cache = None
_leida = None  # cuándo se leyó de la base
_SEGUNDOS_CACHE = 60  # lo que tarda en verse aquí un cambio hecho en otra caja


def _cargar():
    global _cache, _leida
    vencida = _leida is not None and time.monotonic() - _leida > _SEGUNDOS_CACHE
    if _cache is None or vencida:
        conexion = conectar()
        if conexion is None:
            if _cache is None:  # sin base: defectos, sin cachear para reintentar luego
                return dict(DEFECTOS)
            _leida = time.monotonic()  # se sigue con lo último leído
            return _cache
        try:
            cursor = conexion.cursor()
            cursor.execute("SELECT clave, valor FROM pos_config")
            _cache = {**DEFECTOS, **{c: v for c, v in cursor.fetchall() if v is not None}}
            _leida = time.monotonic()
        finally:
            conexion.close()
    return _cache


def obtener(clave, defecto=None):
    return _cargar().get(clave, defecto)


def cargada() -> bool:
    """False si la base no respondió y solo hay valores por defecto: guardarlos borraría los reales."""
    _cargar()
    return _cache is not None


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
