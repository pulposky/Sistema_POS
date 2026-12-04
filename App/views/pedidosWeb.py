"""
Sección Pedidos web: entrega en el POS de los pedidos de la tienda ya pagados.

Lista con búsqueda a la izquierda y detalle del pedido elegido a la derecha.
"Entregar e imprimir" (F2) guarda la venta con el total de la tienda (envío y
cupón incluidos), SIN descontar stock (la tienda ya lo hizo), marca el pedido
como entregado e imprime el ticket. Tras entregar se actualiza el contador del
menú con `contexto.actualizar_pedidos()`.
"""

import flet as ft

from controllers import ventasController as ventas_controller
from ui.componentes import aviso, aviso_pdf, boton_principal, etiqueta, panel, vacio
from ui.shell import Seccion, Contexto
from ui.tema import RADIO, AZUL, AZUL_SUAVE, BORDE, COLOR_COBRAR, COLOR_PENDIENTE, TINTA, TINTA_SUAVE

_NOMBRE_PAGO = {'efectivo': 'Efectivo', 'nequi': 'Nequi'}


def _dinero(valor):
    return f"${float(valor):,.0f}".replace(",", ".")


def _pago(p):
    return _NOMBRE_PAGO.get(str(p.get('metodo_pago') or '').lower(), p.get('metodo_pago') or '-')


def _tipo_entrega(p):
    primera = p['lineas'][0] if p['lineas'] else {}
    return 'Domicilio' if (p.get('entrega') or primera.get('entrega')) == 'domicilio' else 'Recoge en tienda'


def _dato(titulo, valor):
    return ft.Column([ft.Text(titulo, size=12, color=TINTA_SUAVE), ft.Text(valor, size=15, weight=ft.FontWeight.W_600)],
                     spacing=2, tight=True)


