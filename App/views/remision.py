"""
Sección Remisiones: salida de productos sin cobro (transformación, deterioro...).

- Productos con F3, cliente con F1; la cantidad se edita en la tabla (Enter).
- Generar (F2) pide el motivo de la remisión y, para «Retiro Transformacion», notas.
- Remisiones en espera (F4): la remisión actual se aparta en una pestaña y se
  empieza otra; tocar la pestaña la retoma. Viven solo en memoria.
- Consultar (F6/F7) muestra remisiones ya guardadas, solo lectura: se pueden
  imprimir y (administrador) borrar. F4 o la pestaña «Remisión actual» vuelven.

Atajos: F1 cliente, F2 generar, F3 buscar producto, F4 poner en espera,
F5 borrar, F6/F7 consultar, F8 crear producto/cliente.
"""

import flet as ft

from controllers import remisionController as remision_controller
from controllers import ventasController as ventas_controller
from controllers.esperaController import DocumentosEnEspera
from ui.componentes import aviso, boton_accion, confirmar
from ui.shell import Seccion, Contexto
from utils.buscarCliente import buscar_cliente_view
from utils.buscarProducto import buscar_producto_view
from utils.crearP_C import Crear
from utils.roles import es_facturador

MOTIVO_CON_NOTAS = "Retiro Transformacion"


def _remision_nueva() -> dict:
    return {"productos": [], "cliente": None}


def _abrir_dialogo(pagina, dialogo):
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()


def _texto_cliente(cliente) -> str:
    if not cliente:
        return "Sin cliente"
    return f"{cliente.get('nombre', 'Sin nombre')} - {cliente.get('rol', 'Sin rol')}"


