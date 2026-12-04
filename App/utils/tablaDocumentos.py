import flet as ft

from ui.componentes import etiqueta
from ui.tema import AZUL, AZUL_SUAVE, COLOR_BORRAR, COLOR_COBRAR, TINTA, TINTA_SUAVE

COLUMNAS_DOCUMENTO = ("Tipo", "Número", "Fecha", "Cliente/Proveedor", "Usuario", "Total", "Productos", "Notas")
NUMERICAS_DOCUMENTO = ("Total",)
_NOMBRE_TIPO = {"VENTA": "Venta", "COMPRA": "Compra", "REMISION": "Remisión"}
_COLOR_TIPO = {"VENTA": (COLOR_COBRAR, "#E8F5E9"), "COMPRA": (AZUL, AZUL_SUAVE), "REMISION": ("#8A5A00", "#FFF4D6")}


def _anulado(doc: dict) -> bool:
    return str(doc.get("estado") or "ACTIVA").upper() != "ACTIVA"


def _recortar(texto, largo: int) -> str:
    texto = str(texto or "-")
    return texto if len(texto) <= largo else texto[:largo - 1] + "…"


def textos_documento(doc: dict) -> tuple[str, ...]:
    """Los mismos datos de la fila como texto plano (para el Excel)."""
    total = "-" if doc["tipo"] == "REMISION" else f"${float(doc['total']):,.0f}".replace(",", ".")
    return (doc["tipo"], str(doc["numero"]), doc["fecha"].strftime("%d/%m/%Y %H:%M"), str(doc["tercero"] or "-"),
            str(doc["usuario"] or "-"), total, str(doc.get("productos", "-")), str(doc.get("notas", "-")))


def fila_documento(doc: dict) -> ft.DataRow:
    """Fila de la consulta de documentos (venta, compra o remisión); las anuladas van tachadas y con etiqueta."""
    anulado = _anulado(doc)
    tipo, numero, fecha, tercero, usuario, total, productos, notas = textos_documento(doc)
    color_tipo, fondo_tipo = _COLOR_TIPO.get(tipo, (TINTA_SUAVE, "#EEF1F6"))
    estilo = ft.TextStyle(color=TINTA_SUAVE if anulado else TINTA, decoration=ft.TextDecoration.LINE_THROUGH if anulado else None)

    def texto(valor, **o):
        return ft.Text(valor, style=estilo, **o)

    marca = [etiqueta("Anulada", ft.Colors.WHITE, COLOR_BORRAR)] if anulado else []
    return ft.DataRow(
        color={ft.ControlState.HOVERED: AZUL_SUAVE, **({ft.ControlState.DEFAULT: "#FDECEC"} if anulado else {})},
        cells=[
            ft.DataCell(ft.Row([etiqueta(_NOMBRE_TIPO.get(tipo, tipo), color_tipo, fondo_tipo), *marca], spacing=6)),
            ft.DataCell(texto(f"#{numero}", weight=ft.FontWeight.BOLD)),
            ft.DataCell(texto(fecha)),
            ft.DataCell(texto(_recortar(tercero, 28))),
            ft.DataCell(texto(_recortar(usuario, 18))),
            ft.DataCell(ft.Container(texto(total, weight=ft.FontWeight.BOLD), alignment=ft.Alignment.CENTER_RIGHT)),
            ft.DataCell(ft.Text(_recortar(productos, 34), size=13, color=TINTA_SUAVE, tooltip=productos)),
            ft.DataCell(ft.Text(_recortar(notas, 28), size=13, color=TINTA_SUAVE, tooltip=notas)),
        ])
