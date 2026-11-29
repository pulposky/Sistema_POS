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
from ui.componentes import aviso, aviso_pdf, boton_accion
from ui.shell import Seccion, Contexto

_NOMBRE_PAGO = {'efectivo': 'Efectivo', 'nequi': 'Nequi'}


def _dinero(valor):
    return f"${float(valor):,.0f}".replace(",", ".")


def pedidos_web(contexto: Contexto) -> Seccion:
    pagina = contexto.pagina
    usuario = contexto.usuario
    pedidos = []
    seleccionado = None

    # ---------------- CONTROLES ----------------
    campo_buscar = ft.TextField(
        label="Buscar por número o cliente", width=300, dense=True, autofocus=True,
        on_change=lambda e: pintar_lista(),
    )
    lista = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=4, expand=True)
    detalle = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=6, expand=True)
    mensaje = ft.Text("", size=12, color=ft.Colors.RED)
    boton_entregar = boton_accion("Entregar e imprimir", ft.Icons.CHECK, lambda e: entregar(), "F2", "cobrar")
    boton_entregar.disabled = True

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
            lista.controls.append(ft.Text("No hay pedidos web pagados por entregar."))
        elif not visibles:
            lista.controls.append(ft.Text("Ningún pedido coincide con la búsqueda."))
        for p in visibles:
            total = ventas_controller.resumen_pedido(p)['total']
            es_actual = seleccionado is not None and seleccionado['id_pedido'] == p['id_pedido']
            lista.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(f"#{p['id_pedido']}", weight="bold", width=50),
                        ft.Text(p.get('nombre_cliente') or 'Cliente', expand=True, no_wrap=True),
                        ft.Text(_dinero(total), weight="bold"),
                    ]),
                    padding=8,
                    border_radius=5,
                    bgcolor=ft.Colors.BLUE_100 if es_actual else None,
                    border=ft.Border.all(1, ft.Colors.BLACK_12),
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
        peso = "bold" if negrita else None
        return ft.Row([ft.Text(izquierda, expand=True, weight=peso), ft.Text(derecha, weight=peso)])

    def pintar_detalle():
        detalle.controls.clear()
        boton_entregar.disabled = seleccionado is None
        if seleccionado is None:
            detalle.controls.append(ft.Text("Elige un pedido de la lista.", color=ft.Colors.GREY))
            pagina.update()
            return

        p = seleccionado
        r = ventas_controller.resumen_pedido(p)
        primera = p['lineas'][0] if p['lineas'] else {}
        entrega = 'Domicilio' if (p.get('entrega') or primera.get('entrega')) == 'domicilio' else 'Recoge en tienda'
        if entrega == 'Domicilio' and primera.get('direccion_entrega'):
            entrega += f" - {primera['direccion_entrega']}"
            if primera.get('telefono_entrega'):
                entrega += f" - Tel. {primera['telefono_entrega']}"
        pago = _NOMBRE_PAGO.get(str(p.get('metodo_pago') or '').lower(), p.get('metodo_pago') or '-')

        detalle.controls.extend([
            ft.Text(f"Pedido #{p['id_pedido']} - {p.get('nombre_cliente') or 'Cliente'}", size=16, weight="bold"),
            ft.Text(entrega, size=12),
            ft.Text(f"Pagado con: {pago}", size=12),
            ft.Divider(),
        ])
        for l in r['lineas']:
            detalle.controls.append(fila(f"{l['texto_cantidad']}  {l['nombre']}", _dinero(l['subtotal'])))
        detalle.controls.append(ft.Divider())
        if r['envio']:
            detalle.controls.append(fila("Envío", f"+{_dinero(r['envio'])}"))
        if r['descuento']:
            detalle.controls.append(fila(f"Cupón {p.get('codigo_cupon') or ''}".strip(), f"-{_dinero(r['descuento'])}"))
        detalle.controls.append(fila("TOTAL", _dinero(r['total']), negrita=True))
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
            ft.Column([campo_buscar, lista], width=330),
            ft.VerticalDivider(),
            ft.Column([detalle, mensaje, ft.Row([boton_entregar], alignment=ft.MainAxisAlignment.END)],
                      expand=True),
        ],
        expand=True,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )

    return Seccion(contenido=contenido, al_teclado=teclado, al_mostrar=cargar)
