"""Sección Caja: el turno propio (abrir y cerrar) y, con `ver_cierres` o siendo admin, todos los turnos
con filtro por fecha, reimpresión del cierre y "Forzar cierre" (solo admin)."""

from datetime import date, datetime

import flet as ft

from models import cajaModel
from ui.componentes import Paginador, aviso, boton_icono, boton_principal, etiqueta, marco_tabla, panel, tabla as crear_tabla, vacio
from ui.shell import Seccion, Contexto
from ui.tema import AZUL, AZUL_SUAVE, COLOR_BORRAR, COLOR_COBRAR, COLOR_PENDIENTE, TINTA, TINTA_SUAVE
from utils import cajaDialogos
from utils.permisos import tiene
from utils.roles import es_administrador


def _plata(valor):
    return "-" if valor is None else f"${float(valor):,.0f}"


def _fecha(f):
    return f.strftime("%d/%m/%Y %H:%M") if hasattr(f, "strftime") else "-"


def _diferencia(dif):
    """Texto y color de lo que faltó o sobró al contar (None: cierre forzado sin conteo)."""
    if dif is None:
        return "Sin conteo", TINTA_SUAVE
    if not round(float(dif), 2):
        return "Cuadrada", COLOR_COBRAR
    valor = f"${abs(float(dif)):,.0f}".replace(",", ".")
    return (f"Sobran {valor}", "#8A5A00") if dif > 0 else (f"Faltan {valor}", COLOR_BORRAR)


