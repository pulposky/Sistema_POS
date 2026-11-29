"""
Sección Compras: compras a proveedores (entrada de mercancía).

- Se agregan productos con F3, el proveedor con F1; cantidad y descuento se
  editan en la tabla y se aplican con Enter.
- Compras en espera (F4): la compra actual se aparta en una pestaña y se
  empieza otra; tocar la pestaña la retoma. Viven solo en memoria.
- Consultar (F6/F7) muestra compras ya guardadas, solo lectura: se pueden
  imprimir y (administrador) anular. F4 o la pestaña «Compra actual» vuelven.

Atajos: F1 proveedor, F2 guardar compra, F3 buscar producto, F4 poner en espera,
F5 borrar/anular, F6/F7 consultar, F8 crear producto/proveedor.
"""

import flet as ft

from controllers import comprasController as compras_controller
from controllers import ventasController as ventas_controller
from controllers.esperaController import DocumentosEnEspera
from ui.componentes import aviso, boton_accion, confirmar
from ui.shell import Seccion, Contexto
from utils.buscarProducto import buscar_producto_view
from utils.buscarProveedor import buscar_proveedor_view
from utils.crearP_C import Crear
from utils.metodoPago import metodo_pago_view
from utils.roles import es_facturador


def _compra_nueva() -> dict:
    return {"productos": [], "proveedor": None}


def _abrir_dialogo(pagina, dialogo):
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()


