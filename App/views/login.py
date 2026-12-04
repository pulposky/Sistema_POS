"""
Vista de inicio de sesión: marca del negocio a la izquierda y formulario a la derecha.

Enter pasa del usuario a la contraseña y, desde la contraseña, ingresa.
al_entrar(usuario) -> la carcasa (ui/shell.py) reemplaza esta pantalla por el menú.
"""

from datetime import date

import flet as ft

from models import loginModel
from ui.shell import Seccion
from ui.tema import AZUL, AZUL_OSCURO, COLOR_BORRAR, COLOR_PENDIENTE, RADIO, RADIO_PANEL, TINTA, TINTA_SUAVE
from utils.marca import bienvenida, datos_negocio, logo_ui

_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")


def _fecha_larga(d: date) -> str:
    return f"{_DIAS[d.weekday()]} {d.day} de {_MESES[d.month - 1]} de {d.year}".capitalize()


def login_view(pagina: ft.Page, al_entrar) -> Seccion:
    """Construye la pantalla de login y maneja la autenticación."""

    def mostrar_error(texto: str, campo: ft.TextField):
        mensaje.value = texto
        caja_mensaje.visible = True
        pagina.update()
        pagina.run_task(campo.focus)

    def ingresar(e=None):
        if not (usuario.value or "").strip():
            mostrar_error("Escribe tu usuario.", usuario)
            return
        if not password.value:
            mostrar_error("Escribe tu contraseña.", password)
            return
        try:
            resultado = loginModel.iniciar_sesion(usuario.value, password.value)
        except Exception as err:
            print(f"Error al iniciar sesión: {err}")
            mostrar_error("No hay conexión con la base de datos. Revisa que MySQL esté encendido.", password)
            return
        if resultado:
            al_entrar(resultado)
        elif loginModel.ultimo_bloqueo:
            mostrar_error(f"Usuario bloqueado por demasiados intentos. Podrá entrar a las "
                          f"{loginModel.ultimo_bloqueo:%H:%M}, o pide a un administrador que lo desbloquee.", password)
        else:
            mostrar_error("Usuario o contraseña incorrectos.", password)

    def a_password(e):
        if password.value:
            ingresar()
        else:
            pagina.run_task(password.focus)

    estilo = dict(width=380, height=56, text_size=16)
    usuario = ft.TextField(label="Usuario", prefix_icon=ft.Icons.PERSON_OUTLINE, autofocus=True,
                           on_submit=a_password, **estilo)
    password = ft.TextField(label="Contraseña", prefix_icon=ft.Icons.LOCK_OUTLINE, password=True,
                            can_reveal_password=True, on_submit=ingresar, **estilo)
    mensaje = ft.Text(size=13, color=COLOR_BORRAR, expand=True)
    caja_mensaje = ft.Container(
        ft.Row([ft.Icon(ft.Icons.ERROR_OUTLINE, size=18, color=COLOR_BORRAR), mensaje],
               vertical_alignment=ft.CrossAxisAlignment.START, spacing=8),
        padding=12, bgcolor="#FDECEC", border_radius=RADIO, visible=False)

    marca = ft.Container(
        expand=5, bgcolor=AZUL_OSCURO, border_radius=RADIO_PANEL, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.Stack([
            # Marca de agua: una caja registradora que se sale por la esquina
            ft.Container(ft.Icon(ft.Icons.POINT_OF_SALE, size=620, color=ft.Colors.with_opacity(0.07, ft.Colors.WHITE)),
                         right=-120, bottom=-120),
            ft.Container(padding=56, left=0, right=0, top=0, bottom=0, content=ft.Column([
                ft.Container(ft.Image(src=logo_ui(), width=72, height=72, fit=ft.BoxFit.CONTAIN),
                             bgcolor=ft.Colors.WHITE, border_radius=RADIO_PANEL, padding=12),
                ft.Column([
                    ft.Text(datos_negocio()["nombre"] or "Mi negocio", size=52, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.WHITE),
                    ft.Text(bienvenida(), size=20, color="#C9D8EE"),
                    ft.Container(width=56, height=4, bgcolor=COLOR_PENDIENTE, border_radius=2,
                                 margin=ft.Margin.symmetric(vertical=12)),
                    ft.Text(_fecha_larga(date.today()), size=15, color="#C9D8EE"),
                ], spacing=4, tight=True),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)),
        ], expand=True))

    formulario = ft.Container(
        expand=6, alignment=ft.Alignment.CENTER,
        content=ft.Container(width=380, content=ft.Column([
            ft.Text("Inicia sesión", size=30, weight=ft.FontWeight.BOLD, color=TINTA),
            ft.Text("Entra con tu usuario del punto de venta.", size=14, color=TINTA_SUAVE),
            ft.Container(height=8),
            usuario, password, caja_mensaje,
            ft.Button("Ingresar", on_click=ingresar, height=52, width=380, bgcolor=AZUL, color=ft.Colors.WHITE,
                      style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=RADIO),
                                           text_style=ft.TextStyle(size=16, weight=ft.FontWeight.W_600))),
            ft.Text("¿Olvidaste tu contraseña? Un administrador puede cambiarla.", size=13, color=TINTA_SUAVE),
        ], spacing=16, tight=True)))

    return Seccion(ft.Row([marca, formulario], expand=True, spacing=0,
                          vertical_alignment=ft.CrossAxisAlignment.STRETCH))