def remision(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario
    # Nunca guardar espera.actual en una variable: poner_en_espera/retomar lo cambian
    espera = DocumentosEnEspera(_remision_nueva)
    consulta = None  # remisión ya guardada que se está viendo (solo lectura)
    guardadas = []  # lista de remisiones para F6/F7
    indice = -1
    opciones = remision_controller.obtener_opciones_remision()

    # ---------------- CONTROLES ----------------
    encabezado = ft.Text("Remisión nueva", size=18, weight=ft.FontWeight.BOLD)
    nombre_cliente = ft.Text("Sin cliente", size=15, weight=ft.FontWeight.BOLD)
    detalle_consulta = ft.Text("", size=13, visible=False)
    texto_productos = ft.Text("Productos: 0", size=15)
    texto_cantidad = ft.Text("Cantidad total: 0", size=15)
    pestanas = ft.Row(wrap=True, spacing=6, visible=False)

    tabla = ft.DataTable(
        columns=[ft.DataColumn(ft.Text(t)) for t in (
            "Código", "Producto", "Cantidad", "Unidad", "Precio", "Subtotal", "Empresa", "")],
        rows=[],
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=8,
        vertical_lines=ft.BorderSide(1, ft.Colors.BLACK_12),
        horizontal_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
    )

    # ---------------- PINTAR ----------------
    def celda_cantidad(producto, valor):
        """Campo numérico de la fila; se aplica solo con Enter."""
        def fijar():
            if campo.data:  # ya aplicado; la fila se redibujó
                return
            numero = ventas_controller.numero_valido(campo.value, 0)
            if numero is None:
                aviso(pagina, f"Cantidad no válida para {producto.get('nombre', 'el producto')}.", "error")
                campo.value = str(valor)
                pagina.update()
                return
            campo.data = True
            remision_controller.actualizar_cantidad_producto_remision(producto, numero)
            pintar()

        def soltar():
            # Sin Enter no se aplica: el campo vuelve a mostrar lo que se genera
            if campo.data or (campo.value or "").strip() == str(valor):
                return
            campo.value = str(valor)
            pagina.update()
            aviso(pagina, "Presiona Enter para aplicar el cambio.", "info")

        campo = ft.TextField(value=str(valor), width=90, dense=True,
                             on_submit=lambda e: fijar(), on_blur=lambda e: soltar())
        return ft.DataCell(campo)

    def fila(p, i, editable):
        cantidad = remision_controller.formatear_cantidad(p.get("cantidad", 1))
        if editable:
            c_cantidad = celda_cantidad(p, cantidad)
            c_quitar = ft.DataCell(ft.IconButton(icon=ft.Icons.CLOSE, icon_color=ft.Colors.RED,
                                                 tooltip="Quitar línea", on_click=lambda e, i=i: quitar_linea(i)))
        else:
            c_cantidad = ft.DataCell(ft.Text(cantidad))
            c_quitar = ft.DataCell(ft.Text(""))
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(str(p.get("id", "-")))),
            ft.DataCell(ft.Text(p.get("nombre", "Sin nombre"))),
            c_cantidad,
            ft.DataCell(ft.Text(str(p.get("unidad", "UND")))),
            ft.DataCell(ft.Text(f"${float(p.get('precio', 0)):,.2f}")),
            ft.DataCell(ft.Text(f"${float(p.get('subtotal', 0)):,.2f}")),
            ft.DataCell(ft.Text(str(p.get("lugar", "-")))),
            c_quitar,
        ])

    def pintar():
        """Redibuja tabla, pestañas y resumen: la remisión consultada o espera.actual."""
        if consulta:
            productos, cliente = consulta["productos"], consulta["cliente"]
            encabezado.value = f"Remisión #{consulta['id']:04d} - {consulta['tipo']}"
            detalle_consulta.value = consulta["detalle"]
        else:
            productos, cliente = espera.actual["productos"], espera.actual["cliente"]
            encabezado.value = "Remisión nueva"
        detalle_consulta.visible = bool(consulta)
        tabla.rows = [fila(p, i, not consulta) for i, p in enumerate(productos)]
        nombre_cliente.value = _texto_cliente(cliente)

        resumen = remision_controller.calcular_resumen(productos)
        texto_productos.value = f"Productos: {resumen['productos']}"
        texto_cantidad.value = f"Cantidad total: {resumen['cantidad_total']}"

        pestanas.controls = [ft.FilledButton("Remisión actual", icon=ft.Icons.LOCAL_SHIPPING,
                                             on_click=lambda e: salir_consulta())] + [
            ft.OutlinedButton(f"En espera {i + 1} · {len(doc['productos'])} productos", icon=ft.Icons.PAUSE,
                              on_click=lambda e, i=i: retomar(i))
            for i, doc in enumerate(espera.en_espera)
        ]
        pestanas.visible = espera.cuantos_en_espera() > 0 or bool(consulta)
        boton_imprimir.visible = bool(consulta)
        pagina.update()

    # ---------------- LÍNEAS ----------------
    def aviso_consultando():
        aviso(pagina, "Estás consultando una remisión: vuelve a la remisión actual (F4).", "info")

    def agregar_producto(producto):
        remision_controller.agregar_producto_a_remision(espera.actual["productos"], producto)
        pintar()

    def quitar_linea(i):
        remision_controller.quitar_producto_de_remision(espera.actual["productos"], i)
        pintar()

    def buscar_producto():
        if consulta:
            return aviso_consultando()
        _abrir_dialogo(pagina, buscar_producto_view(pagina, agregar_producto, mostrar_precio=False))

    def seleccionar_cliente(cliente):
        espera.actual["cliente"] = cliente
        pintar()

    def buscar_cliente():
        if consulta:
            return aviso_consultando()
        _abrir_dialogo(pagina, buscar_cliente_view(pagina, seleccionar_cliente))

    def crear_producto_o_cliente():
        _abrir_dialogo(pagina, Crear(pagina, lambda _opcion: None))

    # ---------------- REMISIONES EN ESPERA ----------------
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
            aviso(pagina, "La remisión está vacía: no hay nada que poner en espera.", "info")
            return
        espera.poner_en_espera()
        pintar()
        aviso(pagina, f"Remisión en espera. Tienes {espera.cuantos_en_espera()} en espera.", "info")

    def retomar(i):
        nonlocal consulta
        consulta = None
        espera.retomar(i)
        pintar()

    def borrar():
        if consulta:
            if es_facturador(usuario.get("rol")):
                aviso(pagina, "No tienes permisos para anular remisiones.", "error")
                return
            id_remision = consulta["id"]

            def anular(si):
                nonlocal consulta
                if not si:
                    return
                try:
                    ok = remision_controller.borrar_remision(id_remision)
                except Exception as err:
                    print(f"Error borrando la remisión: {err}")
                    ok = False
                if not ok:
                    aviso(pagina, "No fue posible anular la remisión.", "error")
                    return
                aviso(pagina, f"Remisión #{id_remision:04d} anulada.", "info")
                guardadas.clear()
                consulta = None
                pintar()

            confirmar(pagina, f"¿Deseas anular la remisión #{id_remision:04d}?", anular)
            return
        if not espera.actual["productos"] and not espera.actual["cliente"]:
            return

        def respuesta(si):
            if si:
                espera.terminar_actual()
                pintar()
                aviso(pagina, "Remisión borrada.", "info")

        confirmar(pagina, "¿Deseas borrar la remisión actual?", respuesta)

    # ---------------- CONSULTAR ----------------
    def mostrar_guardada(id_remision):
        nonlocal consulta
        try:
            datos = remision_controller.cargar_remision(id_remision)
        except Exception as err:
            print(f"Error cargando la remisión: {err}")
            datos = None
        if not datos:
            aviso(pagina, "No se pudo cargar la remisión.", "error")
            return
        cab = datos["remision"]
        fecha = cab.get("fecha")
        detalle = (f"Fecha: {fecha.strftime('%d/%m/%Y %H:%M:%S')}\n" if fecha else "") + \
                  f"Hecha por: {cab.get('nombre_usuario', 'Sin usuario')}\n" + \
                  f"Cliente: {_texto_cliente(datos.get('cliente'))}"
        notas = (cab.get("notas") or "").strip()
        if notas:
            detalle += f"\nNota: {notas}"
        consulta = {"id": id_remision, "productos": datos["productos"], "cliente": datos.get("cliente"),
                    "tipo": cab.get("tipo_remision", ""), "detalle": detalle}
        pintar()

    def navegar(paso):
        nonlocal indice
        if not guardadas:
            try:
                guardadas.extend(remision_controller.listar_remisiones())
            except Exception as err:
                print(f"Error listando remisiones: {err}")
                aviso(pagina, "No se pudieron consultar las remisiones.", "error")
                return
            if not guardadas:
                aviso(pagina, "Todavía no hay remisiones guardadas.", "info")
                return
            indice = 0 if paso >= 0 else len(guardadas) - 1
        else:
            indice = (indice + paso) % len(guardadas)
        mostrar_guardada(guardadas[indice]["id_remision"])

    def imprimir_consultada():
        if not consulta:
            return
        try:
            ok = remision_controller.imprimir_remision_consultada(consulta["id"], usuario)
        except Exception as err:
            print(f"Error imprimiendo la remisión: {err}")
            ok = False
        aviso(pagina, f"Remisión #{consulta['id']:04d} enviada a imprimir." if ok
              else "No se pudo imprimir la remisión.", "info" if ok else "error")

    # ---------------- GENERAR ----------------
    def esta_abierta(doc):
        return espera.actual is doc or any(d is doc for d in espera.en_espera)

    def cerrar_remision(doc):
        """Saca de la pantalla (o de la espera) la remisión que se acaba de guardar."""
        if espera.actual is doc:
            espera.terminar_actual()
        else:
            espera.quitar(doc)

    def guardar_remision(doc, tipo, notas):
        # El diálogo puede llamar dos veces: una remisión ya cerrada o en curso no se guarda otra vez
        if doc.get("guardando") or not esta_abierta(doc):
            return
        doc["guardando"] = True
        try:
            resultado = remision_controller.confirmar_remision(
                tipo_remision=tipo, productos=doc["productos"], cliente=doc["cliente"],
                usuario=usuario, notas=notas)
        except Exception as err:
            print(f"Error al guardar la remisión: {err}")
            doc["guardando"] = False
            aviso(pagina, "No fue posible guardar la remisión (¿base de datos sin conexión?). "
                          "La remisión sigue abierta.", "error")
            return
        if not resultado:
            doc["guardando"] = False
            aviso(pagina, "No fue posible guardar la remisión. La remisión sigue abierta.", "error")
            return
        cerrar_remision(doc)
        guardadas.clear()  # la lista de F6/F7 ya quedó vieja
        pintar()
        numero = resultado["id_remision"]
        if resultado.get("ruta_pdf"):
            aviso(pagina, f"Remisión #{numero} guardada.", "exito")
        else:
            aviso(pagina, f"Remisión #{numero} guardada, pero no se pudo generar el PDF.", "info")

    dialogo = None

    def generar():
        nonlocal dialogo
        if consulta:
            return aviso_consultando()
        doc = espera.actual  # la remisión que se genera, aunque luego cambie la pantalla
        if not doc["productos"]:
            aviso(pagina, "Agrega productos antes de generar la remisión.", "info")
            return
        if dialogo is not None and dialogo.open:  # F2 o clic repetido
            return
        pintar()  # lo visible es lo que se genera

        campo_notas = ft.TextField(label="Notas", width=400, multiline=True, max_lines=3,
                                   visible=True)  # el motivo inicial lleva notas
        motivo = ft.RadioGroup(
            value=MOTIVO_CON_NOTAS,
            content=ft.Column([ft.Radio(value=o, label=o) for o in opciones], spacing=6),
        )

        def cambio_motivo(e):
            campo_notas.visible = motivo.value == MOTIVO_CON_NOTAS
            campo_notas.value = ""
            pagina.update()

        motivo.on_change = cambio_motivo

        def cerrar(e=None):
            dialogo.open = False
            pagina.update()

        def aceptar(e=None):
            if not dialogo.open:  # Enter repetido
                return
            cerrar()
            guardar_remision(doc, motivo.value, campo_notas.value if campo_notas.visible else "")

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Generar remisión", weight=ft.FontWeight.BOLD),
            content=ft.Container(width=430, content=ft.Column(
                [ft.Text("Selecciona el motivo de la remisión:"), motivo, campo_notas], spacing=10)),
            actions=[
                ft.TextButton("Cancelar", on_click=cerrar),
                boton_accion("Generar PDF", ft.Icons.PICTURE_AS_PDF, aceptar, tipo="cobrar"),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

        # Teclado del diálogo (lo enruta la carcasa): Esc cierra, Enter genera.
        def teclado_dialogo(e):
            if not dialogo.open:
                return
            if e.key == "Escape":
                cerrar()
            elif e.key == "Enter":
                aceptar()

        dialogo.al_teclado = teclado_dialogo
        _abrir_dialogo(pagina, dialogo)

    # ---------------- TECLADO ----------------
    acciones = {
        "F1": buscar_cliente,
        "F2": generar,
        "F3": buscar_producto,
        "F4": poner_en_espera,
        "F5": borrar,
        "F6": lambda: navegar(1),
        "F7": lambda: navegar(-1),
        "F8": crear_producto_o_cliente,
    }

    def teclado(e: ft.KeyboardEvent) -> bool:
        accion = acciones.get(e.key)
        # Alt+F4, Ctrl+F5... no son atajos de Remisiones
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
        boton("Cliente", ft.Icons.PERSON_SEARCH, "F1"),
        boton("En espera", ft.Icons.PAUSE_CIRCLE, "F4"),
        boton("Crear P/C", ft.Icons.PERSON_ADD, "F8"),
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
            ft.Text("Cliente", size=13, color=ft.Colors.GREY),
            nombre_cliente,
            ft.Divider(),
            texto_productos,
            texto_cantidad,
            ft.Text("Valor: No aplica", size=15),
            ft.Divider(),
            boton("Generar remisión", ft.Icons.LOCAL_SHIPPING, "F2", "cobrar"),
        ], spacing=10),
    )

    contenido = ft.Row([panel_izquierdo, panel_derecho], expand=True, spacing=12,
                       vertical_alignment=ft.CrossAxisAlignment.START)

    def puede_salir():
        avisos = []
        if espera.actual["productos"]:
            avisos.append("Tienes una remisión sin generar.")
        n = espera.cuantos_en_espera()
        if n > 0:
            avisos.append(f"Tienes {n} remisiones en espera.")
        return " ".join(avisos) or None

    return Seccion(contenido=contenido, al_teclado=teclado, puede_salir=puede_salir)