def compras_view(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario
    # Nunca guardar espera.actual en una variable: poner_en_espera/retomar lo cambian
    espera = DocumentosEnEspera(_compra_nueva)
    consulta = None  # compra ya guardada que se está viendo (solo lectura)
    guardadas = []  # lista de compras para F6/F7
    indice = -1

    # ---------------- CONTROLES ----------------
    encabezado = ft.Text("Compra nueva", size=18, weight=ft.FontWeight.BOLD)
    nombre_proveedor = ft.Text("Sin proveedor", size=15, weight=ft.FontWeight.BOLD)
    detalle_consulta = ft.Text("", size=13, visible=False)
    texto_subtotal = ft.Text("Subtotal: $0.00", size=15)
    texto_descuento = ft.Text("Descuento: $0.00", size=15)
    texto_total = ft.Text("$0.00", size=34, weight=ft.FontWeight.BOLD)
    pestanas = ft.Row(wrap=True, spacing=6, visible=False)

    tabla = ft.DataTable(
        columns=[ft.DataColumn(ft.Text(t)) for t in (
            "Código", "Producto", "Cantidad", "Unidad", "Precio unitario",
            "Descuento %", "Subtotal", "Empresa", "")],
        rows=[],
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=8,
        vertical_lines=ft.BorderSide(1, ft.Colors.BLACK_12),
        horizontal_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
    )

    # ---------------- PINTAR ----------------
    def celda_editable(producto, valor, aplicar, minimo_exclusivo):
        """Campo numérico de la fila; se aplica solo con Enter."""
        def fijar():
            if campo.data:  # ya aplicado; la fila se redibujó
                return
            numero = ventas_controller.numero_valido(campo.value, minimo_exclusivo)
            if numero is None:
                aviso(pagina, f"Valor no válido para {producto.get('nombre', 'el producto')}.", "error")
                campo.value = str(valor)
                pagina.update()
                return
            campo.data = True
            aplicar(producto, numero)
            pintar()

        def soltar():
            # Sin Enter no se aplica: el campo vuelve a mostrar lo que se guarda
            if campo.data or (campo.value or "").strip() == str(valor):
                return
            campo.value = str(valor)
            pagina.update()
            aviso(pagina, "Presiona Enter para aplicar el cambio.", "info")

        campo = ft.TextField(value=str(valor), width=90, dense=True,
                             on_submit=lambda e: fijar(), on_blur=lambda e: soltar())
        return ft.DataCell(campo)

    def fila(p, i, editable):
        cantidad = compras_controller.formatear_cantidad(p["cantidad"])
        descuento = float(p.get("descuento", 0))
        if editable:
            c_cantidad = celda_editable(p, cantidad, compras_controller.actualizar_cantidad_producto_compra, 0)
            c_descuento = celda_editable(p, f"{descuento:g}", compras_controller.actualizar_descuento_producto_compra, None)
            c_quitar = ft.DataCell(ft.IconButton(icon=ft.Icons.CLOSE, icon_color=ft.Colors.RED,
                                                 tooltip="Quitar línea", on_click=lambda e, i=i: quitar_linea(i)))
        else:
            c_cantidad = ft.DataCell(ft.Text(cantidad))
            c_descuento = ft.DataCell(ft.Text(f"{descuento:g}"))
            c_quitar = ft.DataCell(ft.Text(""))
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(str(p.get("id", "-")))),
            ft.DataCell(ft.Text(p.get("nombre", "Sin nombre"))),
            c_cantidad,
            ft.DataCell(ft.Text(str(p.get("unidad", "UND")))),
            ft.DataCell(ft.Text(f"${float(p.get('precio', 0)):,.2f}")),
            c_descuento,
            ft.DataCell(ft.Text(f"${float(p.get('subtotal', 0)):,.2f}")),
            ft.DataCell(ft.Text(str(p.get("lugar", "-")))),
            c_quitar,
        ])

    def total_de(doc):
        return compras_controller.calcular_total(doc["productos"])

    def pintar():
        """Redibuja tabla, pestañas y resumen: la compra consultada o espera.actual."""
        if consulta:
            productos, proveedor = consulta["productos"], consulta["proveedor"]
            estado = consulta["estado"]
            encabezado.value = f"Compra #{consulta['id']:04d}" + (" - ANULADA" if estado == "ANULADA" else "")
            encabezado.color = ft.Colors.RED if estado == "ANULADA" else None
            detalle_consulta.value = consulta["detalle"]
        else:
            productos, proveedor = espera.actual["productos"], espera.actual["proveedor"]
            encabezado.value, encabezado.color = "Compra nueva", None
        detalle_consulta.visible = bool(consulta)
        tabla.rows = [fila(p, i, not consulta) for i, p in enumerate(productos)]
        nombre_proveedor.value = proveedor.get("nombre", "Sin nombre") if proveedor else "Sin proveedor"

        resumen = compras_controller.calcular_resumen_compra(productos)
        texto_subtotal.value = f"Subtotal: ${resumen['subtotal']:,.2f}"
        texto_descuento.value = f"Descuento: ${resumen['descuento']:,.2f}"
        texto_total.value = f"${resumen['total']:,.2f}"

        pestanas.controls = [ft.FilledButton("Compra actual", icon=ft.Icons.SHOPPING_CART,
                                             on_click=lambda e: salir_consulta())] + [
            ft.OutlinedButton(f"En espera {i + 1} · ${total_de(doc):,.0f}", icon=ft.Icons.PAUSE,
                              on_click=lambda e, i=i: retomar(i))
            for i, doc in enumerate(espera.en_espera)
        ]
        pestanas.visible = espera.cuantos_en_espera() > 0 or bool(consulta)
        boton_imprimir.visible = bool(consulta)
        pagina.update()

    # ---------------- LÍNEAS ----------------
    def agregar_producto(producto):
        compras_controller.agregar_producto_a_compra(espera.actual["productos"], producto)
        pintar()

    def quitar_linea(i):
        compras_controller.quitar_producto_de_compra(espera.actual["productos"], i)
        pintar()

    def buscar_producto():
        if consulta:
            return aviso(pagina, "Estás consultando una compra: vuelve a la compra actual (F4).", "info")
        _abrir_dialogo(pagina, buscar_producto_view(pagina, agregar_producto))

    def seleccionar_proveedor(proveedor):
        espera.actual["proveedor"] = proveedor
        pintar()

    def buscar_proveedor():
        if consulta:
            return aviso(pagina, "Estás consultando una compra: vuelve a la compra actual (F4).", "info")
        _abrir_dialogo(pagina, buscar_proveedor_view(pagina, seleccionar_proveedor))

    def crear_producto_o_proveedor():
        def creado(datos):
            if datos.get("id_proveedor") and not consulta:
                seleccionar_proveedor(datos)
        _abrir_dialogo(pagina, Crear(pagina, creado, tipo_tercero="proveedor"))

    # ---------------- COMPRAS EN ESPERA ----------------
    def salir_consulta():
        nonlocal consulta
        if consulta:
            consulta = None
            pintar()

    def poner_en_espera():
        if consulta:
            salir_consulta()
            return
        if not espera.actual["productos"]:
            aviso(pagina, "La compra está vacía: no hay nada que poner en espera.", "info")
            return
        espera.poner_en_espera()
        pintar()
        aviso(pagina, f"Compra en espera. Tienes {espera.cuantos_en_espera()} en espera.", "info")

    def retomar(i):
        nonlocal consulta
        consulta = None
        espera.retomar(i)
        pintar()

    def borrar_o_anular():
        if consulta:
            if es_facturador(usuario.get("rol")):
                aviso(pagina, "No tienes permisos para anular compras.", "error")
                return
            id_compra = consulta["id"]

            def anular(si):
                nonlocal consulta
                if not si:
                    return
                try:
                    ok = compras_controller.anular_compra(id_compra)
                except Exception as err:
                    print(f"Error anulando la compra: {err}")
                    ok = False
                if not ok:
                    aviso(pagina, "No fue posible anular la compra.", "error")
                    return
                aviso(pagina, f"Compra #{id_compra:04d} anulada.", "info")
                guardadas.clear()
                consulta = None
                pintar()

            confirmar(pagina, f"¿Deseas anular la compra #{id_compra:04d}?", anular)
            return
        if not espera.actual["productos"] and not espera.actual["proveedor"]:
            return

        def respuesta(si):
            if si:
                espera.terminar_actual()
                pintar()
                aviso(pagina, "Compra borrada.", "info")

        confirmar(pagina, "¿Deseas borrar la compra actual?", respuesta)

    # ---------------- CONSULTAR ----------------
    def mostrar_guardada(id_compra):
        nonlocal consulta
        try:
            datos = compras_controller.cargar_compra(id_compra)
        except Exception as err:
            print(f"Error cargando la compra: {err}")
            datos = None
        if not datos:
            aviso(pagina, "No se pudo cargar la compra.", "error")
            return
        compra = datos["compra"]
        fecha = compra.get("fecha")
        detalle = (f"Fecha: {fecha.strftime('%d/%m/%Y %H:%M:%S')}\n" if fecha else "") + \
                  f"Comprado por: {compra.get('nombre_usuario', 'Sin usuario')}"
        consulta = {"id": id_compra, "productos": datos["productos"], "proveedor": datos.get("proveedor"),
                    "estado": compra.get("estado"), "detalle": detalle}
        pintar()

    def navegar(paso):
        nonlocal indice
        if not guardadas:
            try:
                guardadas.extend(compras_controller.listar_compras())
            except Exception as err:
                print(f"Error listando compras: {err}")
                aviso(pagina, "No se pudieron consultar las compras.", "error")
                return
            if not guardadas:
                aviso(pagina, "Todavía no hay compras guardadas.", "info")
                return
            indice = 0 if paso >= 0 else len(guardadas) - 1
        else:
            indice = (indice + paso) % len(guardadas)
        mostrar_guardada(guardadas[indice]["id_compra"])

    def imprimir_consultada():
        if not consulta:
            return
        try:
            ok = compras_controller.imprimir_compra_consultada(consulta["id"], usuario)
        except Exception as err:
            print(f"Error imprimiendo la compra: {err}")
            ok = False
        aviso(pagina, f"Compra #{consulta['id']:04d} enviada a imprimir." if ok
              else "No se pudo imprimir la compra.", "info" if ok else "error")

    # ---------------- GUARDAR ----------------
    def esta_abierta(doc):
        return espera.actual is doc or any(d is doc for d in espera.en_espera)

    def cerrar_compra(doc):
        """Saca de la pantalla (o de la espera) la compra que se acaba de guardar."""
        if espera.actual is doc:
            espera.terminar_actual()
        else:
            espera.quitar(doc)

    def guardar_compra(doc):
        # El diálogo de pago puede llamar dos veces: una compra ya cerrada o en curso no se guarda otra vez
        if doc.get("guardando") or not esta_abierta(doc):
            return
        doc["guardando"] = True
        try:
            resultado = compras_controller.confirmar_compra(
                proveedor=doc["proveedor"], productos=doc["productos"], usuario=usuario)
        except Exception as err:
            print(f"Error al guardar la compra: {err}")
            doc["guardando"] = False
            aviso(pagina, "No fue posible guardar la compra (¿base de datos sin conexión?). "
                          "La compra sigue abierta.", "error")
            return
        if not resultado:
            doc["guardando"] = False
            aviso(pagina, "No fue posible guardar la compra. La compra sigue abierta.", "error")
            return
        cerrar_compra(doc)
        guardadas.clear()  # la lista de F6/F7 ya quedó vieja
        pintar()
        numero = resultado["id_compra"]
        if resultado.get("ruta_pdf"):
            aviso(pagina, f"Compra #{numero} guardada.", "exito")
        else:
            aviso(pagina, f"Compra #{numero} guardada, pero no se pudo generar el PDF.", "info")

    dialogo_pago = None

    def guardar():
        nonlocal dialogo_pago
        if consulta:
            aviso(pagina, "Estás consultando una compra: vuelve a la compra actual (F4).", "info")
            return
        doc = espera.actual  # la compra que se guarda, aunque luego cambie la pantalla
        if not doc["productos"]:
            aviso(pagina, "Agrega productos antes de guardar la compra.", "info")
            return
        if not doc["proveedor"]:
            aviso(pagina, "Selecciona un proveedor (F1) antes de guardar la compra.", "info")
            return
        if dialogo_pago is not None and dialogo_pago.open:  # F2 o clic repetido
            return
        pintar()  # lo visible es lo que se guarda
        dialogo_pago = metodo_pago_view(pagina, total_de(doc), lambda pago: guardar_compra(doc))
        _abrir_dialogo(pagina, dialogo_pago)

    # ---------------- TECLADO ----------------
    acciones = {
        "F1": buscar_proveedor,
        "F2": guardar,
        "F3": buscar_producto,
        "F4": poner_en_espera,
        "F5": borrar_o_anular,
        "F6": lambda: navegar(1),
        "F7": lambda: navegar(-1),
        "F8": crear_producto_o_proveedor,
    }

    def teclado(e: ft.KeyboardEvent) -> bool:
        accion = acciones.get(e.key)
        # Alt+F4, Ctrl+F5... no son atajos de Compras
        modificador = any(getattr(e, m, False) for m in ("ctrl", "alt", "shift", "meta"))
        if not accion or modificador:
            return False
        accion()
        return True

    # ---------------- LAYOUT ----------------
    def boton(texto, icono, atajo, tipo="normal"):
        return boton_accion(texto, icono, lambda e: acciones[atajo](), atajo, tipo)

    boton_imprimir = boton_accion("Imprimir", ft.Icons.PRINT, lambda e: imprimir_consultada())
    boton_imprimir.visible = False

    barra_acciones = ft.Row([
        boton("Buscar", ft.Icons.MANAGE_SEARCH, "F3"),
        boton("Proveedor", ft.Icons.PERSON_SEARCH, "F1"),
        boton("En espera", ft.Icons.PAUSE_CIRCLE, "F4"),
        boton("Crear P/Prov", ft.Icons.PERSON_ADD, "F8"),
        boton_accion("Consultar", ft.Icons.HISTORY, lambda e: navegar(1), "F6/F7"),
        boton_imprimir,
        boton("Borrar / Anular", ft.Icons.DELETE, "F5", "borrar"),
    ], wrap=True, spacing=6)

    panel_izquierdo = ft.Column([
        ft.Row([encabezado, detalle_consulta], spacing=16),
        barra_acciones,
        pestanas,
        ft.Container(
            expand=True,
            content=ft.Column([ft.Row([tabla], scroll=ft.ScrollMode.AUTO)],
                              expand=True, scroll=ft.ScrollMode.AUTO),
        ),
    ], expand=True, spacing=12)

    panel_derecho = ft.Container(
        width=280,
        padding=16,
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=8,
        content=ft.Column([
            ft.Text("Proveedor", size=13, color=ft.Colors.GREY),
            nombre_proveedor,
            ft.Divider(),
            texto_subtotal,
            texto_descuento,
            ft.Divider(),
            ft.Text("Total", size=13, color=ft.Colors.GREY),
            texto_total,
            boton("Guardar compra", ft.Icons.SAVE, "F2", "cobrar"),
        ], spacing=10),
    )

    contenido = ft.Row([panel_izquierdo, panel_derecho], expand=True, spacing=12,
                       vertical_alignment=ft.CrossAxisAlignment.START)

    def puede_salir():
        avisos = []
        if espera.actual["productos"]:
            avisos.append("Tienes una compra sin guardar.")
        n = espera.cuantos_en_espera()
        if n > 0:
            avisos.append(f"Tienes {n} compras en espera.")
        return " ".join(avisos) or None

    return Seccion(contenido=contenido, al_teclado=teclado, puede_salir=puede_salir)