def caja(contexto: Contexto) -> Seccion:
    pagina, usuario = contexto.pagina, contexto.usuario
    es_admin = es_administrador(usuario.get("rol"))
    ve_todos = tiene(usuario, "ver_cierres")

    estado = ft.Text(size=24, weight=ft.FontWeight.BOLD, color=TINTA)
    detalle_turno = ft.Text(size=14, color=TINTA_SUAVE)
    icono_turno = ft.Icon(ft.Icons.LOCK_OPEN, size=28, color=AZUL)
    boton_turno = boton_principal("Abrir caja", ft.Icons.LOCK_OPEN, lambda e: alternar_turno(), height=48)
    desde = ft.TextField(label="Desde", hint_text="AAAA-MM-DD", width=160, dense=True, value=date.today().isoformat())
    hasta = ft.TextField(label="Hasta", hint_text="AAAA-MM-DD", width=160, dense=True, value=date.today().isoformat())
    tabla = crear_tabla("Turno", "Cajero", "Apertura", "Cierre", "Base", "Esperado", "Contado", "Diferencia", "Estado", "",
                        numericas=("Base", "Esperado", "Contado"))
    sin_turnos = vacio(ft.Icons.EVENT_BUSY, "No hay turnos en esas fechas", "Cambia el rango y vuelve a buscar.")
    sin_turnos.visible = False
    turno_propio = None

    def refrescar():
        nonlocal turno_propio
        try:
            turno_propio = cajaModel.turno_abierto(usuario.get("id_usuario"))
        except Exception as err:
            print(f"Error al leer el turno: {err}")
            aviso(pagina, "No se pudo leer la caja (¿base de datos sin conexión?).", "error")
            return
        estado.value = "Tu caja está abierta" if turno_propio else "No tienes una caja abierta"
        detalle_turno.value = (f"Desde {_fecha(turno_propio['apertura'])} · Base {_plata(turno_propio['base_efectivo'])}"
                               if turno_propio else "Ábrela con la base en efectivo para empezar a vender.")
        icono_turno.name = ft.Icons.POINT_OF_SALE if turno_propio else ft.Icons.LOCK
        icono_turno.color = COLOR_COBRAR if turno_propio else TINTA_SUAVE
        boton_turno.content = "Cerrar caja" if turno_propio else "Abrir caja"
        boton_turno.icon = ft.Icons.LOCK if turno_propio else ft.Icons.LOCK_OPEN
        if ve_todos:
            listar()
        pagina.update()

    def alternar_turno():
        if turno_propio:
            cajaDialogos.cerrar_caja(contexto, turno_propio, usuario, refrescar)
        else:
            cajaDialogos.abrir_caja(contexto, refrescar)

    def reimprimir(t):
        try:
            resumen = cajaDialogos.resumen_guardado(t)
        except Exception as err:
            print(f"Error al leer el resumen del turno {t['id_turno']}: {err}")
            aviso(pagina, "Este turno no tiene un resumen guardado.", "error")
            return
        cajaDialogos.imprimir_cierre(pagina, resumen, {"nombre": t.get("nombre")}, t)

    def exportar(t):
        try:
            resumen = cajaDialogos.resumen_guardado(t)
        except Exception as err:
            print(f"Error al leer el resumen del turno {t['id_turno']}: {err}")
            aviso(pagina, "Este turno no tiene un resumen guardado.", "error")
            return
        cajaDialogos.exportar_cierre(pagina, resumen, t)

    def forzar(t):
        cajaDialogos.cerrar_caja(contexto, t, {"id_usuario": t["id_usuario"], "nombre": t.get("nombre")},
                                 refrescar, forzado_por=usuario)

    def listar(e=None):
        try:
            d = datetime.strptime(desde.value.strip(), "%Y-%m-%d").date()
            h = datetime.strptime(hasta.value.strip(), "%Y-%m-%d").date()
        except ValueError:
            aviso(pagina, "Las fechas van como AAAA-MM-DD.", "error")
            return
        try:
            turnos = cajaModel.listar_turnos(d, h)
            vistos = {t["id_turno"] for t in turnos}  # los abiertos salen siempre, sin importar las fechas
            turnos = sorted(turnos + [t for t in cajaModel.turnos_abiertos() if t["id_turno"] not in vistos],
                            key=lambda t: t["id_turno"], reverse=True)
        except Exception as err:
            print(f"Error al listar los turnos: {err}")
            aviso(pagina, "No se pudieron leer los turnos.", "error")
            return
        filas = []
        for t in turnos:
            acciones = []
            if t["estado"] == "CERRADO":
                acciones += [boton_icono(ft.Icons.PRINT, "Reimprimir cierre", lambda t=t: reimprimir(t)),
                             boton_icono(ft.Icons.TABLE_VIEW, "Exportar cierre a Excel", lambda t=t: exportar(t))]
            elif es_admin:
                acciones.append(ft.TextButton("Forzar cierre", on_click=lambda e, t=t: forzar(t)))
            texto_dif, color_dif = _diferencia(t.get("diferencia"))
            abierto = t["estado"] != "CERRADO"
            filas.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(f"#{t['id_turno']}", weight=ft.FontWeight.BOLD)),
                ft.DataCell(ft.Text(str(t.get("nombre") or "-"))),
                ft.DataCell(ft.Text(_fecha(t["apertura"]))), ft.DataCell(ft.Text(_fecha(t.get("cierre")))),
                ft.DataCell(ft.Text(_plata(t["base_efectivo"]))), ft.DataCell(ft.Text(_plata(t.get("efectivo_esperado")))),
                ft.DataCell(ft.Text(_plata(t.get("efectivo_contado")))),
                ft.DataCell(ft.Text("-" if abierto else texto_dif, color=color_dif, weight=ft.FontWeight.W_600)),
                ft.DataCell(etiqueta("Abierto", AZUL, AZUL_SUAVE) if abierto else etiqueta("Cerrado")),
                ft.DataCell(ft.Row(acciones, spacing=0))]))
        tabla.rows = filas
        sin_turnos.visible = not filas
        pagina.update()

    tarjeta = panel(ft.Row([
        ft.Container(icono_turno, width=56, height=56, border_radius=28, bgcolor="#F1F4F9", alignment=ft.Alignment.CENTER),
        ft.Column([estado, detalle_turno], spacing=2, expand=True), boton_turno], spacing=16,
        vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=20)
    cuerpo = [tarjeta]
    if ve_todos:
        cuerpo += [ft.Row([ft.Text("Turnos", size=20, weight=ft.FontWeight.BOLD, color=TINTA), ft.Container(expand=True),
                           desde, hasta, boton_principal("Buscar", ft.Icons.SEARCH, listar)], spacing=12,
                          vertical_alignment=ft.CrossAxisAlignment.CENTER),
                   marco_tabla(tabla, sin_turnos)]
    return Seccion(contenido=ft.Column(cuerpo, expand=True, spacing=16), al_mostrar=refrescar)
