"""
Sección Facturas: consulta, vista de solo lectura y edición de ventas, compras y remisiones.

Tres estados dentro de la misma sección:
  - Lista con filtros (F5 recarga, F2 informe Excel). Tocar una fila abre el documento.
  - Solo lectura: total guardado (con envío y cupón en ventas web) y los botones
    Reimprimir (ventas), Editar y Anular. No hay botón de cobrar.
  - Anular, editar y reimprimir piden el permiso o la clave de un administrador (`contexto.exigir`).
    Las ventas de pedidos web no se editan.
"""

from datetime import datetime
from types import SimpleNamespace

import flet as ft

from controllers import ventasController as ventas_controller
from controllers.actualizarDocumentosController import actualizar_documento, cargar_documento
from controllers.facturasController import (
    acciones_permitidas, anular_documento, filtrar_documentos, listar_documentos, productos_a_elegir,
    vista_documento,
)
from models import bitacoraModel
from models.actualizarDocumentosModel import METODOS_PAGO
from ui.componentes import Paginador, aviso, aviso_pdf, boton_accion
from ui.shell import Seccion, Contexto
from ui.tema import TINTA_SUAVE
from utils.InformeExcel import crear_informe_tabla
from utils.buscarCliente import buscar_cliente_view
from utils.buscarProducto import buscar_producto_view
from utils.buscarProveedor import buscar_proveedor_view
from utils.tablaDocumentos import fila_documento

_COLUMNAS_NORMAL = ["Tipo", "Número", "Fecha", "Cliente/Proveedor", "Usuario", "Total", "Productos", "Notas"]
_COLUMNAS_DETALLADO = ["N° Venta", "Fecha", "Cliente", "Usuario", "Producto", "Cantidad", "V. Unitario",
                       "Subtotal", "Notas"]


def _dinero(valor):
    return f"${float(valor or 0):,.0f}".replace(",", ".")


def _cantidad(valor):
    valor = float(valor or 0)
    return str(int(valor)) if valor.is_integer() else f"{valor:.3f}".rstrip("0").rstrip(".")


def _texto_fecha(fecha):
    return fecha.strftime("%d/%m/%Y %H:%M") if hasattr(fecha, "strftime") else str(fecha)


