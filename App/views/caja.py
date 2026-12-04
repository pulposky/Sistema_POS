"""Sección Caja: el turno propio (abrir y cerrar) y, con `ver_cierres` o siendo admin, todos los turnos
con filtro por fecha, reimpresión del cierre y "Forzar cierre" (solo admin)."""

from datetime import date, datetime

import flet as ft

from models import cajaModel
from ui.componentes import aviso
from ui.shell import Seccion, Contexto
from utils import cajaDialogos
from utils.permisos import tiene
from utils.roles import es_administrador


def _plata(valor):
    return "-" if valor is None else f"${float(valor):,.0f}"


def _fecha(f):
    return f.strftime("%d/%m/%Y %H:%M") if hasattr(f, "strftime") else "-"


def caja(contexto: Contexto) -> Seccion:
    pagina, usuario = contexto.pagina, contexto.usuario
    es_admin = es_administrador(usuario.get("rol"))
    ve_todos = tiene(usuario, "ver_cierres")

    estado = ft.Text(size=16)
    boton_turno = ft.Button("Abrir caja", on_click=lambda e: alternar_turno())
    desde = ft.TextField(label="Desde (AAAA-MM-DD)", width=190, value=date.today().isoformat())
    hasta = ft.TextField(label="Hasta (AAAA-MM-DD)", width=190, value=date.today().isoformat())
    tabla = ft.DataTable(columns=[ft.DataColumn(ft.Text(t)) for t in (
        "Turno", "Cajero", "Apertura", "Cierre", "Base", "Esperado", "Contado", "Diferencia", "Estado", "")], rows=[])
    turno_propio = None

    def refrescar():
        nonlocal turno_propio
        try:
            turno_propio = cajaModel.turno_abierto(usuario.get("id_usuario"))
        except Exception as err:
            print(f"Error al leer el turno: {err}")
            aviso(pagina, "No se pudo leer la caja (¿base de datos sin conexión?).", "error")
            return
        estado.value = (f"Caja abierta desde {_fecha(turno_propio['apertura'])} con base {_plata(turno_propio['base_efectivo'])}"
                        if turno_propio else "No tienes una caja abierta.")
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
                acciones.append(ft.IconButton(ft.Icons.PRINT, tooltip="Reimprimir cierre",
                                              on_click=lambda e, t=t: reimprimir(t)))
            elif es_admin:
                acciones.append(ft.TextButton("Forzar cierre", on_click=lambda e, t=t: forzar(t)))
            dif = t.get("diferencia")
            filas.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(f"#{t['id_turno']}")), ft.DataCell(ft.Text(str(t.get("nombre") or "-"))),
                ft.DataCell(ft.Text(_fecha(t["apertura"]))), ft.DataCell(ft.Text(_fecha(t.get("cierre")))),
                ft.DataCell(ft.Text(_plata(t["base_efectivo"]))), ft.DataCell(ft.Text(_plata(t.get("efectivo_esperado")))),
                ft.DataCell(ft.Text(_plata(t.get("efectivo_contado")))),
                ft.DataCell(ft.Text(_plata(dif), color=ft.Colors.RED if dif else None)),
                ft.DataCell(ft.Text(t["estado"])), ft.DataCell(ft.Row(acciones))]))
        tabla.rows = filas
        pagina.update()

    cuerpo = [ft.Row([estado, boton_turno], spacing=16)]
    if ve_todos:
        cuerpo += [ft.Divider(), ft.Text("Turnos", size=16, weight=ft.FontWeight.BOLD),
                   ft.Row([desde, hasta, ft.Button("Buscar", icon=ft.Icons.SEARCH, on_click=listar)]),
                   ft.Row([tabla], scroll=ft.ScrollMode.AUTO)]
    return Seccion(contenido=ft.Column(cuerpo, expand=True, scroll=ft.ScrollMode.AUTO, spacing=12), al_mostrar=refrescar)
