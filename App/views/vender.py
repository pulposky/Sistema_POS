"""
Sección Vender: la pantalla de caja.

- Buscador grande arriba (nombre o código). Enter busca; si el texto es
  exactamente el código de un producto (lector de barras) lo agrega directo.
- Tabla de líneas: cantidad y descuento editables (Enter o salir del campo),
  presentación en desplegable, quitar línea.
- Ventas en espera (F4): la venta actual se aparta en una pestaña y se empieza
  otra; tocar la pestaña la retoma. Viven solo en memoria.
- Panel derecho: cliente, subtotal, descuento, total, "Cotizando" y Cobrar (F2).
  Con "Cotizando" encendido (por documento) no se pide autorización de stock al armar
  la venta; al cobrar se piden las que falten, línea por línea.
- Una cotización convertida llega por al_recibir y se carga como venta actual
  (la que hubiera se aparta en espera).

Atajos: F1 cliente, F2 cobrar, F3 buscar producto, F4 poner en espera,
F5 borrar venta, F6/F7 Facturas, F8 crear producto/cliente, F9 pedidos web,
F12 guardar como cotización.
La consulta de facturas viejas vive en la sección Facturas, no aquí.
"""

import flet as ft

from controllers import cotizacionesController as cotizaciones_controller
from controllers import ventasController as ventas_controller
from controllers.esperaController import DocumentosEnEspera
from models import cajaModel
from models.ventasModel import buscar_producto as buscar_productos_bd
from ui.componentes import aviso, aviso_pdf, boton_principal, confirmar, etiqueta, tabla as tabla_base
from ui.componentes import celda_editable as celda_comun
from ui.shell import Seccion, Contexto
from ui.tema import AZUL, BORDE, COLOR_BORRAR, COLOR_COBRAR, TINTA, TINTA_SUAVE
from views import documento as doc_ui
from utils.buscarCliente import buscar_cliente_view
from utils.buscarProducto import buscar_producto_view
from utils.cajaDialogos import cerrar_caja, revisar_caja
from utils.crearP_C import Crear
from utils import generarFactura, pdfCotizacion
from utils.metodoPago import metodo_pago_view


def _venta_nueva() -> dict:
    return {"productos": [], "cliente": None, "cotizando": False}


def _abrir_dialogo(pagina, dialogo):
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()