def facturas(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario
    area = ft.Container(expand=True)
    estado = {"vista": "lista", "doc": None}  # vista: lista | detalle | edicion

    def mostrar(contenido, vista):
        estado["vista"] = vista
        area.content = contenido
        pagina.update()

    # ================== LISTA ==================
    campo_numero = ft.TextField(label="Número", width=120)
    campo_tercero = ft.TextField(label="Cliente/Proveedor", width=200)
    campo_usuario = ft.TextField(label="Usuario", width=150)
    tipo_filtro = ft.Dropdown(
        label="Tipo", width=180, value="TODOS",
        options=[ft.dropdown.Option(t) for t in ("TODOS", "VENTA", "VENTAS DETALLADAS", "COMPRA", "REMISION")],
    )
    campo_inicio = ft.TextField(label="Fecha Inicio (DD/MM/YYYY)", width=180, hint_text="01/01/2024")
    campo_fin = ft.TextField(label="Fecha Fin (DD/MM/YYYY)", width=180, hint_text="31/12/2024")
    campo_producto = ft.TextField(label="Producto", width=200, hint_text="Buscar por nombre de producto")
    contador = ft.Text("Documentos encontrados: 0", size=15, weight="bold")
    tabla = ft.DataTable(columns=[ft.DataColumn(ft.Text(c)) for c in _COLUMNAS_NORMAL], rows=[], border_radius=10)

    def fila_detallada(d):
        return ft.DataRow(cells=[ft.DataCell(ft.Text(t)) for t in (
            str(d["numero"]), _texto_fecha(d.get("fecha")), str(d.get("tercero", "-")),
            str(d.get("usuario", "-")), str(d.get("producto", "-")), _cantidad(d.get("cantidad", 0)),
            f"${d.get('precio_unitario', 0):,.2f}", f"${d.get('subtotal', 0):,.2f}", str(d.get("notas", "-")),
        )])

    detallado = False  # lo que hay pintado, aunque después cambien el filtro

    def hacer_fila(d):
        fila = fila_detallada(d) if detallado else fila_documento(d)
        tipo = "VENTA" if detallado else d["tipo"]
        fila.on_select_change = lambda _: abrir(tipo, d["numero"])
        return fila

    paginas = Paginador(pagina, tabla, hacer_fila)

    def pintar_lista(documentos):
        nonlocal detallado
        documentos = documentos or []
        detallado = tipo_filtro.value == "VENTAS DETALLADAS"
        tabla.columns = [ft.DataColumn(ft.Text(c)) for c in (_COLUMNAS_DETALLADO if detallado else _COLUMNAS_NORMAL)]
        contador.value = f"{'Líneas encontradas' if detallado else 'Documentos encontrados'}: {len(documentos)}"
        paginas.mostrar(documentos)

    def crear_informe():
        # Exporta todo lo encontrado, no solo la página visible
        crear_informe_tabla(pagina, SimpleNamespace(columns=tabla.columns, rows=paginas.todas_las_filas()))

    def cargar():
        """Muestra la lista con los filtros de ahora (sin filtros llena con todo)."""
        try:
            if any((campo_numero.value, campo_tercero.value, campo_usuario.value, campo_inicio.value,
                    campo_fin.value, campo_producto.value)) or tipo_filtro.value != "TODOS":
                documentos = filtrar_documentos(
                    numero=campo_numero.value, tercero=campo_tercero.value, usuario=campo_usuario.value,
                    tipo=tipo_filtro.value, fecha_inicio=campo_inicio.value, fecha_fin=campo_fin.value,
                    producto=campo_producto.value)
            else:
                documentos = listar_documentos()
            pintar_lista(documentos)
        except Exception as err:
            print(f"Error al cargar documentos: {err}")
            contador.value = f"Error al cargar documentos: {err}"
        mostrar(lista, "lista")

    def limpiar():
        for campo in (campo_numero, campo_tercero, campo_usuario, campo_inicio, campo_fin, campo_producto):
            campo.value = ""
        tipo_filtro.value = "TODOS"
        cargar()

    def abrir_calendario(campo, titulo):
        def elegida(e):
            if e.control.value:
                campo.value = e.control.value.strftime("%d/%m/%Y")
                campo.update()

        inicial = datetime.now()
        if campo.value:
            try:
                inicial = datetime.strptime(campo.value, "%d/%m/%Y")
            except ValueError:
                pass
        pagina.show_dialog(ft.DatePicker(
            help_text=titulo, field_label_text="Fecha", field_hint_text="DD/MM/YYYY",
            cancel_text="Cancelar", confirm_text="Aceptar", first_date=datetime(2000, 1, 1),
            last_date=datetime(2100, 12, 31), current_date=datetime.now(), value=inicial, on_change=elegida))

    def con_calendario(campo, titulo):
        return ft.Row([campo, ft.IconButton(icon=ft.Icons.CALENDAR_MONTH, tooltip=titulo,
                                            on_click=lambda _: abrir_calendario(campo, titulo))],
                      spacing=0, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    tipo_filtro.on_change = lambda _: cargar()
    lista = ft.Container(expand=True, padding=20, content=ft.Column([
        ft.Row([ft.Text("Consulta de documentos", size=17, weight="bold"), contador],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Row([campo_numero, campo_tercero, campo_usuario, tipo_filtro], wrap=True, spacing=10),
        ft.Row([con_calendario(campo_inicio, "Seleccionar fecha inicio"),
                con_calendario(campo_fin, "Seleccionar fecha fin"), campo_producto,
                ft.Button("Buscar", on_click=lambda _: cargar()),
                ft.Button("Limpiar", on_click=lambda _: limpiar())], wrap=True, spacing=10),
        ft.Row([ft.Button("Recargar [F5]", on_click=lambda _: cargar()),
                ft.Button("Crear Informe [F2]", on_click=lambda _: crear_informe())], spacing=5),
        ft.Text("Toque una fila para abrir el documento.", size=12, italic=True),
        ft.Divider(),
        ft.Column([ft.Row([tabla], scroll=ft.ScrollMode.AUTO)], expand=True, scroll=ft.ScrollMode.AUTO),
        paginas.barra,
    ], expand=True, spacing=12))

    # ================== SOLO LECTURA ==================
    def abrir(tipo, numero):
        """Muestra el documento en solo lectura."""
        try:
            doc = vista_documento(tipo, numero)
        except Exception as err:
            print(f"Error al abrir el documento {tipo} {numero}: {err}")
            doc = None
        if not doc:
            aviso(pagina, "No se encontró el documento solicitado.", "error")
            return
        estado["doc"] = doc
        permitido = acciones_permitidas(doc)
        con_precio = tipo != "REMISION"

        columnas = ["Producto", "Cantidad"] + (["Precio unitario", "Subtotal"] if con_precio else [])
        filas = [ft.DataRow(cells=[ft.DataCell(ft.Text(t)) for t in (
            [p.get("nombre", "Sin nombre"), _cantidad(p.get("cantidad"))]
            + ([_dinero(p.get("precio")), _dinero(p.get("subtotal"))] if con_precio else []))])
            for p in doc["lineas"]]

        resumen = []
        if tipo == "REMISION":
            resumen.append(ft.Text("Remisión sin valor comercial"))
        else:
            if doc["envio"] or doc["descuento"]:
                resumen.append(ft.Text(f"Productos: {_dinero(doc['suma'])}"))
                if doc["envio"]:
                    resumen.append(ft.Text(f"Envío: {_dinero(doc['envio'])}"))
                if doc["descuento"]:
                    resumen.append(ft.Text(f"Cupón: -{_dinero(doc['descuento'])}"))
            resumen.append(ft.Text(f"Total: {_dinero(doc['total'])}", size=18, weight="bold"))

        editar = boton_accion("Editar", ft.Icons.EDIT, lambda _: pedir_edicion(), "E")
        reimprimir = boton_accion("Reimprimir", ft.Icons.PRINT, lambda _: pedir_reimpresion())
        anular = boton_accion("Anular", ft.Icons.BLOCK, lambda _: pedir_anulacion(), tipo="borrar")
        editar.disabled = not permitido["editar"]
        reimprimir.visible = tipo == "VENTA"
        reimprimir.disabled = not permitido["reimprimir"]
        anular.disabled = doc["estado"] != "ACTIVA"  # en ventas web queda activo para explicar el porqué

        etiqueta = {"VENTA": "Venta", "COMPRA": "Compra", "REMISION": "Remisión"}[tipo]
        avisos = []
        if doc["estado"] != "ACTIVA":
            avisos.append(ft.Text("DOCUMENTO ANULADO", color=ft.Colors.RED, weight="bold"))
        if doc["web"]:
            avisos.append(ft.Text("Venta de pedido web: no se edita ni se anula desde el POS.", italic=True))
        datos = [f"Fecha: {_texto_fecha(doc['fecha'])}", f"Cliente/Proveedor: {doc['tercero']}",
                 f"Usuario: {doc['usuario']}"]
        if doc["metodo_pago"]:
            datos.append(f"Método de pago: {doc['metodo_pago']}")
        if doc["notas"]:
            datos.append(f"Notas: {doc['notas']}")
        mostrar(ft.Container(expand=True, padding=20, content=ft.Column([
            ft.Row([ft.Text(f"{etiqueta} #{numero}", size=20, weight="bold"),
                    ft.Button("Volver a la lista", icon=ft.Icons.ARROW_BACK, on_click=lambda _: cargar())],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            *avisos,
            *[ft.Text(t) for t in datos],
            ft.Row([reimprimir, editar, anular], spacing=10, wrap=True),
            ft.Divider(),
            ft.Column([ft.Row([ft.DataTable(columns=[ft.DataColumn(ft.Text(c)) for c in columnas], rows=filas)],
                              scroll=ft.ScrollMode.AUTO)], expand=True, scroll=ft.ScrollMode.AUTO),
            *resumen,
        ], expand=True, spacing=8)), "detalle")

    def pedir_reimpresion():
        doc = estado["doc"]
        contexto.exigir("reimprimir", lambda admin, _: reimprimir_doc(admin))

    def reimprimir_doc(admin=None):
        doc = estado["doc"]
        try:
            impreso, ruta = ventas_controller.imprimir_o_ofrecer_pdf(doc["numero"], usuario, es_copia=True)
        except Exception as err:
            print(f"Error al reimprimir {doc['numero']}: {err}")
            impreso, ruta = False, None
        if impreso or ruta:
            bitacoraModel.registrar(usuario.get("id_usuario"), "reimprimir", f"VENTA #{doc['numero']}",
                                    id_autoriza=(admin or {}).get("id_usuario"))
        if impreso:
            aviso(pagina, "Ticket enviado a la impresora.", "exito")
        elif ruta:
            aviso_pdf(pagina, "No se pudo imprimir.", ruta)
        else:
            aviso(pagina, "No se pudo imprimir ni generar el PDF.", "error")

    def pedir_anulacion():
        doc = estado["doc"]
        if not acciones_permitidas(doc)["anular"]:
            aviso(pagina, "Las ventas de pedidos web no se anulan desde el POS.", "error")
            return
        es_venta = doc["tipo"] == "VENTA"
        casillas = [ft.Checkbox(label=f"{p['nombre']} ({p['cantidad']:g})", value=True, data=p["id"])
                    for p in productos_a_elegir(doc["lineas"])]
        por_producto = ft.Column(casillas, visible=False)

        def nota(texto):
            return ft.Container(ft.Text(texto, size=12, color=TINTA_SUAVE), padding=ft.Padding.only(left=40, bottom=6))

        opcion = ft.RadioGroup(value="todo", content=ft.Column([
            ft.Radio(value="todo", label="Devolver todo al inventario"), nota("El producto volvió en buen estado."),
            ft.Radio(value="nada", label="No devolver"), nota("El producto no volvió o está dañado."),
            ft.Radio(value="elegir", label="Elegir por producto"),
        ], spacing=2), on_change=lambda e: (setattr(por_producto, "visible", e.control.value == "elegir"), pagina.update()))

        def a_devolver():
            if opcion.value == "nada":
                return []
            return [c.data for c in casillas if opcion.value == "todo" or c.value]

        def anular(admin, motivo):
            try:
                anular_documento(doc["tipo"], doc["numero"], usuario, admin, motivo,
                                 a_devolver() if es_venta else None)
                aviso(pagina, "Documento anulado.", "exito")
            except (PermissionError, ValueError, RuntimeError) as err:
                aviso(pagina, str(err), "error")
            except Exception as err:
                print(f"Error al anular {doc['tipo']} {doc['numero']}: {err}")
                aviso(pagina, "No se pudo anular el documento.", "error")
            abrir(doc["tipo"], doc["numero"])

        contexto.exigir("anular_editar", anular, motivo=True,
                        extra=ft.Column([opcion, por_producto], tight=True) if es_venta else None)

    def pedir_edicion():
        doc = estado["doc"]
        if not acciones_permitidas(doc)["editar"]:
            return
        contexto.exigir("anular_editar", lambda admin, _: editar(doc["tipo"], doc["numero"], admin))

    # ================== EDICIÓN ==================
    def editar(tipo, numero, admin=None):
        """Formulario de edición del documento (mismos campos y reglas de la antigua pantalla)."""
        try:
            datos = cargar_documento(tipo, numero)
        except Exception as err:
            print(f"Error al cargar para editar {tipo} {numero}: {err}")
            datos = None
        cab = datos["cabecera"] if datos else {}
        if not datos or cab.get("estado") != "ACTIVA":
            aviso(pagina, "No se pudo cargar el documento para editarlo.", "error")
            return

        productos = [dict(p) for p in datos["productos"]]
        for p in productos:
            p["precio"] = 0 if tipo == "REMISION" else float(p.get("precio", 0) or 0)
            p["subtotal"] = float(p.get("cantidad", 0)) * p["precio"]
        elegido = {"tercero": datos.get("tercero")}

        fecha = ft.TextField(label="Fecha (DD/MM/AAAA HH:MM)", width=220, value=_texto_fecha(cab.get("fecha")))
        tercero = ft.TextField(label="Cliente / proveedor", width=260, read_only=True,
                               value=(elegido["tercero"] or {}).get("nombre", ""))
        metodo_actual = cab.get("metodo_pago", "") or ""
        # Lista fija; un método viejo se conserva como opción para poder seguir editando la venta
        metodo_pago = ft.Dropdown(label="Método de pago", width=180, value=metodo_actual or None,
                                  visible=tipo == "VENTA",
                                  options=[ft.dropdown.Option(m) for m in
                                           ((metodo_actual,) if metodo_actual and metodo_actual not in METODOS_PAGO else ())
                                           + METODOS_PAGO])
        recibido = ft.TextField(label="Dinero recibido", width=150, visible=tipo == "VENTA",
                                value=str(cab.get("dinero_recibido", 0) or 0))
        cambio = ft.TextField(label="Cambio", width=120, visible=tipo == "VENTA",
                              value=str(cab.get("cambio", 0) or 0))
        tipo_remision = ft.TextField(label="Tipo de remisión", width=260, visible=tipo == "REMISION",
                                     value=cab.get("tipo_remision", "") or "")
        notas = ft.TextField(label="Notas", width=400, multiline=True, min_lines=1, max_lines=2,
                             value=cab.get("notas", "") or "")
        total = ft.Text("", size=16, weight="bold")
        tabla_lineas = ft.DataTable(columns=[ft.DataColumn(ft.Text(c)) for c in
                                             ("ID", "Producto", "Cantidad", "Precio unitario", "Subtotal", "Acción")],
                                    rows=[], border_radius=10)

        def recalcular():
            valor = sum(float(p["cantidad"]) * float(p["precio"] or 0) for p in productos)
            total.value = "Remisión sin valor comercial" if tipo == "REMISION" else f"Total: ${valor:,.2f}"

        def pintar():
            tabla_lineas.rows.clear()
            for i, p in enumerate(productos):
                cantidad = ft.TextField(value=_cantidad(p.get("cantidad", 0)), width=100, dense=True)
                precio = ft.TextField(value=f"{float(p.get('precio', 0) or 0):.2f}", width=120, dense=True,
                                      visible=tipo != "REMISION")

                def aplicar(_, i=i, c=cantidad, pr=precio):
                    nueva = ventas_controller.numero_valido(c.value, 0)
                    nuevo_precio = 0 if tipo == "REMISION" else ventas_controller.numero_valido(pr.value)
                    if nueva is None or nuevo_precio is None or nuevo_precio < 0:
                        aviso(pagina, "Cantidad o precio inválido: la cantidad debe ser mayor que cero.", "error")
                        return
                    productos[i].update(cantidad=nueva, precio=nuevo_precio, subtotal=nueva * nuevo_precio)
                    pintar()
                    pagina.update()

                def quitar(_, i=i):
                    productos.pop(i)
                    pintar()
                    pagina.update()

                tabla_lineas.rows.append(ft.DataRow(cells=[
                    ft.DataCell(ft.Text(str(p.get("id", "-")))),
                    ft.DataCell(ft.Text(p.get("nombre", "Sin nombre"))),
                    ft.DataCell(cantidad), ft.DataCell(precio),
                    ft.DataCell(ft.Text(f"${float(p.get('subtotal', 0) or 0):,.2f}")),
                    ft.DataCell(ft.Row([
                        ft.IconButton(icon=ft.Icons.SAVE, tooltip="Aplicar línea", on_click=aplicar),
                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, tooltip="Quitar línea", on_click=quitar),
                    ], tight=True)),
                ]))
            recalcular()

        def tercero_elegido(seleccionado):
            elegido["tercero"] = seleccionado
            tercero.value = seleccionado.get("nombre", "Sin nombre")
            pagina.update()

        def abrir_dialogo(dialogo):
            pagina.overlay.append(dialogo)
            dialogo.open = True
            pagina.update()

        def buscar_tercero(_=None):
            abrir_dialogo((buscar_proveedor_view if tipo == "COMPRA" else buscar_cliente_view)(
                pagina, tercero_elegido))

        def agregar(seleccionado):
            p = dict(seleccionado)
            p["id"] = p.get("id") or p.get("id_producto")
            p["cantidad"] = float(p.get("cantidad", 1) or 1)
            p["precio"] = 0 if tipo == "REMISION" else float(p.get("precio", 0) or 0)
            p["subtotal"] = p["cantidad"] * p["precio"]
            productos.append(p)
            pintar()
            pagina.update()

        def guardar(_=None):
            tercero_doc = elegido["tercero"]
            if not tercero_doc:
                aviso(pagina, "Seleccione un cliente o proveedor.", "error")
                return
            if not productos:
                aviso(pagina, "El documento necesita al menos una línea.", "error")
                return
            try:
                fecha_db = datetime.strptime(fecha.value.strip(), "%d/%m/%Y %H:%M").strftime("%Y-%m-%d %H:%M:%S")
                id_tercero = tercero_doc.get("id_proveedor") if tipo == "COMPRA" else tercero_doc.get("id_cliente")
                if not id_tercero:
                    raise ValueError("El tercero seleccionado no es válido.")
                cabecera = {"fecha": fecha_db, "id_tercero": id_tercero, "notas": notas.value or ""}
                if tipo == "VENTA":
                    entregado = ventas_controller.numero_valido(recibido.value, -1)
                    devuelto = ventas_controller.numero_valido(cambio.value, -1)
                    if entregado is None or devuelto is None:
                        raise ValueError("Dinero recibido o cambio inválido.")
                    cabecera.update(metodo_pago=(metodo_pago.value or "").strip(), dinero_recibido=entregado,
                                    cambio=devuelto)
                elif tipo == "REMISION":
                    cabecera["tipo_remision"] = tipo_remision.value.strip()
            except ValueError as error:
                aviso(pagina, str(error).replace("time data", "Fecha inválida:"), "error")
                return
            try:
                correcto, mensaje = actualizar_documento(tipo, numero, cabecera, productos)
            except Exception as err:
                print(f"Error al guardar {tipo} {numero}: {err}")
                correcto, mensaje = False, "No se pudo guardar el documento."
            aviso(pagina, mensaje, "exito" if correcto else "error")
            if correcto:
                bitacoraModel.registrar(usuario.get("id_usuario"), "editar_factura", f"{tipo} #{numero}",
                                        id_autoriza=(admin or {}).get("id_usuario"))
                abrir(tipo, numero)  # vuelve a solo lectura con lo guardado

        pintar()
        mostrar(ft.Container(expand=True, padding=20, content=ft.Column([
            ft.Row([ft.Text(f"Editando {tipo.lower()} #{numero}", size=20, weight="bold"),
                    ft.Button("Cancelar", icon=ft.Icons.CLOSE, on_click=lambda _: abrir(tipo, numero))],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row([fecha, tercero, ft.Button("Buscar cliente/proveedor", on_click=buscar_tercero)], wrap=True),
            ft.Row([metodo_pago, recibido, cambio, tipo_remision], wrap=True),
            notas,
            ft.Row([ft.Button("Agregar producto", icon=ft.Icons.ADD, on_click=lambda _: abrir_dialogo(
                        buscar_producto_view(pagina, agregar, mostrar_precio=tipo != "REMISION",
                                             usuario=usuario, exigir=contexto.exigir))),
                    ft.Button("Guardar actualización", icon=ft.Icons.SAVE, on_click=guardar), total]),
            ft.Column([ft.Row([tabla_lineas], scroll=ft.ScrollMode.AUTO)], expand=True, scroll=ft.ScrollMode.AUTO),
        ], expand=True, spacing=12, scroll=ft.ScrollMode.AUTO)), "edicion")

    # ================== TECLADO ==================
    def teclado(e) -> bool:
        if e.ctrl or e.alt or e.shift or getattr(e, "meta", False):
            return False
        if estado["vista"] == "lista" and e.key == "F5":
            cargar()
        elif estado["vista"] == "lista" and e.key == "F2":
            crear_informe()
        elif estado["vista"] == "detalle" and e.key == "Escape":
            cargar()
        else:
            return False
        return True

    def al_entrar():
        if estado["vista"] != "edicion":  # no perder una edición sin guardar
            cargar()

    area.content = lista
    # La lista se recarga cada vez que se entra a la sección (ya montada)
    return Seccion(contenido=area, al_teclado=teclado, al_mostrar=al_entrar)
