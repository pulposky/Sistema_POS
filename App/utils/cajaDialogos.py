"""Diálogos de la caja por turno: abrir, cerrar (a ciegas) y ver el resumen. Los usan Vender y la sección Caja."""

import json
import math
import re
from typing import Callable

import flet as ft

from controllers import cajaController
from models import cajaModel
from ui.componentes import aviso, aviso_pdf, confirmar
from utils import generarFactura


def _mostrar(pagina, dialogo):
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()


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


def pedir_monto(pagina, titulo: str, etiqueta: str, callback: Callable[[float | bool], None], nota: str = ""):
    """Diálogo de un monto en efectivo (número >= 0). callback recibe el monto o False si se cancela."""
    cerrado = False

    def valor():
        n = leer_monto(campo.value)
        return n if n is not None and n >= 0 else None

    def cerrar():
        nonlocal cerrado
        cerrado = True
        dialogo.open = False
        pagina.update()

    def aceptar(e=None):
        if cerrado:
            return
        n = valor()
        if n is None:
            campo.error_text = "Escribe un número, 0 o más"
            pagina.update()
            return
        cerrar()
        callback(n)

    def cancelar(e=None):
        if cerrado:
            return
        cerrar()
        callback(False)

    async def teclado(e: ft.KeyboardEvent):
        if e.key == "Escape":
            cancelar()
        elif e.key == "Enter":
            aceptar()

    campo = ft.TextField(label=etiqueta, width=320, autofocus=True, prefix=ft.Text("$"), on_submit=aceptar)
    dialogo = ft.AlertDialog(
        modal=True, title=ft.Text(titulo, weight="bold"),
        content=ft.Column(([ft.Text(nota, size=13)] if nota else []) + [campo], width=340, tight=True, spacing=10),
        actions=[ft.TextButton("Cancelar [Esc]", on_click=cancelar),
                 ft.Button("Aceptar [Enter]", bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE, on_click=aceptar)],
        actions_alignment=ft.MainAxisAlignment.END)
    dialogo.al_teclado = teclado  # la carcasa enruta el teclado (ui/shell.py)
    return dialogo


def abrir_caja(contexto, al_abrir: Callable[[], None] | None = None):
    """Pide la base en efectivo y abre el turno del usuario."""
    pagina = contexto.pagina

    def con_base(base):
        if base is False:
            return
        try:
            cajaModel.abrir(contexto.usuario.get("id_usuario"), base)
        except ValueError as err:  # ya tenía una abierta
            aviso(pagina, str(err), "info")
        except Exception as err:
            print(f"Error al abrir la caja: {err}")
            aviso(pagina, "No se pudo abrir la caja (¿base de datos sin conexión?).", "error")
            return
        else:
            aviso(pagina, "Caja abierta.", "exito")
        if al_abrir:
            al_abrir()

    _mostrar(pagina, pedir_monto(pagina, "Abrir caja", "Base en efectivo", con_base))


def resumen_cierre(pagina, lineas: list[str], diferencia: float | None):
    """Diálogo con el cierre ya hecho; la diferencia sale en rojo si no es 0."""
    def cerrar(e=None):
        dialogo.open = False
        pagina.update()

    async def teclado(e: ft.KeyboardEvent):
        if e.key in ("Escape", "Enter"):
            cerrar()

    textos = [ft.Text(l, font_family="Consolas", size=13,
                      color=ft.Colors.RED if l.startswith("Diferencia") and diferencia else None,
                      weight=ft.FontWeight.BOLD if l.startswith("Diferencia") else None) for l in lineas]
    dialogo = ft.AlertDialog(modal=True, title=ft.Text("Caja cerrada", weight="bold"),
                             content=ft.Column(textos, spacing=0, tight=True, scroll=ft.ScrollMode.AUTO, width=420),
                             actions=[ft.Button("Cerrar [Enter]", on_click=cerrar)])
    dialogo.al_teclado = teclado
    _mostrar(pagina, dialogo)


def imprimir_cierre(pagina, resumen: dict, cajero: dict, turno: dict):
    """Imprime el cierre; sin impresora genera el PDF y lo ofrece. Nunca lanza (el turno ya está cerrado)."""
    try:
        if generarFactura.imprimir_cierre(resumen, cajero, turno):
            return
        ruta = generarFactura.generar_cierre_pdf(resumen, cajero, turno)
        if ruta:
            aviso_pdf(pagina, "El cierre no se imprimió.", ruta)
        else:
            aviso(pagina, "El cierre no se pudo imprimir ni generar en PDF.", "error")
    except Exception as err:
        print(f"Error al imprimir el cierre: {err}")


def cerrar_caja(contexto, turno: dict, cajero: dict, al_terminar: Callable[[], None] | None = None,
                forzado_por: dict | None = None):
    """Cierra el turno. Normal: pide el efectivo contado (a ciegas) y DESPUÉS muestra la diferencia.
    Forzado (solo admin): confirma y cierra sin conteo."""
    pagina = contexto.pagina

    def cerrar(contado):
        try:
            r = cajaController.cerrar_turno(cajero, turno, contado, forzado_por)
        except Exception as err:
            print(f"Error al cerrar la caja: {err}")
            aviso(pagina, "No se pudo cerrar la caja. El turno sigue abierto.", "error")
            return
        try:
            lineas = generarFactura.texto_cierre(r, cajero, turno)
            resumen_cierre(pagina, lineas, r["diferencia"])
        except Exception as err:
            print(f"Error al mostrar el cierre: {err}")
        imprimir_cierre(pagina, r, cajero, turno)
        try:
            if al_terminar:
                al_terminar()
        except Exception as err:
            print(f"Error tras cerrar la caja: {err}")

    if forzado_por:
        confirmar(pagina, f"¿Forzar el cierre del turno #{turno['id_turno']} sin conteo de efectivo?",
                  lambda si: cerrar(None) if si else None)
    else:
        _mostrar(pagina, pedir_monto(pagina, "Cerrar caja", "Efectivo contado",
                                     lambda n: cerrar(n) if n is not False else None,
                                     "Cuenta el efectivo que hay en la caja."))


def revisar_caja(contexto, al_listo: Callable[[], None] | None = None):
    """Para cobrar: sin turno abre 'Abrir caja'; con turno de un día anterior abre el cierre."""
    pagina = contexto.pagina
    try:
        puede, motivo = cajaController.puede_cobrar(contexto.usuario)
        turno = None if puede else cajaModel.turno_abierto(contexto.usuario.get("id_usuario"))
    except Exception as err:
        print(f"Error al revisar la caja: {err}")
        aviso(pagina, "No se pudo revisar la caja (¿base de datos sin conexión?).", "error")
        return False
    if puede:
        return True
    aviso(pagina, motivo, "info")
    if turno:
        cerrar_caja(contexto, turno, contexto.usuario, lambda: revisar_caja(contexto, al_listo))
    else:
        abrir_caja(contexto, al_listo)
    return False


def resumen_guardado(turno: dict) -> dict:
    """El resumen que dejó el cierre (resumen_json), para reimprimir."""
    return json.loads(turno["resumen_json"])
