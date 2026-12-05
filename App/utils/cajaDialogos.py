"""Diálogos de la caja por turno: abrir, cerrar (a ciegas) y ver el resumen. Los usan Vender y la sección Caja."""

import json
from typing import Callable

import flet as ft

from controllers import cajaController
from models import bitacoraModel, cajaModel
from ui.componentes import aviso, aviso_pdf, boton_principal, confirmar, dialogo as _dialogo
from ui.tema import BORDE, COLOR_BORRAR, COLOR_COBRAR, COLOR_PENDIENTE, TINTA, TINTA_SUAVE
from utils import generarFactura
from utils.InformeExcel import crear_informe_cierre
from utils.montos import leer_monto


def _mostrar(pagina, dialogo):
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()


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
            campo.error = "Escribe un número, 0 o más"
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

    campo = ft.TextField(label=etiqueta, autofocus=True, text_size=24, prefix=ft.Text("$"), text_align=ft.TextAlign.RIGHT,
                         on_submit=aceptar, on_change=lambda e: quitar_error())

    def quitar_error():
        if campo.error:
            campo.error = None
            pagina.update()

    dialogo = _dialogo(
        titulo, ft.Column(([ft.Text(nota, size=13, color=TINTA_SUAVE)] if nota else []) + [campo], spacing=12, tight=True),
        [ft.TextButton("Cancelar (Esc)", on_click=cancelar), boton_principal("Aceptar (Enter)", ft.Icons.CHECK, aceptar)],
        ft.Icons.PAYMENTS_OUTLINED, COLOR_COBRAR, ancho=400)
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
            bitacoraModel.registrar(contexto.usuario.get("id_usuario"), "abrir_caja", f"Base ${base:,.0f}")
            aviso(pagina, "Caja abierta.", "exito")
        if al_abrir:
            al_abrir()

    _mostrar(pagina, pedir_monto(pagina, "Abrir caja", "Base en efectivo", con_base))


def _plata(valor, signo=False) -> str:
    valor = float(valor or 0)
    return f"{'-' if valor < 0 else '+' if signo and valor > 0 else ''}${abs(valor):,.0f}".replace(",", ".")


def _renglon(texto, valor, fuerte=False) -> ft.Row:
    peso = ft.FontWeight.BOLD if fuerte else None
    return ft.Row([ft.Text(texto, size=14, color=TINTA if fuerte else TINTA_SUAVE, weight=peso, expand=True),
                   ft.Text(valor, size=15, color=TINTA, weight=peso)], spacing=8)


def detalle_cierre(resumen: dict) -> list[ft.Control]:
    """El cierre en renglones ordenados (la impresión y el PDF usan `texto_cierre`)."""
    web, anuladas, dev = resumen["web"], resumen["anuladas"], resumen["devoluciones"]
    filas = [_renglon("Base en efectivo", _plata(resumen["base"])), ft.Divider(height=8, color=BORDE),
             ft.Text("Ventas por método", size=13, weight=ft.FontWeight.W_600, color=TINTA_SUAVE)]
    filas += [_renglon(f"{metodo} ({d['cantidad']})", _plata(d["total"])) for metodo, d in resumen["por_metodo"].items()]
    if "Mixto" in resumen["por_metodo"]:
        filas += [_renglon("   Mixto en efectivo", _plata(resumen["mixto_efectivo"])),
                  _renglon("   Mixto en transferencia", _plata(resumen["mixto_transferencia"]))]
    filas += [ft.Divider(height=8, color=BORDE), _renglon(f"Pedidos web ({web['cantidad']})", _plata(web["total"])),
              _renglon("   Cobrado en efectivo", _plata(web["efectivo"])),
              _renglon(f"Anuladas ({anuladas['cantidad']})", _plata(anuladas["total"])),
              _renglon(f"Devoluciones ({dev['cantidad']})", _plata(dev["efectivo"])), ft.Divider(height=8, color=BORDE),
              _renglon("Esperado en caja", _plata(resumen["esperado_efectivo"]), True)]
    contado = resumen.get("contado")
    filas.append(_renglon("Contado", "Sin conteo" if contado is None else _plata(contado), True))
    return filas


def exportar_cierre(pagina, resumen: dict, turno: dict) -> None:
    """Guarda el cierre en Excel (resumen + ventas del turno) y ofrece abrirlo. Nunca lanza."""
    try:
        ruta = crear_informe_cierre(resumen, turno, cajaModel.ventas_para_informe(turno["id_turno"]))
    except Exception as err:
        print(f"Error al exportar el cierre: {err}")
        aviso(pagina, f"No se pudo crear el Excel del cierre: {err}", "error")
        return
    aviso(pagina, f"Excel guardado: {ruta.name}", "exito", accion=("Abrir", lambda: generarFactura._abrir_archivo(ruta)))


def resumen_cierre(pagina, resumen: dict, turno: dict, al_cerrar: Callable[[], None] | None = None):
    """Diálogo con el cierre ya hecho: la diferencia en grande (verde si cuadra, roja si falta, ámbar si sobra).
    al_cerrar corre al cerrarlo (así "Abrir caja" no sale encima del resumen)."""
    diferencia = resumen.get("diferencia")
    if diferencia is None:
        color, estado, valor = TINTA_SUAVE, "Cerrada sin conteo", "—"
    elif not round(float(diferencia), 2):
        color, estado, valor = COLOR_COBRAR, "La caja cuadra", "$0"
    else:
        color, estado, valor = (COLOR_PENDIENTE, "Sobra efectivo", _plata(diferencia, True)) if diferencia > 0 else (
            COLOR_BORRAR, "Falta efectivo", _plata(diferencia))

    def cerrar(e=None):
        nonlocal al_cerrar
        dialogo.open = False
        pagina.update()
        seguir, al_cerrar = al_cerrar, None  # una sola vez, aunque se cierre dos veces
        if seguir:
            try:
                seguir()
            except Exception as err:
                print(f"Error tras cerrar el resumen de caja: {err}")

    async def teclado(e: ft.KeyboardEvent):
        if e.key in ("Escape", "Enter"):
            cerrar()

    cuerpo = ft.Column([
        ft.Container(ft.Column([ft.Text("Diferencia", size=13, color=TINTA_SUAVE),
                                ft.Text(valor, size=44, weight=ft.FontWeight.BOLD, color=color),
                                ft.Text(estado, size=15, weight=ft.FontWeight.W_600, color=color)],
                               spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                     alignment=ft.Alignment.CENTER, padding=ft.Padding.symmetric(vertical=8)),
        ft.Column(detalle_cierre(resumen), spacing=6, scroll=ft.ScrollMode.AUTO, height=330)], spacing=8,
        tight=True)  # sin tight el diálogo ocupa todo el alto
    dialogo = _dialogo(f"Caja cerrada · turno #{turno.get('id_turno', '-')}", cuerpo,
                       [ft.OutlinedButton("Exportar Excel", icon=ft.Icons.TABLE_VIEW,
                                          on_click=lambda e: exportar_cierre(pagina, resumen, turno)),
                        boton_principal("Cerrar (Enter)", ft.Icons.CHECK, cerrar)], ft.Icons.LOCK_OUTLINE, color, ancho=420)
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
        def despues():
            try:
                if al_terminar:
                    al_terminar()
            except Exception as err:
                print(f"Error tras cerrar la caja: {err}")

        try:
            resumen_cierre(pagina, r, {**turno, "nombre": turno.get("nombre") or cajero.get("nombre")}, despues)
        except Exception as err:
            print(f"Error al mostrar el cierre: {err}")
            despues()
        imprimir_cierre(pagina, r, cajero, turno)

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
