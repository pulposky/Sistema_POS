"""
Sección Facturas: consulta, vista de solo lectura y edición de ventas, compras y remisiones.

Tres estados dentro de la misma sección:
  - Lista con filtros (F5 recarga, F2 informe Excel). Tocar una fila abre el documento.
  - Solo lectura: total guardado (con envío y cupón en ventas web) y los botones
    Reimprimir (ventas), Editar y Anular. No hay botón de cobrar.
  - Anular, editar y reimprimir piden el permiso o la clave de un administrador (`contexto.exigir`).
    Las ventas de pedidos web no se editan.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace

import flet as ft

from controllers import ventasController as ventas_controller
from controllers.actualizarDocumentosController import actualizar_documento, cargar_documento
from models.facturasModel import LIMITE
from controllers.facturasController import (
    acciones_permitidas, anular_documento, filtrar_documentos, productos_a_elegir,
    vista_documento,
)
from models import bitacoraModel
from models.actualizarDocumentosModel import METODOS_PAGO
from ui.componentes import (
    Paginador, atajo, aviso, aviso_pdf, boton_icono, boton_principal, etiqueta, marco_tabla, panel, tabla as crear_tabla,
    vacio,
)
from ui.shell import Seccion, Contexto
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, COLOR_COBRAR, RADIO, TINTA, TINTA_SUAVE
from utils.InformeExcel import crear_informe_tabla
from utils.buscarCliente import buscar_cliente_view
from utils.buscarProducto import buscar_producto_view
from utils.buscarProveedor import buscar_proveedor_view
from utils.tablaDocumentos import COLUMNAS_DOCUMENTO, NUMERICAS_DOCUMENTO, fila_documento, textos_documento

_COLUMNAS_NORMAL = COLUMNAS_DOCUMENTO
_COLUMNAS_DETALLADO = ["N° Venta", "Fecha", "Cliente", "Usuario", "Producto", "Cantidad", "V. Unitario",
                       "Subtotal", "Notas"]
_NUMERICAS_DETALLADO = ("Cantidad", "V. Unitario", "Subtotal")
_NOMBRE_TIPO = {"VENTA": "Venta", "COMPRA": "Compra", "REMISION": "Remisión"}


def _dinero(valor):
    return f"${float(valor or 0):,.0f}".replace(",", ".")


def _cantidad(valor):
    valor = float(valor or 0)
    return str(int(valor)) if valor.is_integer() else f"{valor:.3f}".rstrip("0").rstrip(".")


def _texto_fecha(fecha):
    return fecha.strftime("%d/%m/%Y %H:%M") if hasattr(fecha, "strftime") else str(fecha)


def _linea_total(texto, valor):
    return ft.Row([ft.Text(texto, size=14, color=TINTA_SUAVE), ft.Text(valor, size=14, weight=ft.FontWeight.W_600)],
                  alignment=ft.MainAxisAlignment.SPACE_BETWEEN)


def _franja(icono, texto, color, fondo):
    return ft.Container(ft.Row([ft.Icon(icono, color=color, size=20), ft.Text(texto, color=color, weight=ft.FontWeight.W_600)],
                               spacing=8), bgcolor=fondo, border_radius=RADIO, padding=ft.Padding.symmetric(horizontal=16, vertical=10))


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
    campo_buscar = ft.TextField(label="Buscar por número o cliente/proveedor", prefix_icon=ft.Icons.SEARCH, dense=True,
                                expand=True, on_submit=lambda _: cargar())
    campo_usuario = ft.TextField(label="Usuario", width=170, dense=True, on_submit=lambda _: cargar())
    campo_producto = ft.TextField(label="Producto", width=240, dense=True, hint_text="Nombre del producto",
                                  on_submit=lambda _: cargar())
    tipo_filtro = ft.Dropdown(
        label="Tipo", width=190, value="TODOS", dense=True,
        options=[ft.dropdown.Option(t) for t in ("TODOS", "VENTA", "VENTAS DETALLADAS", "COMPRA", "REMISION")],
    )
    campo_inicio = ft.TextField(label="Desde", width=130, dense=True, hint_text="DD/MM/AAAA",
                                on_submit=lambda _: cargar())
    campo_fin = ft.TextField(label="Hasta", width=130, dense=True, hint_text="DD/MM/AAAA",
                             on_submit=lambda _: cargar())
    contador = ft.Text("", size=13, color=TINTA_SUAVE)
    tabla = crear_tabla(*_COLUMNAS_NORMAL, numericas=NUMERICAS_DOCUMENTO)
    sin_documentos = vacio(ft.Icons.SEARCH_OFF, "No hay documentos para mostrar", "Cambia los filtros o pulsa Limpiar.")
    sin_documentos.visible = False
    mas_filtros = ft.Row([campo_usuario, campo_producto], spacing=8, visible=False)
    boton_mas = ft.TextButton("Más filtros", icon=ft.Icons.TUNE, on_click=lambda _: alternar_mas())

    def alternar_mas():
        mas_filtros.visible = not mas_filtros.visible
        boton_mas.icon = ft.Icons.EXPAND_LESS if mas_filtros.visible else ft.Icons.TUNE
        pagina.update()

    def fila_detallada(d):
        textos = (str(d["numero"]), _texto_fecha(d.get("fecha")), str(d.get("tercero", "-")),
                  str(d.get("usuario", "-")), str(d.get("producto", "-")), _cantidad(d.get("cantidad", 0)),
                  f"${d.get('precio_unitario', 0):,.2f}", f"${d.get('subtotal', 0):,.2f}", str(d.get("notas", "-")))
        return ft.DataRow(color={ft.ControlState.HOVERED: AZUL_SUAVE},
                          cells=[ft.DataCell(ft.Text(t, weight=ft.FontWeight.BOLD if i == 0 else None))
                                 for i, t in enumerate(textos)])

    detallado = False  # lo que hay pintado, aunque después cambien el filtro
    documentos_vistos = []

    def hacer_fila(d):
        fila = fila_detallada(d) if detallado else fila_documento(d)
        tipo = "VENTA" if detallado else d["tipo"]
        fila.on_select_change = lambda _: abrir(tipo, d["numero"])
        return fila

    paginas = Paginador(pagina, tabla, hacer_fila)

    def pintar_lista(documentos):
        nonlocal detallado, documentos_vistos
        documentos = documentos_vistos = documentos or []
        detallado = tipo_filtro.value == "VENTAS DETALLADAS"
        columnas, numericas = (_COLUMNAS_DETALLADO, _NUMERICAS_DETALLADO) if detallado else (_COLUMNAS_NORMAL, NUMERICAS_DOCUMENTO)
        tabla.columns = [ft.DataColumn(ft.Text(c), numeric=c in numericas) for c in columnas]
        contador.value = f"{len(documentos)} {'líneas' if detallado else 'documentos'}"
        if len(documentos) >= LIMITE:
            contador.value = f"Los {LIMITE} más recientes. Usa las fechas o la búsqueda para ver los anteriores."
        sin_documentos.visible = not documentos
        paginas.mostrar(documentos)

    def consultar(limite=LIMITE):
        """Los documentos con los filtros de ahora (sin filtros, los más recientes)."""
        texto = (campo_buscar.value or "").strip()
        es_numero = texto.lstrip("#").isdigit()
        return filtrar_documentos(
            numero=texto.lstrip("#") if es_numero else "", tercero="" if es_numero else texto,
            usuario=campo_usuario.value, tipo=tipo_filtro.value, fecha_inicio=campo_inicio.value,
            fecha_fin=campo_fin.value, producto=campo_producto.value, limite=limite)

    def crear_informe():
        # Exporta TODO lo que cumple los filtros (sin el tope de la pantalla) con texto plano
        documentos = consultar(limite=None) if len(documentos_vistos) >= LIMITE else documentos_vistos
        if detallado:
            filas = [hacer_fila(d) for d in documentos]
        else:
            filas = [SimpleNamespace(cells=[SimpleNamespace(content=ft.Text(t)) for t in textos_documento(d)])
                     for d in documentos]
        crear_informe_tabla(pagina, SimpleNamespace(columns=tabla.columns, rows=filas))

    def cargar():
        """Muestra la lista con los filtros de ahora."""
        try:
            pintar_lista(consultar())
        except Exception as err:
            print(f"Error al cargar documentos: {err}")
            contador.value = "No se pudieron cargar los documentos"
            aviso(pagina, f"Error al cargar documentos: {err}", "error")
        mostrar(lista, "lista")

    def limpiar():
        for campo in (campo_buscar, campo_usuario, campo_inicio, campo_fin, campo_producto):
            campo.value = ""
        tipo_filtro.value = "TODOS"
        cargar()

    def rango(dias_atras):
        """Pone desde/hasta (hoy, lunes de esta semana o día 1 del mes) y recarga."""
        hoy = datetime.now()
        campo_inicio.value = (hoy - timedelta(days=dias_atras(hoy))).strftime("%d/%m/%Y")
        campo_fin.value = hoy.strftime("%d/%m/%Y")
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
        return ft.Row([campo, boton_icono(ft.Icons.CALENDAR_MONTH, titulo, lambda: abrir_calendario(campo, titulo))],
                      spacing=0, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def acceso(texto, dias_atras):
        return ft.OutlinedButton(texto, on_click=lambda _: rango(dias_atras))

    tipo_filtro.on_select = lambda _: cargar()
    lista = ft.Column([
        panel(ft.Column([
            ft.Row([campo_buscar, tipo_filtro, boton_mas, boton_principal("Buscar", ft.Icons.SEARCH, lambda _: cargar())],
                   spacing=12),
            ft.Row([con_calendario(campo_inicio, "Seleccionar fecha inicial"),
                    con_calendario(campo_fin, "Seleccionar fecha final"),
                    acceso("Hoy", lambda h: 0), acceso("Esta semana", lambda h: h.weekday()),
                    acceso("Este mes", lambda h: h.day - 1),
                    ft.TextButton("Limpiar", icon=ft.Icons.CLEAR, on_click=lambda _: limpiar())],
                   spacing=8, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            mas_filtros,
        ], spacing=8), padding=12),
        ft.Row([contador, ft.Container(expand=True), paginas.barra,
                ft.OutlinedButton("Recargar (F5)", icon=ft.Icons.REFRESH, on_click=lambda _: cargar()),
                ft.OutlinedButton("Exportar Excel (F2)", icon=ft.Icons.DOWNLOAD, on_click=lambda _: crear_informe())],
               spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        marco_tabla(tabla, sin_documentos),
        ft.Text("Toca una fila para abrir el documento.", size=12, color=TINTA_SUAVE),
    ], expand=True, spacing=12)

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
        tabla_lineas = crear_tabla(*columnas, numericas=("Cantidad", "Precio unitario", "Subtotal"))
        tabla_lineas.rows = [ft.DataRow(cells=[
            ft.DataCell(ft.Text(p.get("nombre", "Sin nombre"), weight=ft.FontWeight.W_600)),
            ft.DataCell(ft.Text(_cantidad(p.get("cantidad")))),
            *([ft.DataCell(ft.Text(_dinero(p.get("precio")))),
               ft.DataCell(ft.Text(_dinero(p.get("subtotal")), weight=ft.FontWeight.W_600))] if con_precio else [])])
            for p in doc["lineas"]]

        resumen = []
        if tipo == "REMISION":
            resumen.append(ft.Text("Remisión sin valor comercial", size=13, color=TINTA_SUAVE))
        else:
            if doc["envio"] or doc["descuento"]:
                resumen.append(_linea_total("Productos", _dinero(doc["suma"])))
                if doc["envio"]:
                    resumen.append(_linea_total("Envío", _dinero(doc["envio"])))
                if doc["descuento"]:
                    resumen.append(_linea_total("Cupón", f"-{_dinero(doc['descuento'])}"))
                resumen.append(ft.Divider(height=8, color=BORDE))
            resumen.append(ft.Row([ft.Text("Total", size=15, color=TINTA_SUAVE),
                                   ft.Text(_dinero(doc["total"]), size=32, weight=ft.FontWeight.BOLD, color=TINTA)],
                                  alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                  vertical_alignment=ft.CrossAxisAlignment.END))

        anulado = doc["estado"] != "ACTIVA"
        editar = ft.OutlinedButton("Editar (E)", icon=ft.Icons.EDIT, on_click=lambda _: pedir_edicion(),
                                   disabled=not permitido["editar"])
        reimprimir = ft.OutlinedButton("Reimprimir", icon=ft.Icons.PRINT, on_click=lambda _: pedir_reimpresion(),
                                       visible=tipo == "VENTA", disabled=not permitido["reimprimir"])
        # En ventas web queda activo para explicar el porqué; ya anulado no se puede volver a tocar
        anular = boton_principal("Anular", ft.Icons.BLOCK, lambda _: pedir_anulacion(), COLOR_BORRAR, disabled=anulado)

        nombre = _NOMBRE_TIPO[tipo]
        estado_ui = etiqueta("ANULADA", ft.Colors.WHITE, COLOR_BORRAR) if anulado else etiqueta("Activa", COLOR_COBRAR, "#E8F5E9")
        avisos = []
        if anulado:
            avisos.append(_franja(ft.Icons.BLOCK, "Este documento está anulado y no se puede modificar.", COLOR_BORRAR, "#FDECEC"))
        if doc["web"]:
            avisos.append(_franja(ft.Icons.SHOPPING_BAG, "Venta de pedido web: no se edita ni se anula desde el POS.",
                                  AZUL, AZUL_SUAVE))
        datos = [("Cliente" if tipo != "COMPRA" else "Proveedor", doc["tercero"]),
                 ("Cajero", doc["usuario"]), ("Fecha", _texto_fecha(doc["fecha"]))]
        if doc["metodo_pago"]:
            datos.append(("Método de pago", doc["metodo_pago"]))
        encabezado = panel(ft.Column([
            ft.Row([ft.Text(f"{nombre} #{numero}", size=24, weight=ft.FontWeight.BOLD, color=TINTA), estado_ui],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Column([ft.Text(k, size=12, color=TINTA_SUAVE), ft.Text(str(v), size=15, weight=ft.FontWeight.W_600)],
                              spacing=2, tight=True) for k, v in datos], spacing=40, wrap=True),
            *([ft.Text(f"Notas: {doc['notas']}", size=13, color=TINTA_SUAVE)] if doc["notas"] else []),
        ], spacing=12))
        mostrar(ft.Column([
            ft.Row([ft.OutlinedButton("Volver (Esc)", icon=ft.Icons.ARROW_BACK, on_click=lambda _: cargar()),
                    ft.Container(expand=True), reimprimir, editar, ft.VerticalDivider(width=24, color=BORDE), anular],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Column([*avisos, encabezado, panel(ft.Row([tabla_lineas]), padding=0),
                       ft.Row([ft.Container(expand=True), panel(ft.Column(resumen, spacing=4), width=340)])],
                      expand=True, scroll=ft.ScrollMode.AUTO, spacing=12),
        ], expand=True, spacing=12), "detalle")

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
        sin_tercero = "Consumidor final" if tipo == "VENTA" else "Sin cliente"  # compras siempre llevan proveedor

        fecha = ft.TextField(label="Fecha (DD/MM/AAAA HH:MM)", width=220, value=_texto_fecha(cab.get("fecha")))
        tercero = ft.TextField(label="Cliente / proveedor", width=260, read_only=True,
                               value=(elegido["tercero"] or {}).get("nombre") or ("" if tipo == "COMPRA" else sin_tercero))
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
        anterior = float(cab["total"]) if cab.get("total") is not None else sum(
            float(p["cantidad"]) * float(p["precio"] or 0) for p in productos)
        total = ft.Text("", size=32, weight=ft.FontWeight.BOLD, color=TINTA)
        diferencia = ft.Text("", size=13, weight=ft.FontWeight.W_600)
        con_precio = tipo != "REMISION"  # una celda con un campo oculto invalida toda la pantalla
        tabla_lineas = crear_tabla("ID", "Producto", "Cantidad", *(("Precio unitario", "Subtotal") if con_precio else ()), "",
                                   numericas=("Cantidad", "Precio unitario", "Subtotal"))
        sin_lineas = vacio(ft.Icons.REMOVE_SHOPPING_CART, "El documento no tiene líneas", "Agrega un producto para guardarlo.")

        def recalcular():
            valor = sum(float(p["cantidad"]) * float(p["precio"] or 0) for p in productos)
            sin_lineas.visible = not productos
            if tipo == "REMISION":
                total.value, total.size, diferencia.value = "Remisión sin valor comercial", 16, ""
                return
            total.value = _dinero(valor)
            cambio_total = valor - anterior
            diferencia.value = "Sin cambios" if round(cambio_total) == 0 else (
                f"{'Sube' if cambio_total > 0 else 'Baja'} {_dinero(abs(cambio_total))}")
            diferencia.color = TINTA_SUAVE if round(cambio_total) == 0 else (COLOR_BORRAR if cambio_total < 0 else COLOR_COBRAR)

        def pintar():
            tabla_lineas.rows.clear()
            for i, p in enumerate(productos):
                cantidad = ft.TextField(value=_cantidad(p.get("cantidad", 0)), width=100, dense=True)
                precio = ft.TextField(value=f"{float(p.get('precio', 0) or 0):.2f}", width=120, dense=True,
                                      visible=tipo != "REMISION")

                def aplicar(i=i, c=cantidad, pr=precio):
                    nueva = ventas_controller.numero_valido(c.value, 0)
                    nuevo_precio = 0 if tipo == "REMISION" else ventas_controller.numero_valido(pr.value)
                    if nueva is None or nuevo_precio is None or nuevo_precio < 0:
                        aviso(pagina, "Cantidad o precio inválido: la cantidad debe ser mayor que cero.", "error")
                        return
                    productos[i].update(cantidad=nueva, precio=nuevo_precio, subtotal=nueva * nuevo_precio)
                    pintar()
                    pagina.update()

                def quitar(i=i):
                    productos.pop(i)
                    pintar()
                    pagina.update()

                tabla_lineas.rows.append(ft.DataRow(cells=[
                    ft.DataCell(ft.Text(str(p.get("id", "-")), color=TINTA_SUAVE)),
                    ft.DataCell(ft.Text(p.get("nombre", "Sin nombre"), weight=ft.FontWeight.W_600)),
                    ft.DataCell(cantidad),
                    *([ft.DataCell(precio), ft.DataCell(ft.Text(_dinero(p.get("subtotal")), weight=ft.FontWeight.W_600))]
                      if con_precio else []),
                    ft.DataCell(ft.Row([boton_icono(ft.Icons.CHECK, "Aplicar línea", aplicar, AZUL),
                                        boton_icono(ft.Icons.DELETE_OUTLINE, "Quitar línea", quitar, COLOR_BORRAR)],
                                       tight=True)),
                ]))
            recalcular()

        def tercero_elegido(seleccionado):
            elegido["tercero"] = seleccionado
            tercero.value = seleccionado.get("nombre", "Sin nombre")
            pagina.update()

        def quitar_tercero(_=None):
            elegido["tercero"] = None
            tercero.value = sin_tercero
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
            if not tercero_doc and tipo == "COMPRA":  # ventas y remisiones pueden ir sin cliente
                aviso(pagina, "Seleccione un proveedor.", "error")
                return
            if not productos:
                aviso(pagina, "El documento necesita al menos una línea.", "error")
                return
            try:
                fecha_db = datetime.strptime(fecha.value.strip(), "%d/%m/%Y %H:%M").strftime("%Y-%m-%d %H:%M:%S")
                id_tercero = (tercero_doc.get("id_proveedor") if tipo == "COMPRA" else tercero_doc.get("id_cliente"))                     if tercero_doc else None
                if tercero_doc and not id_tercero:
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
        etiqueta_tipo = _NOMBRE_TIPO[tipo]
        agregar_producto = ft.OutlinedButton("Agregar producto", icon=ft.Icons.ADD, on_click=lambda _: abrir_dialogo(
            buscar_producto_view(pagina, agregar, mostrar_precio=tipo != "REMISION", usuario=usuario, exigir=contexto.exigir)))
        mostrar(ft.Column([
            ft.Row([ft.Text(f"Editando {etiqueta_tipo.lower()} #{numero}", size=24, weight=ft.FontWeight.BOLD, color=TINTA),
                    etiqueta("Edición", AZUL, AZUL_SUAVE), ft.Container(expand=True),
                    ft.OutlinedButton("Cancelar", icon=ft.Icons.CLOSE, on_click=lambda _: abrir(tipo, numero)),
                    boton_principal("Guardar cambios", ft.Icons.SAVE, guardar)],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Column([
                panel(ft.Column([
                    ft.Row([fecha, tercero, ft.OutlinedButton("Buscar cliente/proveedor", icon=ft.Icons.SEARCH,
                                                              on_click=buscar_tercero),
                            ft.TextButton(sin_tercero, icon=ft.Icons.PERSON_OFF_OUTLINED, on_click=quitar_tercero,
                                          visible=tipo != "COMPRA")],
                           wrap=True, spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Row([metodo_pago, recibido, cambio, tipo_remision], wrap=True, spacing=12),
                    notas], spacing=12)),
                ft.Row([ft.Text("Productos", size=16, weight=ft.FontWeight.BOLD, color=TINTA), agregar_producto],
                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                panel(ft.Column([ft.Row([tabla_lineas]), sin_lineas]), padding=0),
                ft.Row([ft.Container(expand=True), panel(ft.Column([
                    ft.Row([ft.Text("Total anterior", size=13, color=TINTA_SUAVE),
                            ft.Text(_dinero(anterior) if tipo != "REMISION" else "-", size=13, color=TINTA_SUAVE)],
                           alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.Text("Total nuevo", size=13, color=TINTA_SUAVE), total, diferencia],
                    spacing=4, horizontal_alignment=ft.CrossAxisAlignment.END), width=340)]),
            ], expand=True, scroll=ft.ScrollMode.AUTO, spacing=12),
        ], expand=True, spacing=12), "edicion")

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
        elif estado["vista"] == "detalle" and e.key == "E" and acciones_permitidas(estado["doc"])["editar"]:
            pedir_edicion()
        else:
            return False
        return True

    def al_entrar():
        if estado["vista"] != "edicion":  # no perder una edición sin guardar
            cargar()

    area.content = lista
    # La lista se recarga cada vez que se entra a la sección (ya montada)
    return Seccion(contenido=area, al_teclado=teclado, al_mostrar=al_entrar)
