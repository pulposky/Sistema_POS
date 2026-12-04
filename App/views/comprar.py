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
from controllers.facturasController import anular_documento
from controllers.esperaController import DocumentosEnEspera
from ui.componentes import aviso, boton_principal, confirmar, tabla as tabla_base
from ui.componentes import celda_editable
from ui.shell import Seccion, Contexto
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, COLOR_COBRAR, TINTA, TINTA_SUAVE
from views import documento as doc_ui
from utils.buscarProducto import buscar_producto_view
from utils.buscarProveedor import buscar_proveedor_view
from utils.crearP_C import Crear
from utils.metodoPago import metodo_pago_view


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
    encabezado = ft.Text("Compra nueva", size=22, weight=ft.FontWeight.BOLD, color=TINTA, data="encabezado")
    nombre_proveedor = ft.Text("Sin proveedor", size=15, weight=ft.FontWeight.BOLD, color=TINTA, max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS)
    detalle_consulta = ft.Text("", size=13, color=TINTA)
    banda_consulta = ft.Container(ft.Row([ft.Icon(ft.Icons.LOCK_OUTLINE, size=18, color=AZUL), detalle_consulta],
                                         spacing=8), bgcolor=AZUL_SUAVE, border_radius=8, visible=False,
                                  padding=ft.Padding.symmetric(horizontal=12, vertical=8))
    texto_productos = ft.Text("0", size=14, color=TINTA)
    texto_subtotal = ft.Text("$0.00", size=14, color=TINTA)
    texto_descuento = ft.Text("$0.00", size=14, color=TINTA)
    texto_total = ft.Text("$0.00", size=40, weight=ft.FontWeight.BOLD, color=TINTA, text_align=ft.TextAlign.RIGHT)
    pestanas = ft.Row(wrap=True, spacing=8, visible=False, data="pestanas")
    sin_lineas = doc_ui.carrito_vacio("La compra está vacía", "Presiona F3 para buscar los productos que llegaron.")

    tabla = tabla_base("Producto", "Cantidad", "Unidad", "Precio", "Descuento %", "Subtotal", "",
                       numericas=("Precio", "Descuento %", "Subtotal"), data="tabla")

    # ---------------- PINTAR ----------------
    def fila(p, i, editable):
        cantidad = compras_controller.formatear_cantidad(p["cantidad"])
        descuento = float(p.get("descuento", 0))
        if editable:
            c_cantidad = doc_ui.celda_cantidad(pagina, p, cantidad,
                                               compras_controller.actualizar_cantidad_producto_compra, pintar)
            c_descuento = celda_editable(pagina, p, f"{descuento:g}",
                                         compras_controller.actualizar_descuento_producto_compra, None, pintar)
            c_descuento.content.width, c_descuento.content.text_align = 72, ft.TextAlign.RIGHT
            c_quitar = doc_ui.celda_quitar(lambda i=i: quitar_linea(i))
        else:
            c_cantidad = ft.DataCell(ft.Text(cantidad, size=14, color=TINTA))
            c_descuento = ft.DataCell(ft.Text(f"{descuento:g}", size=14, color=TINTA))
            c_quitar = ft.DataCell(ft.Text(""))
        return ft.DataRow(cells=[
            doc_ui.celda_producto(p.get("nombre", "Sin nombre"), str(p.get("id", "-"))),
            c_cantidad,
            ft.DataCell(ft.Text(str(p.get("unidad", "UND")), size=14, color=TINTA_SUAVE)),
            doc_ui.celda_dinero(p.get("precio", 0)),
            c_descuento,
            doc_ui.celda_dinero(p.get("subtotal", 0), fuerte=True),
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
            encabezado.color = COLOR_BORRAR if estado == "ANULADA" else TINTA
            detalle_consulta.value = consulta["detalle"]
        else:
            productos, proveedor = espera.actual["productos"], espera.actual["proveedor"]
            encabezado.value, encabezado.color = "Compra nueva", TINTA
        banda_consulta.visible = bool(consulta)
        sin_lineas.visible = not productos
        tabla.rows = [fila(p, i, not consulta) for i, p in enumerate(productos)]
        nombre_proveedor.value = proveedor.get("nombre", "Sin nombre") if proveedor else "Sin proveedor"

        resumen = compras_controller.calcular_resumen_compra(productos)
        texto_productos.value = str(len(productos))
        texto_subtotal.value = f"${resumen['subtotal']:,.2f}"
        texto_descuento.value = f"${resumen['descuento']:,.2f}"
        texto_total.value = f"${resumen['total']:,.2f}"

        actual = espera.actual
        pestanas.controls = [doc_ui.pestana(
            "Compra actual", f"{len(actual['productos'])} productos · ${total_de(actual):,.0f}",
            ft.Icons.SHOPPING_CART_OUTLINED, not consulta, lambda e: salir_consulta())] + [
            doc_ui.pestana(
                f"Espera {i + 1}: {(doc['proveedor'] or {}).get('nombre', 'Sin proveedor')}",
                f"${total_de(doc):,.0f} · desde las {doc_ui.hora_en_espera(doc)}",
                ft.Icons.PAUSE_CIRCLE_OUTLINE, False, lambda e, i=i: retomar(i))
            for i, doc in enumerate(espera.en_espera)
        ] + ([doc_ui.pestana(f"Consultando #{consulta['id']:04d}", consulta["estado"] or "", ft.Icons.HISTORY, True,
                             lambda e: None)] if consulta else [])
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
        _abrir_dialogo(pagina, buscar_producto_view(pagina, agregar_producto, usuario=usuario, exigir=contexto.exigir))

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
        _abrir_dialogo(pagina, Crear(pagina, creado, tipo_tercero="proveedor", exigir=contexto.exigir))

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
            id_compra = consulta["id"]

            def anular(admin, motivo):
                nonlocal consulta
                try:
                    anular_documento("COMPRA", id_compra, usuario, admin, motivo)
                except (PermissionError, ValueError, RuntimeError) as err:
                    aviso(pagina, str(err), "error")
                    return
                except Exception as err:
                    print(f"Error anulando la compra: {err}")
                    aviso(pagina, "No fue posible anular la compra.", "error")
                    return
                aviso(pagina, f"Compra #{id_compra:04d} anulada.", "info")
                guardadas.clear()
                consulta = None
                pintar()

            contexto.exigir("anular_editar", anular, motivo=True)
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
        contexto.reenfocar()  # el PDF se abrió en otra ventana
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
        return doc_ui.boton_tecla(texto, icono, lambda e: acciones[atajo](), atajo, tipo)

    boton_imprimir = doc_ui.boton_tecla("Imprimir", ft.Icons.PRINT_OUTLINED, lambda e: imprimir_consultada(), None)
    boton_imprimir.visible = False

    barra = doc_ui.barra_acciones(
        boton("Buscar", ft.Icons.MANAGE_SEARCH, "F3"),
        boton("Proveedor", ft.Icons.PERSON_SEARCH, "F1"),
        boton("En espera", ft.Icons.PAUSE_CIRCLE_OUTLINE, "F4"),
        doc_ui.boton_tecla("Consultar", ft.Icons.HISTORY, lambda e: navegar(1), "F6/F7"),
        boton_imprimir,
        boton("Crear P/Prov", ft.Icons.PERSON_ADD_ALT, "F8", "discreto"),
        boton("Borrar / Anular", ft.Icons.DELETE_OUTLINE, "F5", "borrar"),
    )

    panel_izquierdo = ft.Column([
        encabezado,
        banda_consulta,
        barra,
        pestanas,
        doc_ui.marco_lineas(tabla, sin_lineas),
    ], expand=True, spacing=12)

    panel_derecho = doc_ui.panel_resumen(
        doc_ui.boton_tercero("Proveedor", nombre_proveedor, ft.Icons.LOCAL_SHIPPING_OUTLINED,
                             lambda e: buscar_proveedor(), "F1"),
        ft.Divider(height=1, color=BORDE),
        doc_ui.fila_dato("Productos", texto_productos),
        doc_ui.fila_dato("Subtotal", texto_subtotal),
        doc_ui.fila_dato("Descuento", texto_descuento),
        ft.Divider(height=1, color=BORDE),
        ft.Text("Total de la compra", size=13, color=TINTA_SUAVE),
        texto_total,
        boton_principal("Guardar compra (F2)", ft.Icons.SAVE_OUTLINED, lambda e: acciones["F2"](), COLOR_COBRAR,
                        height=56),
    )

    contenido = ft.Row([panel_izquierdo, panel_derecho], expand=True, spacing=16,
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
