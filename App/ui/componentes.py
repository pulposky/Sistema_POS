from typing import Callable

import flet as ft

from ui.tema import COLOR_BORRAR, COLOR_COBRAR
from utils.confirmacion import confirmar_view

_COLORES_AVISO = {"exito": COLOR_COBRAR, "error": COLOR_BORRAR, "info": None}


def aviso(pagina: ft.Page, texto: str, tipo: str = "info",
          accion: tuple[str, Callable[[], None]] | None = None) -> None:
    """Muestra un SnackBar; tipo: "exito", "error" o "info"; accion: (texto del botón, al tocar)."""
    if tipo not in _COLORES_AVISO:
        raise ValueError(f"tipo de aviso desconocido: {tipo}")
    snack = ft.SnackBar(content=ft.Text(texto), bgcolor=_COLORES_AVISO[tipo], duration=3500)
    if accion:
        etiqueta, al_tocar = accion
        snack.action = ft.SnackBarAction(label=etiqueta, on_click=lambda e: al_tocar())
        snack.duration = 10000  # tiempo para alcanzar el botón
    pagina.overlay.append(snack)
    snack.open = True
    pagina.update()


def aviso_pdf(pagina: ft.Page, texto: str, ruta: str) -> None:
    """Aviso de error con el botón «Abrir PDF» (el ticket no se imprimió pero el PDF existe)."""
    from utils.generarFactura import _abrir_archivo
    aviso(pagina, texto, "error", accion=("Abrir PDF", lambda: _abrir_archivo(ruta)))


def boton_accion(texto: str, icono, al_tocar, atajo: str | None = None,
                 tipo: str = "normal") -> ft.Control:
    """Botón con icono y atajo opcional; tipo: "normal", "cobrar" o "borrar"."""
    if tipo not in ("normal", "cobrar", "borrar"):
        raise ValueError(f"tipo de botón desconocido: {tipo}")
    etiqueta = f"{texto} ({atajo})" if atajo else texto
    color_texto = ft.Colors.WHITE if tipo != "normal" else None
    fondo = {"cobrar": COLOR_COBRAR, "borrar": COLOR_BORRAR}.get(tipo)
    return ft.Button(
        content=ft.Row(
            [ft.Icon(icono, color=color_texto), ft.Text(etiqueta, color=color_texto)],
            tight=True,
        ),
        bgcolor=fondo,
        on_click=al_tocar,
    )


def confirmar(pagina: ft.Page, mensaje: str, al_responder: Callable[[bool], None]) -> None:
    """Muestra el diálogo de confirmación; al_responder recibe True o False."""
    dialogo = confirmar_view(pagina, mensaje, al_responder)
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()
