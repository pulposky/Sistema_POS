import flet as ft


def fila_documento(doc: dict) -> ft.DataRow:
    """Fila de la consulta de documentos (venta, compra o remisión)."""
    return ft.DataRow(cells=[ft.DataCell(ft.Text(t)) for t in (
        doc["tipo"], str(doc["numero"]), doc["fecha"].strftime("%d/%m/%Y %H:%M"), str(doc["tercero"] or "-"),
        str(doc["usuario"] or "-"), f"${float(doc['total']):,.0f}", str(doc.get("productos", "-")),
        str(doc.get("notas", "-")))])
