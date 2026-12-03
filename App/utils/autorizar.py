"""Diálogo de motivo: pide un texto de al menos 5 caracteres (sin contar espacios)."""

from typing import Callable

import flet as ft

MIN_MOTIVO = 5


def pedir_motivo(pagina: ft.Page, titulo: str, callback: Callable[[str | bool], None],
                 extra: ft.Control | None = None, nota: str = ""):
    """Devuelve el diálogo; callback recibe el motivo (str) o False si se cancela. `extra` va arriba del campo."""
    cerrado = False

    def valido() -> bool:
        return len("".join((campo.value or "").split())) >= MIN_MOTIVO

    def cerrar():
        nonlocal cerrado
        cerrado = True
        dialogo.open = False
        pagina.update()

    def aceptar(e=None):
        if cerrado or not valido():
            return
        motivo = campo.value.strip()
        cerrar()
        callback(motivo)

    def cancelar(e=None):
        if cerrado:
            return
        cerrar()
        callback(False)

    def al_cambiar(e):
        boton.disabled = not valido()
        pagina.update()

    async def teclado(e: ft.KeyboardEvent):
        if e.key == "Escape":
            cancelar()
        elif e.key == "Enter":
            aceptar()

    campo = ft.TextField(label="Motivo (mínimo 5 letras)", width=320, autofocus=True,
                         on_change=al_cambiar, on_submit=aceptar)
    boton = ft.Button("Aceptar [Enter]", bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE,
                      disabled=True, on_click=aceptar)
    cuerpo = ([ft.Text(nota, size=13)] if nota else []) + ([extra] if extra is not None else []) + [campo]
    dialogo = ft.AlertDialog(
        modal=True, scrollable=True, title=ft.Text(titulo, weight="bold"),  # con muchas líneas los botones siguen a la vista
        content=ft.Column(cuerpo, width=340, tight=True, spacing=10),
        actions=[ft.TextButton("Cancelar [Esc]", on_click=cancelar), boton],
        actions_alignment=ft.MainAxisAlignment.END)
    dialogo.al_teclado = teclado  # la carcasa enruta el teclado (ui/shell.py)
    return dialogo
