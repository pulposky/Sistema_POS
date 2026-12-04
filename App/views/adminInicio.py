"""Tablero de inicio del panel de administración: cómo va el día y qué hay que atender."""

import flet as ft

from ui.componentes import etiqueta, panel, vacio
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, COLOR_COBRAR, COLOR_PENDIENTE, TINTA, TINTA_SUAVE

_DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
_ALTO_BARRA = 110


def plata(valor) -> str:
    return f"${float(valor or 0):,.0f}"


def _corta(valor: float) -> str:
    """Plata para el tope de una barra: $1.2 M, $320 mil."""
    if valor >= 999_500:
        return f"${valor / 1_000_000:.1f} M"
    return f"${valor / 1000:,.0f} mil" if valor >= 10_000 else plata(valor)


def _plural(n, uno: str, varios: str) -> str:
    return f"{n:g} {uno if n == 1 else varios}"


def _ayuda(texto: str, **opciones) -> ft.Text:
    return ft.Text(texto, size=13, color=TINTA_SUAVE, **opciones)


def _recortado(texto, **opciones) -> ft.Text:
    """Una línea; lo que no cabe se lee en el tooltip."""
    return ft.Text(str(texto), max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, tooltip=str(texto),
                   **{"size": 14, "color": TINTA, **opciones})


def _bloque(titulo: str, filas: list, extra: ft.Control | None = None) -> ft.Container:
    cabeza = ft.Row([ft.Text(titulo, size=15, weight=ft.FontWeight.BOLD, color=TINTA, expand=True)]
                    + ([extra] if extra else []))
    return panel(ft.Column([cabeza, *filas], spacing=12))


def _comparacion(hoy: dict, ayer: dict) -> ft.Control:
    """Contra ayer a esta misma hora: contra el día completo, la mañana siempre saldría perdiendo."""
    if not ayer["total"]:
        return _ayuda("Ayer no hubo ventas." if hoy["total"] else "Aún no hay ventas hoy.")
    diferencia = hoy["total"] - ayer["hasta_esta_hora"]
    if diferencia:
        icono, color = ((ft.Icons.TRENDING_UP, COLOR_COBRAR) if diferencia > 0
                        else (ft.Icons.TRENDING_DOWN, COLOR_BORRAR))
        texto = f"{plata(abs(diferencia))} {'más' if diferencia > 0 else 'menos'} que ayer a esta hora"
    else:
        icono, color, texto = ft.Icons.TRENDING_FLAT, TINTA_SUAVE, "Igual que ayer a esta hora"
    return ft.Column([
        ft.Row([ft.Icon(icono, size=18, color=color),
                ft.Text(texto, size=14, weight=ft.FontWeight.W_600, color=TINTA, expand=True)], spacing=8),
        _ayuda(f"Ayer cerró en {plata(ayer['total'])}"),
    ], spacing=4)


def _medios_de_pago(hoy: dict) -> ft.Control:
    medios = [("Efectivo", hoy["efectivo"]),
              ("Transferencia y tarjeta", hoy["total"] - hoy["efectivo"] - hoy["credito"]),
              ("Crédito, por cobrar", hoy["credito"])]
    return ft.Column([
        ft.Column([
            ft.Row([_recortado(nombre, size=13, expand=True),
                    ft.Text(plata(valor), size=14, weight=ft.FontWeight.W_600, color=TINTA)]),
            ft.ProgressBar(value=min(max(valor / hoy["total"], 0), 1), bar_height=6, border_radius=3,
                           color=AZUL, bgcolor=AZUL_SUAVE),
        ], spacing=4)
        for nombre, valor in medios if valor or nombre != "Crédito, por cobrar"
    ], spacing=12, expand=2)


def _hoy(hoy: dict, ayer: dict) -> ft.Container:
    def dato(valor, nombre):
        return ft.Column([ft.Text(valor, size=20, weight=ft.FontWeight.BOLD, color=TINTA),
                          ft.Text(nombre, size=12, color=TINTA_SUAVE)], spacing=0, tight=True)

    izquierda = [ft.Text("Ventas de hoy", size=15, weight=ft.FontWeight.BOLD, color=TINTA),
                 ft.Text(plata(hoy["total"]), size=44, weight=ft.FontWeight.BOLD, color=TINTA),
                 _comparacion(hoy, ayer)]
    if not hoy["total"]:
        return panel(ft.Column(izquierda, spacing=4))
    datos = [dato(f"{hoy['ventas']:g}", "venta" if hoy["ventas"] == 1 else "ventas"),
             dato(plata(hoy["total"] / hoy["ventas"]), "ticket promedio")]
    if hoy["web_ventas"]:
        datos.append(dato(plata(hoy["web_total"]),
                          f"de {_plural(hoy['web_ventas'], 'pedido web', 'pedidos web')}, ya incluido"))
    izquierda.append(ft.Container(ft.Row(datos, spacing=24, wrap=True), padding=ft.Padding.only(top=8)))
    return panel(ft.Row([ft.Column(izquierda, spacing=4, expand=3), _medios_de_pago(hoy)],
                        spacing=24, vertical_alignment=ft.CrossAxisAlignment.CENTER))


