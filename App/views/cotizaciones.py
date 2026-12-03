"""
Sección Cotizaciones: lista con filtro por estado y búsqueda por número o cliente.
Por fila: ver o reimprimir el PDF, convertir en venta (la carga en Vender) y anular.
"""

import flet as ft

from controllers import cotizacionesController as cotizaciones_controller
from ui.componentes import aviso, confirmar
from ui.shell import Seccion, Contexto
from utils import generarFactura, pdfCotizacion


def cotizaciones(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario

    campo_texto = ft.TextField(label="Número o cliente", width=220, on_submit=lambda e: cargar())
    filtro_estado = ft.Dropdown(
        label="Estado", width=160, value="TODOS", on_select=lambda e: cargar(),
        options=[ft.dropdown.Option(t) for t in ("TODOS", "ABIERTA", "CONVERTIDA", "ANULADA")])
    contador = ft.Text("", size=15, weight=ft.FontWeight.BOLD)
    tabla = ft.DataTable(columns=[ft.DataColumn(ft.Text(t)) for t in (
        "N.º", "Fecha", "Cliente", "Total", "Vigente hasta", "Estado", "")], rows=[], border_radius=10)

    def ver_pdf(c):
        try:
            generarFactura._abrir_archivo(pdfCotizacion.generar(c["id_cotizacion"]))
        except Exception as err:
            print(f"Error al generar el PDF de la cotización: {err}")
            aviso(pagina, "No se pudo generar el PDF de la cotización.", "error")
        contexto.reenfocar()  # el PDF se abrió en otra ventana

    def convertir(c):
        try:
            datos = cotizaciones_controller.a_carrito(c["id_cotizacion"])
        except Exception as err:
            aviso(pagina, f"No se pudo convertir: {err}", "error")
            cargar()
            return
        if not datos["productos"]:
            aviso(pagina, "Ningún producto de la cotización está disponible.", "error")
            return

        def ir_a_vender():
            contexto.ir_a("vender", carga=datos)
            if datos["omitidas"]:
                aviso(pagina, "No se cargaron (ya no existen o están inactivos): "
                              + ", ".join(datos["omitidas"]), "info")

        if datos["vencida"]:
            confirmar(pagina, f"Vencida el {datos['vigente_hasta']:%d/%m/%Y}, ¿usar estos precios?",
                      lambda si: ir_a_vender() if si else None)
        else:
            ir_a_vender()

    def anular(c):
        def hecho(admin, _):
            try:
                cotizaciones_controller.anular(c["id_cotizacion"], usuario, admin)
                aviso(pagina, f"Cotización #{c['id_cotizacion']} anulada.", "exito")
            except Exception as err:
                aviso(pagina, f"No se pudo anular: {err}", "error")
            cargar()

        contexto.exigir("anular_editar", hecho, accion="cotizacion_anular_autorizada",
                        detalle=f"Cotización #{c['id_cotizacion']}")

    def fila(c):
        abierta = c["estado"] == "ABIERTA"
        estado = "VENCIDA" if c["vencida"] else c["estado"]
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(str(c["id_cotizacion"]))),
            ft.DataCell(ft.Text(c["fecha"].strftime("%d/%m/%Y"))),
            ft.DataCell(ft.Text(c.get("cliente") or "Consumidor final")),
            ft.DataCell(ft.Text(f"${float(c['total']):,.0f}")),
            ft.DataCell(ft.Text(c["vigente_hasta"].strftime("%d/%m/%Y"))),
            ft.DataCell(ft.Text(estado, color=ft.Colors.RED if c["vencida"] else None)),
            ft.DataCell(ft.Row([
                ft.IconButton(ft.Icons.PICTURE_AS_PDF, tooltip="Ver o reimprimir el PDF", on_click=lambda e: ver_pdf(c)),
                ft.IconButton(ft.Icons.POINT_OF_SALE, tooltip="Convertir en venta", disabled=not abierta,
                              on_click=lambda e: convertir(c)),
                ft.IconButton(ft.Icons.CANCEL, tooltip="Anular", disabled=not abierta, icon_color=ft.Colors.RED,
                              on_click=lambda e: anular(c)),
            ], spacing=0)),
        ])

    def cargar():
        try:
            lista = cotizaciones_controller.listar(
                None if filtro_estado.value == "TODOS" else filtro_estado.value, campo_texto.value)
            tabla.rows = [fila(c) for c in lista]
            contador.value = f"Cotizaciones encontradas: {len(lista)}"
        except Exception as err:
            print(f"Error al cargar las cotizaciones: {err}")
            contador.value = "No se pudieron cargar las cotizaciones (¿base de datos sin conexión?)."
        pagina.update()

    contenido = ft.Column([
        ft.Row([campo_texto, filtro_estado, ft.FilledButton("Buscar", icon=ft.Icons.SEARCH,
                                                            on_click=lambda e: cargar())]),
        contador,
        ft.Column([ft.Row([tabla], scroll=ft.ScrollMode.AUTO)], expand=True, scroll=ft.ScrollMode.AUTO),
    ], expand=True, spacing=12)
    return Seccion(contenido=contenido, al_mostrar=cargar)