def vender(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario
    # Nunca guardar espera.actual en una variable: poner_en_espera/retomar lo cambian
    espera = DocumentosEnEspera(_venta_nueva)

    # ---------------- CONTROLES ----------------
    buscador = ft.TextField(
        hint_text="Escribe el nombre o escanea el código y presiona Enter",
        prefix_icon=ft.Icons.SEARCH,
        text_size=20,
        autofocus=True,
        expand=True,
        height=56,
        data="buscador",
        on_submit=lambda e: buscar_desde_buscador(),
    )
    pestanas = ft.Row(wrap=True, spacing=8, visible=False, data="pestanas")
    nombre_cliente = ft.Text("Consumidor final", size=15, weight=ft.FontWeight.BOLD, color=TINTA, max_lines=1,
                             overflow=ft.TextOverflow.ELLIPSIS)
    texto_productos = ft.Text("0", size=14, color=TINTA)
    texto_subtotal = ft.Text("$0.00", size=14, color=TINTA)
    texto_descuento = ft.Text("$0.00", size=14, color=TINTA)
    texto_total = ft.Text("$0.00", size=40, weight=ft.FontWeight.BOLD, color=TINTA, text_align=ft.TextAlign.RIGHT)
    cotizando = ft.Switch(label="Cotizando", on_change=lambda e: cambiar_cotizando(e.control.value))
    sin_lineas = doc_ui.carrito_vacio(
        "La venta está vacía", "Escribe o escanea un producto arriba y presiona Enter; F3 abre la búsqueda completa.")

    tabla = tabla_base("Producto", "Cantidad", "Presentación", "Precio", "Descuento %", "Subtotal", "",
                       numericas=("Precio", "Descuento %", "Subtotal"), data="tabla")

    # ---------------- PINTAR ----------------
    async def enfocar_buscador():
        if hay_dialogo_abierto():  # con la clave de admin abierta, lo que se teclee no puede ir al buscador
            return
        try:
            await buscador.focus()
        except RuntimeError:
            pass  # la sección ya no está en la página

    def celda_precio(producto):
        # Con oferta vigente: precio original tachado, precio final y el % de descuento
        precio_final = float(producto.get("precio", 0))
        original = float(producto.get("precio_original", precio_final))
        if not (producto.get("es_oferta") and original > precio_final):
            return doc_ui.celda_dinero(precio_final)
        return ft.DataCell(ft.Row([
            etiqueta(f"-{producto.get('descuento_oferta', 0):.0f}%", ft.Colors.WHITE, COLOR_BORRAR),
            ft.Column([
                ft.Text(f"${original:,.2f}", size=12, color=TINTA_SUAVE,
                        style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH)),
                ft.Text(f"${precio_final:,.2f}", size=14, weight=ft.FontWeight.BOLD, color=COLOR_BORRAR),
            ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def celda_presentacion(producto):
        opciones = producto.get("presentaciones") or []
        if len(opciones) < 2:
            return ft.DataCell(ft.Text(str(producto.get("unidad", "UND")), size=14, color=TINTA_SUAVE))

        def al_cambiar(e):
            def aplicar():
                ventas_controller.cambiar_presentacion(producto, int(e.control.value))
                pintar()
            pedir_stock(producto, producto["cantidad"], int(e.control.value), aplicar)

        return ft.DataCell(ft.Dropdown(
            value=str(producto.get("factor", 1)),
            options=[ft.dropdown.Option(key=str(o["factor"]), text=o["nombre"]) for o in opciones],
            width=150, dense=True, on_select=al_cambiar,
        ))

    def despues_de_editar():
        pintar()
        pagina.run_task(enfocar_buscador)  # siguiente producto

    def celda_editable(producto, valor, aplicar, minimo_exclusivo):
        celda = celda_comun(pagina, producto, valor, aplicar, minimo_exclusivo, despues_de_editar)
        celda.content.width, celda.content.text_align = 72, ft.TextAlign.RIGHT
        return celda

    def otras_unidades(linea):
        """Unidades (en mínima) sin autorizar del mismo producto en las demás líneas del carrito."""
        return ventas_controller.otras_unidades_sin_autorizar(linea, espera.actual["productos"])

    def pedir_stock(linea, cantidad, factor, al_ok, forzar=False):
        """Si pasa el stock pide autorización y motivo; si se cancela no llama a al_ok.
        Sin pedirla, quita la marca anterior cuando ya cabe en el stock.
        Cotizando no pide nada, salvo con forzar (al cobrar)."""
        if espera.actual.get("cotizando") and not forzar:
            al_ok()
            return
        otras = otras_unidades(linea)
        candidata = dict(linea, factor=factor)
        if not ventas_controller.necesita_autorizacion_stock(candidata, cantidad, otras):
            al_ok()
            ventas_controller.quitar_marca_stock_si_alcanza(linea, otras)
            return

        def autorizado(admin, motivo):
            linea.update(sin_stock_autorizado=True, motivo=motivo, unidades_autorizadas=float(cantidad) * factor,
                         id_autoriza_stock=admin.get("id_usuario") if admin else None)
            al_ok()

        contexto.exigir("vender_sin_stock", autorizado, motivo=True,
                        extra=ft.Text(f"{linea.get('nombre')}: stock {linea.get('stock')}, "
                                      f"vende {float(cantidad) * factor + otras:g}."))

    def cambiar_cantidad(linea, nueva):
        def aplicar():
            ventas_controller.actualizar_cantidad_producto(linea, nueva)
            pintar()
        pedir_stock(linea, nueva, float(linea.get("factor") or 1), aplicar)

    def cambiar_descuento(linea, nuevo):
        nuevo = max(0, min(100, nuevo))
        if not ventas_controller.necesita_autorizacion_descuento(usuario, nuevo, linea):
            ventas_controller.actualizar_descuento_producto(linea, nuevo)
            return

        def autorizado(admin, _):
            linea.update(descuento_autorizado=nuevo, id_autoriza_descuento=admin.get("id_usuario") if admin else None)
            ventas_controller.actualizar_descuento_producto(linea, nuevo)
            pintar()

        # Por encima del tope siempre decide un admin (con "descuentos" el cajero se autorizaría solo).
        contexto.exigir("admin", autorizado, detalle=f"{linea.get('nombre')} al {nuevo:g}%")

    def celda_nombre(producto):
        restante = ventas_controller.obtener_stock_restante(producto)
        falta = f"Sin stock: faltan {ventas_controller.formatear_stock(-restante)}" if restante < 0 else None
        return doc_ui.celda_producto(producto.get("nombre", "Sin nombre"),
                                     str(producto.get("codigo") or producto.get("id", "-")), falta)

    def cambiar_cotizando(valor):
        espera.actual.update(cotizando=valor)
        nota_cotizando.visible = valor
        pagina.update()

    def total_de(doc):
        return ventas_controller.calcular_total(doc["productos"])

    def pintar():
        """Redibuja tabla, pestañas y resumen desde espera.actual."""
        venta = espera.actual
        tabla.rows = [
            ft.DataRow(cells=[
                celda_nombre(p),
                doc_ui.celda_cantidad(pagina, p, ventas_controller.formatear_cantidad(p["cantidad"]),
                                      cambiar_cantidad, despues_de_editar),
                celda_presentacion(p),
                celda_precio(p),
                celda_editable(p, f"{float(p.get('descuento', 0)):g}", cambiar_descuento, None),
                doc_ui.celda_dinero(p.get("subtotal", 0), fuerte=True),
                doc_ui.celda_quitar(lambda i=i: quitar_linea(i)),
            ])
            for i, p in enumerate(venta["productos"])
        ]
        sin_lineas.visible = not venta["productos"]

        cliente = venta["cliente"]
        cotizando.value = bool(venta.get("cotizando"))
        nombre_cliente.value = (f"{cliente.get('nombre', 'Sin nombre')} - {cliente.get('rol', 'Sin rol')}"
                                if cliente else "Consumidor final")

        resumen = ventas_controller.calcular_resumen_venta(venta["productos"])
        texto_productos.value = str(len(venta["productos"]))
        texto_subtotal.value = f"${resumen['subtotal']:,.2f}"
        texto_descuento.value = f"${resumen['descuento']:,.2f}"
        texto_total.value = f"${resumen['total']:,.2f}"
        nota_cotizando.visible = cotizando.value

        pestanas.controls = [doc_ui.pestana(
            "Venta actual", f"{len(venta['productos'])} productos · ${resumen['total']:,.0f}",
            ft.Icons.POINT_OF_SALE, True, lambda e: None)] + [
            doc_ui.pestana(
                f"Espera {i + 1}: {(doc['cliente'] or {}).get('nombre', 'Consumidor final')}",
                f"${total_de(doc):,.0f} · desde las {doc_ui.hora_en_espera(doc)}",
                ft.Icons.PAUSE_CIRCLE_OUTLINE, False, lambda e, i=i: retomar(i))
            for i, doc in enumerate(espera.en_espera)
        ]
        pestanas.visible = espera.cuantos_en_espera() > 0
        pagina.update()

    # ---------------- LÍNEAS ----------------
    def agregar_producto(producto):
        productos = espera.actual["productos"]
        id_producto = producto.get("id_producto") or producto.get("id")
        # La cantidad cuenta lo que ya hay de ese producto en el carrito
        otras = sum(
            float(p["cantidad"]) * float(p.get("factor") or 1) for p in productos
            if (p.get("id_producto") or p.get("id")) == id_producto)

        def agregar(marca=None):
            ventas_controller.agregar_producto_a_venta(productos, producto).update(marca or {})
            pintar()
            pagina.run_task(enfocar_buscador)  # también después de pedir la autorización

        total = float(producto.get("cantidad", 1)) + otras
        if (espera.actual.get("cotizando")
                or not ventas_controller.necesita_autorizacion_stock(producto, producto.get("cantidad", 1), otras)):
            agregar()
            return

        def autorizado(admin, motivo):
            agregar(dict(sin_stock_autorizado=True, motivo=motivo, unidades_autorizadas=float(producto.get("cantidad", 1)),
                         id_autoriza_stock=admin.get("id_usuario") if admin else None))

        contexto.exigir("vender_sin_stock", autorizado, motivo=True,
                        extra=ft.Text(f"{producto.get('nombre')}: stock {producto.get('stock')}, vende {total:g}."))

    def quitar_linea(indice):
        ventas_controller.quitar_producto_de_venta(espera.actual["productos"], indice)
        pintar()

    def buscar_desde_buscador():
        texto = (buscador.value or "").strip()
        if not texto:
            buscar_producto()
            return
        try:
            encontrados = buscar_productos_bd(texto)
        except Exception as err:
            print(f"Error buscando producto: {err}")
            aviso(pagina, "No se pudo buscar el producto.", "error")
            return
        exacto = ventas_controller.producto_por_codigo_exacto(texto, encontrados)
        buscador.value = ""
        if exacto:
            # Igual que el diálogo con cantidad 1
            producto = dict(exacto, cantidad=1, subtotal=float(exacto.get("precio", 0)))
            producto.setdefault("id", producto.get("id_producto"))
            agregar_producto(producto)
            pagina.run_task(enfocar_buscador)
        elif encontrados:
            _abrir_dialogo(pagina, buscar_producto_view(pagina, agregar_producto, texto_inicial=texto,
                                                       usuario=usuario, exigir=contexto.exigir))
        else:
            aviso(pagina, f"No hay productos con «{texto}».", "info")
            pagina.run_task(enfocar_buscador)

    def buscar_producto():
        _abrir_dialogo(pagina, buscar_producto_view(pagina, agregar_producto, usuario=usuario, exigir=contexto.exigir))

    # ---------------- CLIENTE ----------------
    def seleccionar_cliente(cliente):
        espera.actual["cliente"] = cliente
        pintar()

    def buscar_cliente():
        _abrir_dialogo(pagina, buscar_cliente_view(pagina, seleccionar_cliente))

    # ---------------- VENTAS EN ESPERA ----------------
    def poner_en_espera():
        if not espera.actual["productos"]:
            aviso(pagina, "La venta está vacía: no hay nada que poner en espera.", "info")
            return
        espera.poner_en_espera()
        pintar()
        aviso(pagina, f"Venta en espera. Tienes {espera.cuantos_en_espera()} en espera.", "info")
        pagina.run_task(enfocar_buscador)

    def retomar(indice):
        espera.retomar(indice)
        pintar()

    def borrar_venta():
        if not espera.actual["productos"] and not espera.actual["cliente"]:
            return

        def respuesta(si):
            if si:
                espera.terminar_actual()
                pintar()
                aviso(pagina, "Venta borrada.", "info")

        confirmar(pagina, "¿Deseas borrar la venta actual?", respuesta)

    # ---------------- COBRAR ----------------
    def esta_abierta(doc):
        return espera.actual is doc or any(d is doc for d in espera.en_espera)

    def cerrar_venta(doc):
        """Saca de la pantalla (o de la espera) la venta que se acaba de guardar."""
        if espera.actual is doc:
            espera.terminar_actual()
        else:
            espera.quitar(doc)

    def guardar_venta(doc, pago):
        # El diálogo de pago puede llamar dos veces: una venta ya cerrada o en curso no se cobra otra vez
        if doc.get("guardando") or not esta_abierta(doc):
            return
        doc["guardando"] = True
        try:
            resultado = ventas_controller.confirmar_factura(
                pago=pago, productos=doc["productos"], cliente=doc["cliente"], usuario=usuario,
            )
        except Exception as err:
            # El diálogo de pago solo lo imprimiría en consola: el cajero debe verlo
            print(f"Error al guardar la venta: {err}")
            doc["guardando"] = False
            aviso(pagina, "No fue posible guardar la venta (¿base de datos sin conexión?). "
                          "La venta sigue abierta.", "error")
            return
        if not resultado:
            doc["guardando"] = False
            # La venta sigue abierta para corregirla (p. ej. otra venta se llevó el stock)
            motivo = ventas_controller.ultimo_error_venta()
            aviso(pagina, f"No se guardó la venta. {motivo}" if motivo
                  else "No fue posible guardar la venta.", "error")
            return
        cerrar_venta(doc)
        pintar()
        numero = resultado["id_factura"]
        ruta = resultado.get("ruta_pdf")
        if resultado.get("impreso") and ruta:
            aviso(pagina, f"Venta #{numero} guardada.", "exito")
        elif resultado.get("impreso"):
            aviso(pagina, f"Venta #{numero} guardada, pero no se pudo generar el PDF.", "info")
        elif ruta:
            aviso_pdf(pagina, f"Venta #{numero} guardada, pero el ticket no se imprimió.", ruta)
        else:
            aviso(pagina, f"Venta #{numero} guardada, pero no se pudo imprimir ni generar el PDF.", "error")
        pagina.run_task(enfocar_buscador)

    dialogo_pago = None
    autorizando = False  # corre la cadena de autorizaciones de stock del cobro

    def hay_dialogo_abierto():
        return any(isinstance(c, ft.DialogControl) and not isinstance(c, ft.SnackBar) and c.open
                   for c in pagina.overlay)

    def cobrar():
        doc = espera.actual  # la venta que se cobra, aunque luego cambie la pantalla
        nonlocal dialogo_pago, autorizando
        if not doc["productos"]:
            aviso(pagina, "Agrega productos antes de cobrar.", "info")
            return
        if not revisar_caja(contexto):  # sin turno o con turno viejo: abre la caja o el cierre
            return
        if dialogo_pago is not None and dialogo_pago.open:  # F2 o clic repetido
            return
        # Con la cadena en marcha y un diálogo abierto no arranca otra; sin diálogo es que se canceló
        if autorizando and hay_dialogo_abierto():
            return
        # Una cotización que otro equipo ya convirtió o anuló no se cobra otra vez
        try:
            cerradas = cotizaciones_controller.no_abiertas(doc["productos"])
        except Exception as err:
            print(f"No se pudo revisar la cotización: {err}")
            aviso(pagina, "No se pudo revisar la cotización de origen. Intenta de nuevo.", "error")
            return
        if cerradas:
            numero, estado = cerradas[0]
            aviso(pagina, f"La cotización #{numero} ya está {estado}: no se cobra. Revisa antes de vender.", "error")
            return
        autorizando = True
        # Las líneas armadas cotizando o venidas de una cotización pueden deber la autorización de stock
        pendientes = [l for l in doc["productos"]
                      if ventas_controller.necesita_autorizacion_stock(l, l["cantidad"], otras_unidades(l))]

        def seguir():
            nonlocal dialogo_pago, autorizando
            if pendientes:  # si se cancela una, no se cobra
                linea = pendientes.pop(0)
                pedir_stock(linea, linea["cantidad"], float(linea.get("factor") or 1), seguir, forzar=True)
                return
            autorizando = False
            if espera.actual is not doc or not esta_abierta(doc):  # no se cobra otro documento
                aviso(pagina, "La venta cambió mientras se autorizaba: vuelve a cobrar.", "info")
                return
            # Un cambio escrito sin Enter no cuenta: se redibuja para que lo visible sea lo que se cobra
            pintar()
            dialogo_pago = metodo_pago_view(
                pagina, total_de(doc), lambda pago: guardar_venta(doc, pago), exigir=contexto.exigir,
            )
            _abrir_dialogo(pagina, dialogo_pago)

        seguir()

    def guardar_cotizacion():
        doc = espera.actual
        if not doc["productos"]:
            aviso(pagina, "Agrega productos antes de cotizar.", "info")
            return
        pintar()  # lo que se guarda es lo que se ve

        def respuesta(si):
            if not si or not esta_abierta(doc):
                return
            try:
                numero = cotizaciones_controller.guardar(doc["productos"], doc["cliente"], usuario)
            except Exception as err:
                print(f"Error al guardar la cotización: {err}")
                aviso(pagina, "No fue posible guardar la cotización (¿base de datos sin conexión?).", "error")
                return
            cerrar_venta(doc)
            pintar()
            aviso(pagina, f"Cotización #{numero} guardada.", "exito")
            try:
                generarFactura._abrir_archivo(pdfCotizacion.generar(numero))
                contexto.reenfocar()  # el PDF se abrió en otra ventana
            except Exception as err:
                print(f"Cotización {numero} guardada; falló el PDF: {err}")
                aviso(pagina, f"Cotización #{numero} guardada, pero no se pudo generar el PDF.", "info")
            pagina.run_task(enfocar_buscador)

        confirmar(pagina, "¿Guardar la venta como cotización? La pantalla queda limpia y el stock no se toca.",
                  respuesta)

    # ---------------- OTROS ----------------
    def cerrar_caja_actual(e=None):
        try:
            turno = cajaModel.turno_abierto(usuario.get("id_usuario"))
        except Exception as err:
            print(f"Error al leer el turno: {err}")
            aviso(pagina, "No se pudo leer la caja (¿base de datos sin conexión?).", "error")
            return
        if turno:
            cerrar_caja(contexto, turno, usuario)
        else:
            aviso(pagina, "No tienes una caja abierta.", "info")

    def crear_producto_o_cliente():
        _abrir_dialogo(pagina, Crear(pagina, lambda _opcion: None, exigir=contexto.exigir))

    acciones = {
        "F1": buscar_cliente,
        "F2": cobrar,
        "F3": buscar_producto,
        "F4": poner_en_espera,
        "F5": borrar_venta,
        "F6": lambda: contexto.ir_a("facturas"),
        "F7": lambda: contexto.ir_a("facturas"),
        "F8": crear_producto_o_cliente,
        "F9": lambda: contexto.ir_a("pedidos_web"),
        "F12": guardar_cotizacion,
    }

    def teclado(e: ft.KeyboardEvent) -> bool:
        accion = acciones.get(e.key)
        # Alt+F4, Ctrl+F5... no son atajos de Vender
        modificador = any(getattr(e, m, False) for m in ("ctrl", "alt", "shift", "meta"))
        if not accion or modificador:
            return False
        accion()
        return True

    # ---------------- LAYOUT ----------------
    def boton(texto, icono, atajo, tipo="normal"):
        return doc_ui.boton_tecla(texto, icono, lambda e: acciones[atajo](), atajo, tipo)

    nota_cotizando = ft.Text("Cotizando: no pide autorización de stock al armar; las faltantes se piden al cobrar.",
                             size=12, color=TINTA_SUAVE, visible=False)

    barra = doc_ui.barra_acciones(
        boton("Buscar", ft.Icons.MANAGE_SEARCH, "F3"),
        boton("Cliente", ft.Icons.PERSON_SEARCH, "F1"),
        boton("En espera", ft.Icons.PAUSE_CIRCLE_OUTLINE, "F4"),
        boton("Cotizar", ft.Icons.REQUEST_QUOTE_OUTLINED, "F12"),
        boton("Crear P/C", ft.Icons.PERSON_ADD_ALT, "F8", "discreto"),
        boton("Pedidos web", ft.Icons.SHOPPING_BAG_OUTLINED, "F9", "discreto"),
        boton("Facturas", ft.Icons.RECEIPT_LONG_OUTLINED, "F6", "discreto"),
        doc_ui.boton_tecla("Cerrar caja", ft.Icons.LOCK_OUTLINE, cerrar_caja_actual, None, "discreto"),
        boton("Borrar", ft.Icons.DELETE_OUTLINE, "F5", "borrar"),
    )

    panel_izquierdo = ft.Column([
        ft.Row([buscador]),
        barra,
        pestanas,
        doc_ui.marco_lineas(tabla, sin_lineas),
    ], expand=True, spacing=12)

    panel_derecho = doc_ui.panel_resumen(
        doc_ui.boton_tercero("Cliente", nombre_cliente, ft.Icons.PERSON_OUTLINE, lambda e: buscar_cliente(), "F1"),
        ft.Divider(height=1, color=BORDE),
        doc_ui.fila_dato("Productos", texto_productos),
        doc_ui.fila_dato("Subtotal", texto_subtotal),
        doc_ui.fila_dato("Descuento", texto_descuento),
        ft.Divider(height=1, color=BORDE),
        ft.Text("Total a cobrar", size=13, color=TINTA_SUAVE),
        texto_total,
        cotizando,
        nota_cotizando,
        boton_principal("Cobrar (F2)", ft.Icons.PAYMENTS_OUTLINED, lambda e: acciones["F2"](), COLOR_COBRAR, height=56),
    )

    contenido = ft.Row([panel_izquierdo, panel_derecho], expand=True, spacing=16,
                       vertical_alignment=ft.CrossAxisAlignment.START)

    def al_mostrar():
        pagina.run_task(enfocar_buscador)
        revisar_caja(contexto)  # sin caja abierta, ofrece abrirla antes de vender

    def al_recibir(datos):
        """Una cotización convertida: pasa a ser la venta actual (la que hubiera se aparta en espera)."""
        if any(p.get("origen_cotizacion") == datos["id_cotizacion"]
               for doc in [espera.actual, *espera.en_espera] for p in doc["productos"]):
            aviso(pagina, f"La cotización #{datos['id_cotizacion']} ya está abierta en Vender.", "info")
            return
        if espera.actual["productos"]:
            espera.poner_en_espera()
        espera.actual.update(productos=datos["productos"], cliente=datos["cliente"], cotizando=False)
        pintar()
        pagina.run_task(enfocar_buscador)

    def puede_salir():
        avisos = []
        if espera.actual["productos"]:
            avisos.append("Tienes una venta sin cobrar.")
        n = espera.cuantos_en_espera()
        if n > 0:
            avisos.append(f"Tienes {n} ventas en espera.")
        return " ".join(avisos) or None

    return Seccion(contenido=contenido, al_teclado=teclado, al_mostrar=al_mostrar,
                   puede_salir=puede_salir, al_recibir=al_recibir)