def pedidos_web(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario
    pedidos = []
    seleccionado = None

    # ---------------- CONTROLES ----------------
    campo_buscar = ft.TextField(
        label="Buscar por número o cliente", prefix_icon=ft.Icons.SEARCH, dense=True, autofocus=True,
        on_change=lambda e: pintar_lista(),
    )
    lista = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=8, expand=True)
    detalle = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=12, expand=True)
    mensaje = ft.Text("", size=12, color=ft.Colors.RED)
    boton_entregar = boton_principal("Entregar e imprimir (F2)", ft.Icons.CHECK, lambda e: entregar(), COLOR_COBRAR,
                                     height=56, disabled=True)

    # ---------------- FUNCIONES ----------------
    def cargar():
        pedidos.clear()
        pedidos.extend(ventas_controller.obtener_pedidos_por_entrega())
        pintar_lista()
        pintar_detalle()

    def coincide(p, texto):
        texto = texto.strip().lower().lstrip('#')
        return not texto or texto in str(p['id_pedido']) or texto in str(p.get('nombre_cliente') or '').lower()

    def pintar_lista():
        lista.controls.clear()
        visibles = [p for p in pedidos if coincide(p, campo_buscar.value or "")]
        if not pedidos:
            lista.controls.append(vacio(ft.Icons.SHOPPING_BAG, "No hay pedidos por entregar", "Los pedidos pagados de la tienda salen aquí."))
        elif not visibles:
            lista.controls.append(vacio(ft.Icons.SEARCH_OFF, "Ningún pedido coincide", "Prueba con otro número o nombre."))
        for p in visibles:
            total = ventas_controller.resumen_pedido(p)['total']
            es_actual = seleccionado is not None and seleccionado['id_pedido'] == p['id_pedido']
            lista.controls.append(
                ft.Container(
                    content=ft.Column([
                        ft.Row([ft.Text(f"#{p['id_pedido']}", weight=ft.FontWeight.BOLD, color=AZUL if es_actual else TINTA),
                                ft.Text(p.get('nombre_cliente') or 'Cliente', expand=True, no_wrap=True,
                                        overflow=ft.TextOverflow.ELLIPSIS),
                                ft.Text(_dinero(total), weight=ft.FontWeight.BOLD)], spacing=8),
                        ft.Row([etiqueta("Por entregar", "#8A5A00", "#FFF4D6"), etiqueta(_pago(p)),
                                etiqueta(_tipo_entrega(p))], spacing=6, wrap=True),
                    ], spacing=6),
                    padding=12,
                    border_radius=RADIO,
                    bgcolor=AZUL_SUAVE if es_actual else ft.Colors.WHITE,
                    border=ft.Border.all(2 if es_actual else 1, AZUL if es_actual else BORDE),
                    ink=True,
                    on_click=lambda e, p=p: elegir(p),
                )
            )
        pagina.update()

    def elegir(p):
        nonlocal seleccionado
        seleccionado = p
        mensaje.value = ""
        pintar_lista()
        pintar_detalle()

    def fila(izquierda, derecha, negrita=False):
        peso = ft.FontWeight.BOLD if negrita else None
        return ft.Row([ft.Text(izquierda, expand=True, weight=peso), ft.Text(derecha, weight=peso)])

    def pintar_detalle():
        detalle.controls.clear()
        boton_entregar.disabled = seleccionado is None
        if seleccionado is None:
            detalle.controls.append(vacio(ft.Icons.TOUCH_APP, "Elige un pedido de la lista", "Verás aquí la entrega y los productos."))
            pagina.update()
            return

        p = seleccionado
        r = ventas_controller.resumen_pedido(p)
        primera = p['lineas'][0] if p['lineas'] else {}
        domicilio = _tipo_entrega(p) == 'Domicilio'
        datos = [_dato("Entrega", _tipo_entrega(p)), _dato("Pagó con", _pago(p))]
        if domicilio:
            datos.append(_dato("Dirección", primera.get('direccion_entrega') or '-'))
            datos.append(_dato("Teléfono", primera.get('telefono_entrega') or '-'))

        productos = [ft.Row([ft.Text(l['texto_cantidad'], width=70, color=TINTA_SUAVE),
                             ft.Text(l['nombre'], expand=True),
                             ft.Text(_dinero(l['subtotal']), weight=ft.FontWeight.W_600)], spacing=8) for l in r['lineas']]
        totales = [ft.Divider(height=8, color=BORDE)]
        if r['envio']:
            totales.append(fila("Envío", f"+{_dinero(r['envio'])}"))
        if r['descuento']:
            totales.append(fila(f"Cupón {p.get('codigo_cupon') or ''}".strip(), f"-{_dinero(r['descuento'])}"))
        totales.append(ft.Row([ft.Text("Total", size=15, color=TINTA_SUAVE),
                               ft.Text(_dinero(r['total']), size=32, weight=ft.FontWeight.BOLD, color=TINTA)],
                              alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END))
        detalle.controls.extend([
            ft.Row([ft.Text(f"Pedido #{p['id_pedido']}", size=24, weight=ft.FontWeight.BOLD, color=TINTA),
                    etiqueta("Por entregar", "#8A5A00", "#FFF4D6")], spacing=12),
            ft.Text(p.get('nombre_cliente') or 'Cliente', size=16, color=TINTA_SUAVE),
            panel(ft.Row(datos, spacing=40, wrap=True)),
            panel(ft.Column([ft.Text("Productos", size=14, weight=ft.FontWeight.BOLD), *productos, *totales], spacing=8)),
        ])
        pagina.update()

    def entregar():
        nonlocal seleccionado
        if seleccionado is None or boton_entregar.disabled:
            return
        boton_entregar.disabled = True  # evita doble clic mientras se guarda
        pagina.update()
        id_pedido = seleccionado['id_pedido']
        try:
            vistas = [l['id_apartado'] for l in seleccionado['lineas'] if l['estado'] == 'confirmado']
            resultado = ventas_controller.entregar_pedido_web(id_pedido, usuario, vistas)
        except ValueError as err:
            # Alguien cambió el pedido en la web: se muestra el motivo y se recarga.
            aviso(pagina, str(err), "error")
            seleccionado = None
            cargar()
            contexto.actualizar_pedidos()
            return
        except Exception as err:
            aviso(pagina, f"No se pudo entregar el pedido: {err}", "error")
            boton_entregar.disabled = False
            pagina.update()
            return

        seleccionado = None
        mensaje.value = ""
        cargar()
        contexto.actualizar_pedidos()
        texto = f"Pedido web #{id_pedido} entregado (venta #{resultado['id_venta']})."
        ruta = resultado.get('ruta_pdf')
        if resultado['impreso']:
            aviso(pagina, texto, "exito")
        elif ruta:
            aviso_pdf(pagina, texto + " El ticket no se imprimió.", ruta)
        else:
            aviso(pagina, texto + " No se pudo imprimir ni generar el PDF: reimprímelo desde Facturas.", "error")

    def teclado(e: ft.KeyboardEvent) -> bool:
        modificador = any(getattr(e, m, False) for m in ("ctrl", "alt", "shift", "meta"))
        if e.key != "F2" or modificador:
            return False
        entregar()
        return True

    # ---------------- LAYOUT ----------------
    contenido = ft.Row(
        [
            ft.Column([campo_buscar, lista], width=360, spacing=12),
            ft.Column([detalle, mensaje, ft.Row([boton_entregar], alignment=ft.MainAxisAlignment.END)],
                      expand=True, spacing=12),
        ],
        spacing=24,
        expand=True,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )

    return Seccion(contenido=contenido, al_teclado=teclado, al_mostrar=cargar)
