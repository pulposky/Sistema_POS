"""
Sección Cotizaciones: lista con filtro por estado y búsqueda por número o cliente.
Por fila: ver o reimprimir el PDF, convertir en venta (la carga en Vender) y anular.
"""

import flet as ft

from controllers import cotizacionesController as cotizaciones_controller
from ui.componentes import Paginador, aviso, boton_icono, boton_principal, confirmar, etiqueta, marco_tabla, tabla as crear_tabla, vacio
from ui.shell import Seccion, Contexto
from ui.tema import AZUL, AZUL_SUAVE, COLOR_BORRAR, COLOR_COBRAR, TINTA_SUAVE
from utils import generarFactura, pdfCotizacion


def cotizaciones(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario

    campo_texto = ft.TextField(label="Buscar por número o cliente", prefix_icon=ft.Icons.SEARCH, width=340, dense=True,
                               on_submit=lambda e: cargar())
    filtro_estado = ft.Dropdown(
        label="Estado", width=180, value="TODOS", dense=True, on_select=lambda e: cargar(),
        options=[ft.dropdown.Option(t) for t in ("TODOS", "ABIERTA", "CONVERTIDA", "ANULADA")])
    contador = ft.Text("", size=13, color=TINTA_SUAVE)
    tabla = crear_tabla("N.º", "Fecha", "Cliente", "Total", "Vigente hasta", "Estado", "Acciones", numericas=("Total",))
    sin_datos = vacio(ft.Icons.REQUEST_QUOTE, "No hay cotizaciones para mostrar", "Cambia la búsqueda o el estado.")
    sin_datos.visible = False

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
        # Con texto, no solo color: vencida (aún abierta) distinta de abierta
        estado = {"ABIERTA": ("Abierta", AZUL, AZUL_SUAVE), "CONVERTIDA": ("Convertida", COLOR_COBRAR, "#E8F5E9"),
                  "ANULADA": ("Anulada", ft.Colors.WHITE, COLOR_BORRAR)}.get(c["estado"], (c["estado"].capitalize(), TINTA_SUAVE, "#EEF1F6"))
        if c["vencida"]:
            estado = ("Vencida", "#8A5A00", "#FFF4D6")
        acciones = [boton_icono(ft.Icons.PICTURE_AS_PDF, "Ver o reimprimir el PDF", lambda: ver_pdf(c))]
        if abierta:  # convertir y anular solo existen mientras se pueden usar
            acciones += [boton_icono(ft.Icons.POINT_OF_SALE, "Convertir en venta", lambda: convertir(c), COLOR_COBRAR),
                         boton_icono(ft.Icons.CANCEL_OUTLINED, "Anular", lambda: anular(c), COLOR_BORRAR)]
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(f"#{c['id_cotizacion']}", weight=ft.FontWeight.BOLD)),
            ft.DataCell(ft.Text(c["fecha"].strftime("%d/%m/%Y"))),
            ft.DataCell(ft.Text(c.get("cliente") or "Consumidor final", no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)),
            ft.DataCell(ft.Text(f"${float(c['total']):,.0f}".replace(",", "."), weight=ft.FontWeight.BOLD)),
            ft.DataCell(ft.Text(c["vigente_hasta"].strftime("%d/%m/%Y"))),
            ft.DataCell(etiqueta(*estado)),
            ft.DataCell(ft.Row(acciones, spacing=0)),
        ])

    paginas = Paginador(pagina, tabla, fila)

    def cargar():
        try:
            lista = cotizaciones_controller.listar(
                None if filtro_estado.value == "TODOS" else filtro_estado.value, campo_texto.value)
            paginas.mostrar(lista)
            sin_datos.visible = not lista
            contador.value = f"{len(lista)} cotizaciones"
        except Exception as err:
            print(f"Error al cargar las cotizaciones: {err}")
            contador.value = "No se pudieron cargar las cotizaciones (¿base de datos sin conexión?)."
            aviso(pagina, "No se pudieron cargar las cotizaciones.", "error")
        pagina.update()

    contenido = ft.Column([
        ft.Row([campo_texto, filtro_estado, boton_principal("Buscar", ft.Icons.SEARCH, lambda e: cargar())], spacing=12),
        ft.Row([contador, paginas.barra], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        marco_tabla(tabla, sin_datos),
    ], expand=True, spacing=12)
    return Seccion(contenido=contenido, al_mostrar=cargar)
