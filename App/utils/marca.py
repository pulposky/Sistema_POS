"""Marca del negocio (nombre, NIT, logo...) leída de la configuración."""

import os

from models import configModel

CARPETA_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_GENERICO = "assets/logo_generico.png"


def _logo_relativo():
    """Ruta del logo relativa a App/; si el archivo no existe, el genérico."""
    logo = configModel.obtener("logo", LOGO_GENERICO) or LOGO_GENERICO
    return logo if os.path.exists(os.path.join(CARPETA_APP, logo)) else LOGO_GENERICO


def datos_negocio() -> dict:
    return {
        "nombre": configModel.obtener("nombre_negocio", ""),
        "nit": configModel.obtener("nit", ""),
        "direccion": configModel.obtener("direccion", ""),
        "telefono": configModel.obtener("telefono", ""),
        "logo": os.path.normpath(os.path.join(CARPETA_APP, _logo_relativo())),
    }


def logo_ui() -> str:
    """Logo para ft.Image: relativo a la carpeta de assets de Flet."""
    return _logo_relativo().removeprefix("assets/")


def titulo_ventana() -> str:
    return f"{configModel.obtener('nombre_negocio', '')} · POS"