def _semana(dias: list[dict]) -> ft.Container:
    mayor = max(d["total"] for d in dias)
    if not mayor:
        return _bloque("Últimos 7 días", [vacio(ft.Icons.BAR_CHART, "Sin ventas en los últimos 7 días",
                                                "Cuando cobres en Vender, aquí verás cómo va la semana.")])

    def barra(d):
        detalle = f"{_DIAS[d['dia'].weekday()]} {d['dia']:%d/%m}: {plata(d['total'])}\n{_plural(d['ventas'], 'venta', 'ventas')}"
        if d["web_ventas"]:
            detalle += f"\nMostrador {plata(d['total'] - d['web_total'])} · Web {plata(d['web_total'])}"
        return ft.Container(expand=True, tooltip=detalle, height=_ALTO_BARRA + 28, content=ft.Column([
            ft.Text(_corta(d["total"]) if d["total"] else "", size=12, color=TINTA_SUAVE, no_wrap=True),
            ft.Container(width=24, height=max(d["total"] / mayor * _ALTO_BARRA, 2 if d["total"] else 0), bgcolor=AZUL,
                         border_radius=ft.BorderRadius.only(top_left=4, top_right=4)),
        ], spacing=4, alignment=ft.MainAxisAlignment.END, horizontal_alignment=ft.CrossAxisAlignment.CENTER))

    def dia(d):
        es_hoy = d is dias[-1]
        return ft.Text("Hoy" if es_hoy else f"{_DIAS[d['dia'].weekday()]} {d['dia'].day}", size=12, expand=True,
                       text_align=ft.TextAlign.CENTER, color=TINTA if es_hoy else TINTA_SUAVE,
                       weight=ft.FontWeight.BOLD if es_hoy else None)

    return _bloque("Últimos 7 días", [ft.Column([
        ft.Container(ft.Row([barra(d) for d in dias], spacing=0), border=ft.Border.only(bottom=ft.BorderSide(1, BORDE))),
        ft.Row([dia(d) for d in dias], spacing=0),
    ], spacing=4)], _ayuda(f"{plata(sum(d['total'] for d in dias))} en total"))


def _ultimas(ventas: list[dict], hoy) -> ft.Container:
    def fila(v):
        return ft.Row([
            ft.Container(_ayuda(f"{v['fecha']:%H:%M}" if v["fecha"].date() == hoy else f"{v['fecha']:%d/%m %H:%M}"), width=80),
            _recortado(f"#{v['id_venta']} · {v['cliente']}", expand=3),
            _recortado(v["usuario"], size=13, color=TINTA_SUAVE, expand=2),
            ft.Container(etiqueta("Web", AZUL, AZUL_SUAVE) if v["web"] else None, width=48),
            _recortado(v["metodo_pago"], size=13, color=TINTA_SUAVE, width=96),
            ft.Text(plata(v["total"]), size=14, weight=ft.FontWeight.W_600, color=TINTA, width=96,
                    text_align=ft.TextAlign.RIGHT),
        ], spacing=12)
    return _bloque("Últimas ventas", [fila(v) for v in ventas])


def _cajas(cajas: list[dict], hoy) -> ft.Container:
    def fila(c):
        vieja = c["apertura"].date() < hoy
        return ft.Row([
            ft.Icon(ft.Icons.WARNING_AMBER if vieja else ft.Icons.POINT_OF_SALE, size=18,
                    color=COLOR_PENDIENTE if vieja else TINTA_SUAVE),
            _recortado(c.get("nombre") or "-", expand=True),
            _ayuda(f"Sin cerrar desde {c['apertura']:%d/%m}" if vieja else f"Desde {c['apertura']:%H:%M}"),
        ], spacing=8)
    return _bloque("Cajas abiertas", [fila(c) for c in cajas] or [_ayuda("Ninguna caja abierta ahora.")])


def _stock_bajo(productos: list[dict], ver_stock_bajo) -> ft.Container:
    if not productos:
        return _bloque("Stock bajo", [_ayuda("Todo el catálogo activo tiene existencias.")])
    cuantos, agotados = int(productos[0]["cuantos"]), int(productos[0]["agotados"])
    return _bloque("Stock bajo", [
        _ayuda(f"{_plural(cuantos, 'producto', 'productos')} por reponer, {_plural(agotados, 'agotado', 'agotados')}"),
        *[ft.Row([_recortado(p["nombre"], expand=True),
                  etiqueta("Agotado", COLOR_BORRAR) if p["stock"] <= 0 else etiqueta(f"Quedan {float(p['stock']):g}")], spacing=8)
          for p in productos],
    ], ft.TextButton("Ver todos", on_click=lambda e: ver_stock_bajo()))


def _mas_vendidos(productos: list[dict]) -> ft.Container:
    return _bloque("Más vendidos de la semana", [
        ft.Row([_recortado(p["nombre"], expand=True), _ayuda(f"{float(p['cantidad']):g} {p['unidad'] or ''}".strip()),
                ft.Text(plata(p["total"]), size=14, weight=ft.FontWeight.W_600, color=TINTA)], spacing=12)
        for p in productos])


def tablero(stats: dict, ver_stock_bajo) -> ft.Control:
    """Pantalla de inicio con lo que devuelve adminModel.obtener_estadisticas."""
    *_, ayer, hoy = stats["dias"]
    principal = [_hoy(hoy, ayer), _semana(stats["dias"])]
    if stats["ultimas_ventas"]:
        principal.append(_ultimas(stats["ultimas_ventas"], hoy["dia"]))
    lateral = [_cajas(stats["cajas"], hoy["dia"]), _stock_bajo(stats["stock_bajo"], ver_stock_bajo)]
    if stats["mas_vendidos"]:
        lateral.insert(1, _mas_vendidos(stats["mas_vendidos"]))
    return ft.Column([ft.Row([
        ft.Column(principal, expand=5, spacing=16, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        ft.Column(lateral, expand=3, spacing=16, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
    ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START)], expand=True, scroll=ft.ScrollMode.AUTO)
