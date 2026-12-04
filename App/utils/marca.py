"""Marca del negocio (nombre, NIT, logo...) leída de la configuración."""

import os
import sys

from models import configModel

CARPETA_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_GENERICO = "assets/logo_generico.png"
LOGO_NEGOCIO = "assets/logo_negocio.png"  # valor que guarda la configuración para el logo subido


def ruta_logo_guardado() -> str:
    """Dónde se guarda el logo subido: junto al .exe (la carpeta del .exe de un solo archivo es temporal)."""
    carpeta = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.join(CARPETA_APP, "assets")
    return os.path.join(carpeta, "logo_negocio.png")


def _logo_absoluto() -> str:
    """Ruta absoluta del logo; si el archivo no existe, el genérico."""
    logo = configModel.obtener("logo", LOGO_GENERICO) or LOGO_GENERICO
    ruta = ruta_logo_guardado() if logo == LOGO_NEGOCIO else os.path.join(CARPETA_APP, logo)
    return ruta if os.path.exists(ruta) else os.path.join(CARPETA_APP, LOGO_GENERICO)


def datos_negocio() -> dict:
    return {
        "nombre": configModel.obtener("nombre_negocio", ""),
        "nit": configModel.obtener("nit", ""),
        "direccion": configModel.obtener("direccion", ""),
        "telefono": configModel.obtener("telefono", ""),
        "eslogan": configModel.obtener("eslogan", ""),
        "ciudad": configModel.obtener("ciudad", ""),
        "whatsapp": configModel.obtener("whatsapp", ""),
        "correo": configModel.obtener("correo", ""),
        "red": configModel.obtener("red_social", ""),
        "logo": os.path.normpath(_logo_absoluto()),
    }


def logo_ui() -> str:
    """Logo para ft.Image: relativo a assets de Flet, o la ruta absoluta si está fuera (junto al .exe)."""
    ruta = os.path.normpath(_logo_absoluto())
    assets = os.path.normpath(os.path.join(CARPETA_APP, "assets"))
    return os.path.basename(ruta) if os.path.dirname(ruta) == assets else ruta


def titulo_ventana() -> str:
    return f"{configModel.obtener('nombre_negocio', '')} · POS"


def lineas_contacto(negocio: dict | None = None) -> list[str]:
    """Datos del negocio con valor, listos para los PDF: NIT, dirección con ciudad y contacto."""
    n = negocio or datos_negocio()
    direccion = ", ".join(d for d in (n["direccion"], n["ciudad"]) if d)
    contacto = " · ".join(d for d in (n["telefono"], n["whatsapp"] and f"WhatsApp {n['whatsapp']}", n["correo"], n["red"]) if d)
    return [t for t in (n["nit"] and f"NIT {n['nit']}", direccion, contacto) if t]


def bienvenida() -> str:
    return (configModel.obtener("login_bienvenida", "") or "").strip() or "Punto de venta"
